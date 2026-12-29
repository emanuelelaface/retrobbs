"""RetroTerm 64 presentation. All mutable state belongs to this connection."""
import logging
import string
import textwrap
from html import escape

from .game import Game, Slots
from .disks import HERE
from .frame import framed

LOG = logging.getLogger(__name__)
# Turbo56K command IDs used by the supplied PET64 encoder.
PRADDR, BLKTR, MULTI, CURSOR, SPLIT, WINDOW = 0x81, 0x82, 0x92, 0xb2, 0xb3, 0xb5
SPLIT_ROW = 13
ALPHABET = string.ascii_letters + string.digits + " .,:;?!-'()/"+chr(34)


class EndSession(Exception):
    pass


def koala(filename):
    """Keep the original pixel pairs, colour indices and cell order intact."""
    data = (HERE / 'images' / filename).read_bytes()
    if len(data) != 10003 or data[:2] != b'\x00\x60' or data[-1] > 15:
        raise ValueError(f'Invalid Koala file: {filename}')
    return framed(data), data[-1]


def wrap(text, width):
    return textwrap.wrap(text, width=width, break_on_hyphens=False) or ['']


def helptext(guest):
    where = 'Guest saves last until disconnect.' if guest else 'Saves kept for your account.'
    return ("English commands. N, S, E, W, LOOK, I, EXAMINE WRISTBAND.\n"
            "SAVE or LOAD, name, then Y.\n" + where +
            "\n/SAVES  List saved games\n/IMAGE  Show current picture\n"
            "/TEXT   Toggle pictures\n/HINTS  Optional hints\n/EXIT   Return to RetroBBS")


def hint_text(cmd):
    # Index only until the player explicitly requests a clue.
    import json
    items = json.loads((HERE/'data'/'indizi.json').read_text('utf8'))
    args = cmd.split()
    if len(args) == 1:
        return 'Hints from disk 3. Use /HINT 1\n' + '\n'.join(
            f"{n}. {item['question'].capitalize()}" for n, item in enumerate(items,1))
    try:
        index = int(args[1])
        num = int(args[2]) if len(args) > 2 else 1
        if not 1 <= index <= len(items) or num < 1:
            raise IndexError
        item = items[index-1]
        answer = item['clues'][num-1].capitalize()
        if num < len(item['clues']):
            answer += f'\nNext clue   /HINT {index} {num+1}'
        return item['question'].capitalize() + '\n' + answer
    except (ValueError, IndexError):
        return 'Use /HINTS for a list of topics.'


