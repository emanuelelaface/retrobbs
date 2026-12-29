"""RetroTerm 64 presentation. All mutable state belongs to this connection."""
import logging
import string
import textwrap
from html import escape

from .game import Game, HERE, STORY, MSG

LOG = logging.getLogger(__name__)
# Turbo56K command IDs used by the supplied PET64 encoder.
PRADDR, BLKTR, MULTI, CURSOR, SPLIT, WINDOW = 0x81, 0x82, 0x92, 0xb2, 0xb3, 0xb5
SPLIT_ROW = 13
ALPHABET = string.ascii_letters + ' ?'
WARNINGS = {MSG[k] for k in ('fading', 'turn20', 'turn40', 'turn60')}


class EndSession(Exception):
    pass


def koala(filename):
    """Keep the original pixel pairs, colour indices and cell order intact."""
    data = (HERE / 'images' / filename).read_bytes()
    if len(data) != 10003 or data[:2] != b'\x00\x60' or data[-1] > 15:
        raise ValueError(f'Invalid Koala file: {filename}')
    return [data[2:8002], data[8002:9002], data[9002:10002]], data[-1]


def wrap(text, width):
    return textwrap.wrap(text, width=width, break_on_hyphens=False) or ['']


class Session:
    def __init__(self, conn):
        self.conn = conn
        self.enc = conn.encoder
        self.game = Game()
        columns, self.height = self.enc.txt_geo
        # Reserve the final column so RETURN never advances twice on a C64.
        self.width = columns - 1
        self.history = []
        self.turbo = conn.T56KVer > 0
        self.split = self.capability(SPLIT)
        self.window = self.capability(WINDOW)
        self.cursor = self.capability(CURSOR) or 'CURSOR' in self.enc.tml_mono
        self.graphics = (self.turbo and self.enc.name == 'PET64'
                         and self.height == 25 and columns == 40
                         and all(self.capability(c) for c in (PRADDR, BLKTR, MULTI)))
        self.active_split = False

    def capability(self, command):
        return self.turbo and self.conn.QueryFeature(command) < 128

    def send(self, tml):
        if not self.conn.connected:
            raise EndSession
        self.conn.SendTML(tml)

    def reset(self, leaving=False):
        self.active_split = False
        tags = '<SETOUTPUT>' if self.turbo else ''
        if self.split:
            tags += '<SPLIT row=0 mode="_C.mode">'
        if self.window:
            tags += f'<WINDOW top=0 bottom={self.height - 1}>'
        style = getattr(self.conn, 'style', None)
        border = getattr(style, 'BoColor', 0) if leaving else 0
        bg = getattr(style, 'BgColor', 0) if leaving else 0
        if self.turbo or 'TEXT' in self.enc.tml_mono:
            tags += f'<TEXT page=0 border={border} background={bg}>'
        tags += '<RVSOFF><LOWER><WHITE><CLR>'
        if self.cursor:
            tags += '<CURSOR>' if leaving else '<CURSOR enable=False>'
        self.send(tags)

    def key(self):
        while self.conn.connected:
            b = self.conn.Receive(1)
            if not b:
                self.conn.connected = False
                break
            raw = b.decode('latin1')
            if raw in (self.enc.back, '\x1b', '\x03'):
                raise EndSession
            if raw in (self.enc.nl, '\r'):
                return 'ENTER'
            if raw in (self.enc.bs, '\x08', '\x7f'):
                return 'DELETE'
            if raw == '\n':  # ignore LF after CR on CRLF terminals
                continue
            char = self.enc.decode(raw)
            if len(char) == 1 and char in ALPHABET:
                return char
        raise EndSession

    def wait(self):
        while self.key() not in (' ', 'ENTER'):
            pass

    def picture(self, name):
        if not self.graphics:
            return False
        try:
            planes, bg = koala(name)
            # In this RetroBBS PET64.def_gfxmode is gfxmodes.C64MULTI.
            stream = self.enc.get_bitmap_stream(planes, [0, bg], b'\0',
                                                self.enc.def_gfxmode, 25, True)
            if not stream:
                raise ValueError('PET64 did not provide a bitmap stream')
        except (OSError, ValueError, AttributeError) as err:
            LOG.warning('The Lighthouse: %s. Continuing in text mode.', err)
            self.reset()
            self.graphics = False
            return False
        self.reset()
        self.send('<YELLOW>LOADING - PLEASE WAIT...<BR><WHITE>'
                  'SPACE after the picture<BR><BACK> Return to BBS')
        self.conn.Sendallbin(stream)
        self.wait()
        if self.split:
            # Switch the raster split only. The upper 104 scanlines are already
            # resident. RetroTerm positions row 0 inside the lower text window.
            self.send(f'<NUL n=2><SPLIT row={SPLIT_ROW} multi=True bgtop={bg} '
                      'bgbottom=0 mode="_C.mode"><LOWER><RVSOFF><WHITE>')
            self.active_split = True
        else:
            self.reset()
        return True

    def introduction(self):
        if not self.picture(STORY['cover']):
            self.reset()
        title = ' ' + STORY['title'] + ' '
        lines = ['<YELLOW><RVSON>' + escape(title.ljust(self.width)) + '<RVSOFF>']
        lines += ['<WHITE>' + escape(row) for row in wrap(STORY['intro'], self.width)]
        lines += ['', '<YELLOW>' + escape(STORY['prompt'])]
        tip = 'HELP for commands   EXIT for BBS'
        if len(tip) <= self.width:
            lines += ['<CYAN>' + tip]
        self.send('<CLR>' + '<BR>'.join(lines))
        self.wait()

    def heading(self):
        g = self.game
        exits = g.exits
        indicator = ''
        budget = self.width
        if not g.ended:
            if self.enc.name.startswith('PET'):
                indicator = f'<{g.light_color}><RVSON> <RVSOFF> '
                budget -= 2
            else:
                marker = f'{g.light} '
                indicator = '<WHITE>' + marker
                budget -= len(marker)
        size = max(0, budget - len(exits) - 1)
        title = (g.title[:size] + ' ').ljust(budget - len(exits)) + exits
        return indicator + '<YELLOW><RVSON>' + escape(title) + '<RVSOFF>'

    @property
    def capacity(self):
        top = SPLIT_ROW if self.active_split else 0
        return max(1, self.height - top - 2)  # status and input each take one row

    def page(self, more=False):
        self.history = self.history[-self.capacity:]
        rows = [self.heading()] + self.history
        if more:
            rows.append('<YELLOW>SPACE for more')
        else:
            rows.append('<CYAN>&gt; <WHITE>')
        # Only the bottom text window is cleared when split mode is active.
        self.send('<RVSOFF><CLR>' + '<BR>'.join(rows))
        if more:
            self.wait()

    def display(self, reply, command=''):
        if reply.prior_image:
            self.picture(reply.prior_image)
        if reply.image:
            shown = self.picture(reply.image)
            if not shown and command == 'IMAGE' and not reply.text:
                reply.text = 'Images require RetroTerm 64.'
        if reply.clear:
            self.history = []
        elif command:
            self.history.append('<CYAN>&gt; ' + escape(command))
        rows = []
        for paragraph in reply.text.split('\n') if reply.text else []:
            color = ('YELLOW' if paragraph in WARNINGS else
                     'CYAN' if paragraph.startswith('Items:') else 'WHITE')
            rows.extend(f'<{color}>' + escape(line) for line in wrap(paragraph, self.width))
        while len(rows) > self.capacity:
            self.history = rows[:self.capacity]
            self.page(more=True)
            rows = rows[self.capacity:]
            self.history = []
        self.history.extend(rows)
        self.page()

    def command(self):
        chars = ''
        if self.cursor:
            self.send('<CURSOR>')
        while True:
            key = self.key()
            if key == 'ENTER':
                if self.cursor:
                    self.send('<CURSOR enable=False>')
                return ' '.join(chars.upper().split())
            if key == 'DELETE':
                if chars:
                    chars = chars[:-1]
                    self.send('<DEL>')
            elif len(chars) < min(32, self.width - 3):
                chars += key
                # key() only admits ASCII letters, question mark and space.
                self.send(key)

    def run(self):
        self.introduction()
        self.display(self.game.start())
        while self.conn.connected:
            command = self.command()
            reply = self.game.play(command)
            if reply.leave:
                return
            self.display(reply, command)
