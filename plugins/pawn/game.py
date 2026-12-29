"""Run The Pawn 2.3 from the supplied disks. No game rules are simulated here."""
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import logging
import os
from pathlib import Path
import re
import tempfile

from .disks import disks
from .processor import Machine, MachineError

# Interfaces in this release's 6510 interpreter. All addresses are guest addresses.
INTRO, START, DEVICE = 0x0c75, 0x5a00, 0x397f
KEY, STATUS, PRINT, MORE = 0x0a18, 0x0a24, 0x1280, 0x12c9
PICTURE, LOAD, SAVE, EXIT = 0x0ca5, 0x0a58, 0x0a5b, 0x0dfa
READ, BYTE = 0x18b7, 0x1966
FILE_BYTES = 7305
LOG = logging.getLogger(__name__)


class Slots:
    """Each authenticated account owns a directory, guests only get a private dict."""
    def __init__(self, path=None):
        self.path = Path(path) if path is not None else None
        self.temp = {}

    @classmethod
    def for_user(cls, conn):
        if hasattr(conn, 'local_saves'):
            return cls(conn.local_saves)
        uid = getattr(conn, 'userid', 0)
        if not isinstance(uid, int) or uid <= 0 or getattr(conn, 'userclass', 0) <= 0:
            # Re-entering from the same Omega guest connection preserves saves.
            if not hasattr(conn, '_pawn_slots'):
                conn._pawn_slots = cls()
            return conn._pawn_slots
        name = conn.username.casefold().encode('utf-8')
        tag = str(uid) + '-' + hashlib.sha256(name).hexdigest()[:16]
        return cls(Path(conn.bbs.Paths['bbsfiles']) / 'pawn-saves' / tag)

    def names(self):
        if self.path is None:
            return sorted(self.temp)
        return sorted(p.stem[5:] for p in self.path.glob('slot-*.sav')
                      if re.fullmatch(r'slot-[a-z0-9 -]{1,16}', p.stem))

    def store(self, name, data=None):
        if not re.fullmatch(r'[a-z0-9][a-z0-9 -]{0,15}', name):
            raise ValueError('Use 1-16 letters or digits for the name.')
        if data is not None and name not in self.names() and len(self.names()) >= 24:
            raise ValueError('24 slots used. Reuse an existing name.')
        if self.path is None:
            if data is not None:
                self.temp[name] = data
            if name not in self.temp:
                raise FileNotFoundError(name)
            return self.temp[name]
        dest = self.path / ('slot-' + name + '.sav')
        if data is None:
            with dest.open('rb') as f:
                return f.read(FILE_BYTES + 160)
        self.path.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.path, delete=False) as f:
            tmp = Path(f.name)
            try:
                f.write(data)
                f.close()
                os.replace(tmp, dest)
            finally:
                tmp.unlink(missing_ok=True)
        return data


@dataclass(frozen=True)
class Reply:
    text: str
    title: str
    score: str
    image: object
    changes: tuple = ()
    leave: bool = False
    default: str = ''


def tidy(raw):
    # The game emits editing characters, including the default choice with
    # a backspace, and soft line breaks from its original 40-column editor.
    default = ''
    if len(raw) >= 2 and raw[-1] == '\b' and raw[-2] in 'RNY':
        default = raw[-2]
    buf = []
    for ch in raw:
        if ch == '\b':
            if buf and buf[-1] != '\n':
                buf.pop()
        elif ch == '\n' or ' ' <= ch <= '~':
            buf.append(ch)
    msg = ''.join(buf).rstrip()
    if msg.endswith('>'):
        msg = msg[:-1].rstrip()
    lines = []
    prev = ''
    for row in msg.strip('\n').splitlines():
        bits = row.split()
        continued = bits and prev.endswith(' ') and len(prev)+len(bits[0]) >= 40
        if continued:
            lines[-1] += ' ' + row.strip()
        else:
            lines.append(row.strip())
        prev = row
    if default and lines:
        lines[-1] += ' [' + default + ']'
    return '\n'.join(lines).strip(), default


def boot(d, python=False):
    m = Machine(python=python)
    r, c = m.ram, m.cpu
    c.pc, c.s, c.p = 2061, 0xf6, 32
    r[0], r[1], r[0xba] = 47, 0x37, 8
    m.io[0x11], m.io[0xd00] = 27, 0x97
    r[2049:2049+len(d.program)-2] = d.program[2:]
    m.stop[INTRO] = 1
    if m.run(4_000_000) != 1 or c.pc != INTRO:
        raise MachineError('Avvio C64 non riuscito')
    # The distributor splash waits for a joystick interrupt. Resume at
    # its normal handoff after screen/keyboard initialisation.
    m.stop[INTRO] = 0
    c.pc, c.s, r[1] = START, 0xf6, 0x37
    r[0x326:0x328] = b'\xca\xf1'
    r[0x314:0x316] = b'\x31\xea'
    m.stop[DEVICE] = 1
    if m.run(500_000) != 1 or c.pc != DEVICE:
        raise MachineError('Inizializzazione C64 non riuscita')
    m.stop[DEVICE] = 0
    m.back()  # A read-only virtual drive is already attached.
    for pc in (READ, BYTE, STATUS, PRINT, KEY, MORE, PICTURE, LOAD, SAVE, EXIT):
        m.stop[pc] = 1
    return m