class Session:
    def __init__(self, conn):
        self.conn = conn
        self.enc = conn.encoder
        self.game = Game(Slots.for_user(conn))
        self.illustrated = True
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
        if not self.graphics or not self.illustrated:
            return False
        try:
            planes, bg = koala(f'{name:02d}.KLA')
            # In this RetroBBS PET64.def_gfxmode is gfxmodes.C64MULTI.
            stream = self.enc.get_bitmap_stream(planes, [0, bg], b'\0',
                                                self.enc.def_gfxmode, 25, True)
            if not stream:
                raise ValueError('PET64 did not provide a bitmap stream')
        except (OSError, ValueError, AttributeError) as err:
            LOG.warning('The Pawn: %s. Continuing in text mode.', err)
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

    @property
    def capacity(self):
        top = SPLIT_ROW if self.active_split else 0
        return max(1, self.height - top - 2)

    def header(self, name=None):
        score = self.game.score
        name = name or self.game.title
        room = (name[:self.width-len(score)-3] + ' ').ljust(self.width-len(score)-1)
        return '<YELLOW><RVSON> ' + escape(room+score) + '<RVSOFF>'

    def page(self, more=False, tail='', title=None):
        self.history = self.history[-self.capacity:]
        rows = [self.header(title)] + self.history
        if more:
            rows.append('<CYAN>SPACE <WHITE>for more')
        else:
            rows.append('<CYAN>&gt; <WHITE>' + escape(tail))
        self.send('<RVSOFF><CLR>' + '<BR>'.join(rows))
        if more:
            self.wait()

    def display(self, text, command='', clear=False, pause=False, title=None, tip=False):
        if clear:
            self.history.clear()
        if command:
            for part in wrap('> ' + command, self.width):
                self.history.append('<CYAN>' + escape(part))
        body = []
        for paragraph in text.splitlines():
            if paragraph.casefold() == (title or self.game.title).casefold():
                # Already displayed on the status line.
                if not body:
                    continue
                paragraph = ''
            colour = 'CYAN' if paragraph.startswith(('Version ', 'Saved ', 'Loaded ')) else 'WHITE'
            body.extend('<'+colour+'>'+escape(row) for row in wrap(paragraph, self.width))
        # Never strand the last line of a long description on an otherwise empty page.
        while len(body) > self.capacity:
            size = self.capacity
            if len(body)-size < 3 and size >= 5:
                size -= 3-(len(body)-size)
            self.history = body[:size]
            self.page(True, title=title)
            self.history.clear()
            body = body[size:]
        self.history.extend(body)
        if tip and self.width >= 28 and len(self.history) < self.capacity:
            self.history.append('<CYAN>? <WHITE>Help    <CYAN>/EXIT <WHITE>Return to BBS')
        self.page(pause, title=title)

    def command(self):
        chars = ''
        visible = self.width - 3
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
                    if len(chars) >= visible:
                        self.page(tail=chars[-visible:])
                    else:
                        self.send('<DEL>')
            elif len(chars) < 110:
                chars += key
                if len(chars) > visible:
                    self.page(tail=chars[-visible:])
                else:
                    self.send(escape(key))

    def show(self, reply, command=''):
        if not reply.changes:
            text = reply.text
            if command == 'SAVE' and self.game.slots.path is None:
                text = 'Guest saves last until disconnect.\n' + text
            self.display(text, command)
            return
        for index, (picture, message) in enumerate(reply.changes):
            if picture is None:
                if self.active_split:
                    self.reset()
            else:
                self.picture(picture)
            more = index+1 < len(reply.changes)
            opening, sep, room = message.partition('\n'+reply.title+'\n')
            if sep and opening.startswith('The Pawn - Copyright'):
                self.display(opening, clear=True, pause=True, title='The Pawn')
                self.display(room, clear=True, tip=True)
            else:
                self.display(message, clear=True, pause=more, title='The Pawn' if more else None)

    def local(self, cmd):
        if cmd in ('?', '/HELP', '/AIUTO'):
            self.display(helptext(self.game.slots.path is None), clear=True)
        elif cmd.split(' ',1)[0] in ('/HINT','/HINTS'):
            self.display(hint_text(cmd), clear=True)
        elif cmd == '/SAVES':
            names = self.game.slots.names()
            self.display('Saved games\n' + (', '.join(names) or 'No saves yet.'), clear=True)
        elif cmd in ('/TEXT', '/IMAGE', 'IMAGE'):
            if not self.graphics:
                self.display('Pictures require RetroTerm 64.')
            elif cmd == '/TEXT' and self.illustrated:
                self.illustrated = False
                self.reset()
                self.display('Text mode. Use /IMAGE to resume.')
            else:
                self.illustrated = True
                if self.game.image is None:
                    self.display('No current picture.')
                else:
                    self.picture(self.game.image)
                    self.page()
        else:
            return False
        return True

    def run(self):
        self.reset()
        self.send('<YELLOW>THE PAWN<BR><WHITE>Starting...')
        opening = self.game.start()
        self.show(opening)
        while self.conn.connected:
            cmd = self.command()
            if cmd in ('/EXIT','/ESCI','/BBS'):
                return
            if self.local(cmd):
                continue
            reply = self.game.play(cmd)
            if reply.leave:
                return
            self.show(reply, cmd)
