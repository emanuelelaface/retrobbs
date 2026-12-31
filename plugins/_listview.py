"""Lists browsed with the cursor keys, for Music, Radio, Podcast and HVSC Search."""
from html import escape
import select
import time

from plugins.c64gfx import EndSession, Terminal, pair

HELD = 0.5  # Seconds. A key held down repeats more often than this
ARROWS = {'CRSRU': ('UP', '\x1b[A'), 'CRSRD': ('DOWN', '\x1b[B'),
          'CRSRR': ('RIGHT', '\x1b[C'), 'CRSRL': ('LEFT', '\x1b[D')}


class ListView(Terminal):
    """The page follows the cursor, left and right move it by a whole page.

    With [split] the list is shown below a picture, on the rows that SPLIT leaves to the text.
    """
    def __init__(self, conn, title='', split=0):
        super().__init__(conn)
        enc = conn.encoder
        self.keys[enc.bs] = 'BACK'
        for tag, (name, ansi) in ARROWS.items():
            self.keys[enc.ctrlkeys.get(tag) or enc.tml_multi.get(tag) or ansi] = name
        self.moves = 'Up/Dn move  L/R page' if 'CRSRU' in enc.ctrlkeys else 'K/J move  -/+ page'
        self.grey = next((f'<{c}>' for c in ('GREY1', 'GREY', 'WHITE') if c in enc.tml_mono), '')
        self.columns = self.w - 2   # For an item, after the cursor and the mark
        self.sent = None            # Total bytes sent, when the list was last updated
        self.split = split
        if split:
            self.h -= split
            # AT, and HOME on the ZX, may start from the top of the picture
            self.direct = False
            self.home = self.home and 'ZX' not in conn.mode
            self.title = {}
        else:
            line = f'<HLINE n={self.w + self.direct}>' if 'HLINE' in enc.tml_multi else '-' * self.w
            self.title = {0: f'<YELLOW>{title}', 1: f'<GREEN>{line}'}

    def reset(self, leaving=False):
        if not self.split:
            return super().reset(leaving)
        self.conn.SendTML('<RVSOFF><CLR>' + ('<CURSOR enable=False>' if self.blink else ''))
        self.last = {}

    def browse(self, heading, items, row, pos=0, commands=(), marked=lambda item: False):
        """Returns the first key that doesn't move the cursor, and the position of the cursor.

        [row] gives the text of an item, self.columns characters long. [commands] are TML lines.
        """
        conn, last = self.conn, len(items) - 1
        top = len(self.title) + 3
        self.status = self.h - len(commands) - 2    # Empty row, see message()
        size = max(1, self.status - top)
        footer = [*commands, f'<RED><BACK>{self.grey}Back  ' + (self.moves if self.w > 26 else '')]
        held = 0
        try:
            if self.sent != conn.outbytes:      # Something else has been shown
                self.last = None
                KeyPressed(conn)
                held = time.monotonic() + HELD
            elif self.blink:
                conn.SendTML('<CURSOR enable=False>')
            while True:
                first = pos // size * size
                rows = {**self.title, **dict(enumerate(footer, self.status + 1)),
                        top - 2: '<GREEN>' + escape(pair(heading, f'{pos+1}/{last+1}', self.w), quote=False)}
                for i, item in enumerate(items[first:first + size], first):
                    mark = '*' if marked(item) else ' '
                    text = mark + escape(row(item), quote=False)
                    if i == pos:
                        text = f'<YELLOW><RVSON>&gt;{text}<RVSOFF>'
                    else:
                        text = f'{"<WHITE>" if mark == "*" else self.grey} {text}'
                    rows[top + i - first] = text
                self.draw(rows)
                key = self.key()
                while key == ' ' and time.monotonic() < held:   # It stopped the audio and is still down
                    held = time.monotonic() + HELD
                    key = self.key()
                if key in ('UP', 'k'):
                    pos = max(0, pos - 1)
                elif key in ('DOWN', 'j'):
                    pos = min(last, pos + 1)
                elif key in ('LEFT', '-'):
                    pos = max(0, pos - size)
                elif key in ('RIGHT', '+'):
                    pos = min(last, pos + size)
                else:
                    break
        except EndSession:
            key = 'BACK'
        conn.SendTML('<CURSOR>')
        self.sent = conn.outbytes
        return key, pos

    def message(self, tml):
        """Show something between the list and the commands, and leave the cursor after it"""
        if self.conn.connected:
            self.draw({**self.last, self.status: tml})
            self.sent = self.conn.outbytes


def KeyPressed(conn):
    """Read all the keys already received, returns False if there were none"""
    typed = b''
    try:
        while select.select([conn.socket], [], [], 0)[0]:
            data = conn.socket.recv(100)
            if not data:
                conn.connected = False
                break
            typed += data
    except OSError:
        conn.connected = False
    return typed.strip(b'\x00\x01') != b''  # These are late replies to an audio stream