class Drive:
    def __init__(self, d):
        self.d = d
        self.buf = b''
        self.pos = 0

    def serve(self, m):
        c, r = m.cpu, m.ram
        if c.pc == READ:
            r[0x1a54], r[0x1a53] = c.x, c.a
            r[1] |= 7
            self.buf = self.d.page(c.x, c.a)
            self.pos, c.x = 0, 0
            m.acc(0)
        else:
            if self.pos >= len(self.buf):
                raise MachineError('Virtual drive overrun')
            m.acc(self.buf[self.pos])
            self.pos += 1
        m.back()


class Game:
    def __init__(self, slots=None, python=False):
        self.slots = slots or Slots()
        self.drive = Drive(disks())
        self.title, self.score, self.image = 'The Pawn', '', None
        self.python = python
        self.m = None
        self.ended = False

    def start(self):
        state, reply = initial(self.python)
        self.m = Machine(state, self.python)
        self.title, self.score, self.image = reply.title, reply.score, reply.image
        self.ended = False
        return reply

    def storage(self, saving):
        r = self.m.ram
        source = (r[0x37]<<8) | r[0x38]
        name = bytes(r[source:source+21]).split(b'\0')[0].decode('ascii','replace').strip().lower()
        start = (r[0x3b]<<8) | r[0x3c]
        length = (r[0x5b]<<8) | r[0x5c]
        if start != 0x5210 or length != FILE_BYTES:
            raise MachineError('Unexpected save layout')
        r[0x74] = 255
        r[0x57], r[0x58] = r[0x5b], r[0x5c]
        try:
            if saving:
                meta = bytes([255 if self.image is None else self.image]) + (
                    self.title+'\n'+self.score).encode('ascii')
                data = b'PW23' + bytes(r[start:start+length]) + meta
                self.slots.store(name, data)
            else:
                data = self.slots.store(name)
                if data[:4] != b'PW23' or not length+6 <= len(data) < length+120:
                    raise ValueError('Invalid save.')
                pic = data[4+length]
                meta = data[5+length:].decode('ascii').split('\n')
                if len(meta)!=2 or (pic >= 30 and pic!=255):
                    raise ValueError('Invalid save.')
                self.title, self.score = meta
                self.image = None if pic == 255 else pic
                r[start:start+length] = data[4:4+length]
        except FileNotFoundError:
            return 'Save not found. Try /SAVES.'
        except (ValueError, OSError) as exc:
            LOG.info('The Pawn: storage error %r', exc)
            return 'Check name (1-16 letters or digits), slots and permissions.'
        r[0x74] = 0
        return ('Saved ' if saving else 'Loaded ') + name + '.'

    def play(self, command):
        if self.ended or self.m is None:
            raise MachineError('No game in progress')
        if len(command) > 110 or any(not 32 <= ord(ch) < 127 for ch in command):
            raise ValueError('Use up to 110 printable characters')
        return self.advance(command.upper().encode('ascii') + b'\r')

    def advance(self, keys=b''):
        m = self.m
        c, r = m.cpu, m.ram
        text, status, changes = [], [], []
        previous = self.image
        start = c.ticks
        for _ in range(250000):
            elapsed = (c.ticks-start)&0xffffffff
            if elapsed >= 32_000_000 or m.run(32_000_000-elapsed) != 1:
                raise MachineError(f'Unexpected C64 stop at {c.pc:04x}')
            pc = c.pc
            if pc in (READ, BYTE):
                self.drive.serve(m)
            elif pc in (PRINT, STATUS):
                (text if pc == PRINT else status).append(chr(c.a))
                m.stop[pc] = 0
                m.run(1)
                m.stop[pc] = 1
            elif pc == KEY:
                if not keys:
                    break
                m.acc(keys[0])
                keys = keys[1:]
                m.back()
            elif pc == MORE and c.x == 0x13 and c.y == 0x81:
                m.back()  # BBS pagination is handled in the lower window.
            elif pc == PICTURE:
                mode, index = r[0x5c], r[0x58]
                if mode == 0:
                    self.image = None
                elif index < 30:
                    self.image = r[0x0dfd+index]  # the release's own picture map
                if previous != self.image:
                    changes.append((len(text), self.image))
                    previous = self.image
                m.back()
            elif pc in (LOAD, SAVE):
                result = self.storage(pc == SAVE)
                if previous != self.image:
                    changes.append((len(text), self.image))
                    previous = self.image
                text.extend('\n'+result+'\n')
                m.back()
            elif pc == EXIT:
                self.ended = True
                break
            else:
                raise MachineError(f'Unexpected service {pc:04x} ({c.x:02x}/{c.y:02x})')
        else:
            raise MachineError('Too many device requests')
        for line in ''.join(status).splitlines():
            if '\t' in line:
                loc, score = line.split('\t',1)
                self.title, self.score = loc.strip(), score.strip()
                self.title = self.title[:1].upper()+self.title[1:]
        raw = ''.join(text)
        formatted, default = tidy(raw)
        # Keep distinct images even if a single compound command moves several times.
        scenes = []
        for i, (pos, pic) in enumerate(changes):
            end = changes[i+1][0] if i+1 < len(changes) else len(raw)
            scenes.append((pic, tidy(raw[0 if not i else pos:end])[0]))
        return Reply(formatted, self.title, self.score, self.image, tuple(scenes),
                     self.ended, default)


@lru_cache(maxsize=2)
def initial(python=False):
    # Only the immutable fresh state is shared. Each player gets a deep copy.
    g = Game(python=python)
    g.m = boot(g.drive.d, python)
    first = g.advance()
    return bytes(g.m.mem), first
