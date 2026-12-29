"""OmegaBBS local multi-user chat (one room per BBS process).

The room shares only in-memory data. Each BBS connection thread owns its own
socket, terminal parser, selection and draft; no cross-thread terminal writes.
"""
from collections import Counter, deque
from dataclasses import dataclass, field
from html import escape
import re
import select
import socket
import string
from threading import Lock
from time import monotonic
from textwrap import wrap

MAX_NICK = 10
MAX_MESSAGE = 240
LIMIT_WARNING = f'{MAX_MESSAGE} max: ENTER or DEL'
HISTORY = 100
ROOM_INTERVAL = 0.08
TYPING_PAUSE = 0.12
MAX_REFRESH_DELAY = 0.4
NICK_KEYS = string.ascii_letters + string.digits + '-'
MESSAGE_KEYS = set(string.printable[:-5])  # printable ASCII, including space
NICK_RE = re.compile(r'[A-Za-z0-9-]{1,10}')

# Bright PETSCII inks on black. The first five cover all Omega64 lines.
USER_COLORS = ('LTGREEN', 'PINK', 'CYAN', 'YELLOW', 'LTBLUE',
               'WHITE', 'PURPLE', 'GREEN', 'ORANGE')
SYSTEM_COLOR = 'GREY3'


def _terminal_colors(tags):
    """Translate only at display time, so ANSI and 8-colour clients can join."""
    alternatives = {
        'LTGREEN': ('GREEN',), 'PINK': ('LTPURPLE', 'RED'),
        'LTBLUE': ('PURPLE', 'BLUE'), 'ORANGE': ('RED', 'DYELLOW'),
        'GREY3': ('GREY',), 'CYAN': ('GREEN',), 'YELLOW': ('WHITE',),
    }
    return {name: next((tag for tag in choices if tag in tags), 'WHITE')
            for name, choices in alternatives.items() if name not in tags}


def setup():
    return 'CHAT', []


@dataclass(eq=False)
class Member:
    nick: str
    color: str
    messages: deque = field(default_factory=lambda: deque(maxlen=HISTORY))


@dataclass(frozen=True)
class Message:
    # Keep the original ink, even after a disconnect or a nickname change.
    # Never retain the sender's Member object or their private history here.
    kind: str
    text: str
    color: str


class Room:
    """Membership and delivery are atomic; never do socket I/O under the lock."""

    def __init__(self):
        self._lock = Lock()
        self._members = {}

    def join(self, nick):
        if not NICK_RE.fullmatch(nick) or nick.casefold() == 'all':
            return None
        with self._lock:
            key = nick.casefold()
            if key in self._members:
                return None
            # Assign inside the membership lock. Joining, leaving, and sorting
            # the roster never change the colours of the remaining visitors.
            counts = Counter(user.color for user in self._members.values())
            member = Member(nick, min(USER_COLORS, key=counts.__getitem__))
            self._members[key] = member
            self._announce('* ' + nick + ' joined')
            return member

    def _active(self, member):
        return self._members.get(member.nick.casefold()) is member

    def _announce(self, text):
        notice = Message('system', text, SYSTEM_COLOR)
        for member in self._members.values():
            member.messages.append(notice)

    def leave(self, member):
        with self._lock:
            if self._active(member):
                del self._members[member.nick.casefold()]
                self._announce('* ' + member.nick + ' left')

    def snapshot(self, member):
        with self._lock:
            users = tuple(sorted(self._members.values(),
                                 key=lambda user: user.nick.casefold()))
            return users, tuple(member.messages)

    def send(self, sender, target, message):
        # Even if called outside the UI, never accept controls or unbounded input.
        if (not message.strip() or len(message) > MAX_MESSAGE or
                any(char not in MESSAGE_KEYS for char in message)):
            return False
        with self._lock:
            if not self._active(sender):
                return False
            if target is None:
                post = Message('public', sender.nick + ': ' + message, sender.color)
                for user in self._members.values():
                    user.messages.append(post)
            elif target is not sender and self._active(target):
                sender.messages.append(Message('private', 'PM to ' + target.nick + ': ' + message,
                                               sender.color))
                target.messages.append(Message('private', 'PM ' + sender.nick + ': ' + message,
                                               sender.color))
            else:
                # A stale session must never become ALL, or a new session reusing the nick.
                return False
            return True


ROOM = Room()


class KeyDecoder:
    """Parse native encoder keys, including fragmented ANSI/VT52 arrows."""

    def __init__(self, encoder, mode):
        self.encoder = encoder
        self.mode = mode
        self.pending = ''
        self.deadline = 0.0
        self.keys = {encoder.nl: 'enter', encoder.bs: 'delete'}
        for key, action in (('CRSRU', 'up'), ('CRSRD', 'down')):
            value = encoder.ctrlkeys.get(key)
            if value:
                self.keys[value] = action
        if mode == 'ANSI':
            self.keys.update({'\x1b[A': 'up', '\x1b[B': 'down',
                              '\x1bOA': 'up', '\x1bOB': 'down',
                              '\x7f': 'delete'})
        self.escape_keys = any(key.startswith('\x1b') for key in self.keys)

    def feed(self, byte):
        now = monotonic()
        char = chr(byte)
        if self.pending and now > self.deadline:
            self.pending = ''
        if self.pending or (char == '\x1b' and self.escape_keys):
            self.pending += char
            self.deadline = now + 0.5
            seq = self.pending
            if seq in self.keys:
                self.pending = ''
                return self.keys[seq], ''
            # Ignore other cursor/function-key sequences, rather than inserting
            # their printable suffix into the message.
            if (any(key.startswith(seq) for key in self.keys) or
                    (seq.startswith('\x1b[') and len(seq) < 16
                     and (len(seq) == 2 or not ('@' <= seq[-1] <= '~')))):
                return None
            self.pending = ''
            return None
        if char in self.keys:
            return self.keys[char], ''
        if 'PET' in self.mode and 0xC1 <= byte <= 0xDA:
            char = chr(byte - 96)
        if char in self.encoder.non_printable or byte < 32 or byte == 127:
            return None
        try:
            decoded = self.encoder.decode(char)
        except (UnicodeError, ValueError):
            return None
        if len(decoded) == 1 and decoded in MESSAGE_KEYS:
            return 'char', decoded
        return None


def move_selection(member, users, target, direction):
    options = (None,) + tuple(user for user in users if user is not member)
    if target not in options:
        return None
    index = options.index(target)
    return options[max(0, min(len(options) - 1, index + direction))]


@dataclass(frozen=True)
class Cell:
    value: str
    width: int
    color: str = 'WHITE'
    reverse: bool = False

    def tml(self, width=None, colors=None):
        """Escape user text exactly once, including '<', '>' and '&'."""
        size = self.width if width is None else width
        text = escape(self.value[:size].ljust(size), quote=False)
        ink = colors.get(self.color, self.color) if colors else self.color
        return ('<RVSON>' if self.reverse else '') + '<' + ink + '>' + text + (
            '<RVSOFF>' if self.reverse else '')


def _panels(member, users, messages, target, status, columns, height):
    """Build the room area only. Each column can change independently."""
    width = columns - 1
    right = max(MAX_NICK + 2, min(16, columns // 3))
    left = width - right - 1
    rows = height - 7
    others = [user for user in users if user is not member]
    selected = others.index(target) if target in others else -1
    visible_count = rows - 1
    start = max(0, selected - visible_count + 1)
    names = [(None, 'ALL')] + [(user, user.nick)
                              for user in others[start:start + visible_count]]
    # Wrap only the visible tail, even in a busy room.
    history = deque(maxlen=rows)
    for post in reversed(messages):
        lines = wrap(post.text, width=left, break_long_words=True, break_on_hyphens=False)
        remaining = rows - len(history)
        history.extendleft(Cell(line, left, post.color) for line in reversed(lines[-remaining:]))
        if len(history) == rows:
            break

    border = Cell('-' * width, width, 'CYAN')
    separator = Cell('|', 1, 'CYAN')
    frame = [
        (Cell((' Omega Chat: ' if width >= 24 else 'Chat: ') + member.nick, width, member.color, True),),
        (Cell('Messages', left, 'YELLOW'), separator, Cell('Online ' + str(len(users)), right, 'YELLOW')),
        (border,)
    ]
    for row in range(rows):
        transcript = history[row] if row < len(history) else Cell('', left)
        if row < len(names):
            user, label = names[row]
            active = target is user
            marker = '>' if active else ' '
            name = (marker + ' ' + label)[:right]
            # Indicate additional peers without hiding the ALL row.
            if row == 1 and start > 0:
                name = name[:right - 1].ljust(right - 1) + '^'
            if row == rows - 1 and start + visible_count < len(others):
                name = name[:right - 1].ljust(right - 1) + 'v'
            roster = Cell(name, right, user.color if user else 'WHITE', active)
        else:
            roster = Cell('', right)
        frame.append((transcript, separator, roster))

    to_color = 'WHITE'
    if status and status != LIMIT_WARNING:
        to_text = status
        to_color = 'YELLOW'
    elif target is None:
        to_text = 'To: ALL (public)'
    elif target in users:
        to_text = 'To: ' + target.nick + ' (private)'
        to_color = target.color
    else:
        to_text = 'To: ' + target.nick + ' (left!)'
    hint = ('Up/Dn select  . + Enter exits' if width >= 29 else 'Up/Dn  .+Enter exits')
    if status == LIMIT_WARNING:
        hint = status
    frame += [
        (border,),
        (Cell(to_text, width, to_color, True),),
        (Cell(hint, width, 'CYAN'),)
    ]
    return tuple(frame)


def _input_line(draft, columns, offset=0):
    """Scroll in half-line steps so long drafts also get single-byte echo."""
    size = columns - 4  # prompt, cursor and unused rightmost column
    step = size // 2
    if len(draft) > offset + size:
        offset += ((len(draft) - offset - size + step - 1) // step) * step
    elif len(draft) <= offset:
        offset = max(0, len(draft) - step)
    return ('< ' if offset else '> ') + draft[offset:], offset


def _screen(member, users, messages, target, draft, status, columns, height):
    """Full TML view, useful for previews and geometry checks."""
    panels = _panels(member, users, messages, target, status, columns, height)
    frame = tuple(''.join(cell.tml() for cell in row) for row in panels)
    line, _ = _input_line(draft, columns)
    return frame + (Cell(line, columns - 1, member.color).tml(),), len(line)


class Screen:
    def __init__(self, conn):
        self.conn = conn
        self.columns, self.height = conn.encoder.txt_geo
        self.colors = _terminal_colors(conn.encoder.tml_mono)
        self.direct = bool(conn.encoder.tml_mono.get('AT'))
        self.scroll = False
        self.home = 'HOME' in conn.encoder.tml_mono
        self.blink = 'CURSOR' in conn.encoder.tml_mono
        self.full_window = ''
        if conn.T56KVer > 0:
            # Resolve capabilities before the nickname prompt. QueryFeature can
            # read a reply from the keyboard socket, so never probe while typing.
            self.direct = self.direct or conn.QueryFeature(0xB0) < 0x80
            self.blink = self.blink or conn.QueryFeature(0xB2) < 0x80
            if conn.QueryFeature(0xB5) < 0x80:
                self.full_window = f'<WINDOW top=0 bottom={self.height-1}>'
                self.scroll = (conn.T56KVer >= 0.7 and self.direct and
                               conn.QueryFeature(0xB6) < 0x80)
        self.cursor_off = '<CURSOR enable=False>' if self.blink else ''
        self.cursor_on = '<CURSOR>' if self.blink else ''
        self.previous = None
        self.state = None
        self.line = ''
        self.offset = 0

    @property
    def supported(self):
        ctrl = self.conn.encoder.ctrlkeys
        return (self.columns >= 22 and self.height >= 12 and
                (self.direct or self.home) and
                'CRSRU' in ctrl and 'CRSRD' in ctrl)

    def at(self, x, y):
        if self.direct:
            return f'<AT x={x} y={y}>'
        return '<HOME>' + (f'<CRSRD n={y}>' if y else '') + (
            f'<CRSRR n={x}>' if x else '')

    def reset(self):
        self.conn.SendTML('<SETOUTPUT><TEXT border=0 background=0>'
                          f'<SPLIT row=0 mode={self.conn.mode}>'
                          f'{self.full_window}<RVSOFF><LOWER><CLR>{self.cursor_on}')
        self.previous = self.state = None
        self.line = ''
        self.offset = 0

    def echo(self, draft):
        """The terminal is already parked at the end of the draft in our ink."""
        line, self.offset = _input_line(draft, self.columns, self.offset)
        old = self.line
        if old == line:
            return
        if line.startswith(old):
            # One printable character = one byte on PETSCII. No repositioning,
            # full-line padding, cursor toggles, or room formatting per key.
            suffix = line[len(old):]
            self.conn.SendTML(escape(suffix, quote=False))
        else:
            common = 0
            while common < min(len(line), len(old)) and old[common] == line[common]:
                common += 1
            erase = max(0, len(old) - len(line))
            back = len(old) - common
            update = line[common:] + ' ' * erase
            # Use overwrite instead of the slow line-shifting PETSCII DELETE.
            # Group the complete edit into a single write on Commodore terminals.
            left = self.conn.encoder.ctrlkeys.get('CRSRL')
            if 'PET' in self.conn.mode and left:
                move = left * back
                tail = left * erase
                if self.conn.T56KVer and self.direct:
                    if back > 5:
                        move = self.conn.T56KCmd.setCRSR(common, self.height - 1)
                    if erase > 5:
                        tail = self.conn.T56KCmd.setCRSR(len(line), self.height - 1)
                self.conn.Sendall(move + self.conn.encoder.encode(update) + tail)
            else:
                move = self.at(common, self.height - 1) if back > 1 else '<CRSRL>'
                tail = self.at(len(line), self.height - 1) if erase else ''
                self.conn.SendTML(move + escape(update, quote=False) + tail)
        self.line = line

    def _scroll_history(self, old, frame):
        """Scroll the message window in hardware when supported by RetroTerm.

        The window covers both columns. Shift the cached roster too, so the
        normal cell comparison restores all displaced names and separators.
        """
        top, bottom = 3, self.height - 4  # bottom is exclusive
        before = [row[0] for row in old[top:bottom]]
        after = [row[0] for row in frame[top:bottom]]
        if before == after or not before[-1].value:
            return '', old
        for n in range(1, len(before) // 2 + 1):
            if before[n:] == after[:-n]:
                shifted = old[:top] + old[top+n:bottom] + (None,) * n + old[bottom:]
                return (f'<WINDOW top={top} bottom={bottom-1}><SCROLL rows={n}>'
                        + self.full_window), shifted
        return '', old

    def _paint(self, frame, draft_color):
        old = self.previous
        commands = []
        if old and self.scroll:
            scroll, old = self._scroll_history(old, frame)
            if scroll:
                commands.append(scroll)
        for y, row in enumerate(frame):
            prev = old[y] if old else None
            if row == prev:
                continue
            changed = [i for i, cell in enumerate(row) if not prev or cell != prev[i]]
            first, last = changed[0], changed[-1]
            # Only send new text and the spaces needed to erase older text.
            end = row[last]
            last_width = end.width
            if not end.reverse and (not prev or not prev[last].reverse):
                last_width = min(end.width, max(len(end.value),
                                 len(prev[last].value) if prev else 0))
            if first == last and last_width == 0:
                continue
            x = sum(cell.width for cell in row[:first])
            commands.append(self.at(x, y))
            commands.extend(cell.tml(colors=self.colors) for cell in row[first:last])
            if last_width:
                commands.append(end.tml(last_width, self.colors))
        if commands:
            ink = self.colors.get(draft_color, draft_color)
            self.conn.SendTML(self.cursor_off + ''.join(commands) +
                              self.at(len(self.line), self.height - 1) +
                              '<' + ink + '>' + self.cursor_on)
        self.previous = frame

    def render(self, member, users, messages, target, draft, status):
        state = (member, users, messages, target, status)
        if state != self.state:
            self._paint(_panels(member, users, messages, target, status,
                                self.columns, self.height), member.color)
            self.state = state
        self.echo(draft)


def _read_keys(sock, newline):
    """Read an immediately available burst up to and including the first RETURN.

    Never take a BBS menu key from the socket after the chat exit command.
    Only this connection's thread reads the socket. MSG_PEEK does not consume.
    """
    data = sock.recv(512, socket.MSG_PEEK)
    if not data:
        return b''
    end = data.find(newline)
    return sock.recv(len(data) if end < 0 else end + len(newline))


def _enable_nodelay(sock):
    """Keep short echoes out of TCP's Nagle/delayed-ACK interaction."""
    if sock.family in (socket.AF_INET, socket.AF_INET6):
        try:
            old = sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY)
            if not old:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            return old
        except OSError:
            pass
    return None


def plugFunction(conn):
    """Invoked by entryNfunc = CHAT; return normally to the BBS menu."""
    screen = Screen(conn)
    if not screen.supported:
        conn.SendTML('<CLR><YELLOW>Chat needs a terminal with cursor keys '
                     'and a 22x12 or larger screen.<BR>Press RETURN.')
        conn.ReceiveKey()
        return

    member = None
    old_timeout = conn.socket.gettimeout()
    old_nodelay = None
    try:
        # Initialize features and terminal state before requesting input.
        screen.reset()
        while conn.connected:
            conn.SendTML('<CLR><CYAN><RVSON> Omega64 Chat <RVSOFF><BR><BR>'
                         '<WHITE>Choose your nick (1-10 chars).<BR>'
                         'Letters, digits, hyphen.<BR>Empty = back.<BR><BR>'
                         '<YELLOW>Nick: <WHITE>')
            # ReceiveStr returns terminal-encoded text, not Unicode.
            nick = conn.encoder.decode(conn.ReceiveStr(NICK_KEYS, MAX_NICK))
            if not conn.connected or not nick:
                return
            member = ROOM.join(nick)
            if member is not None:
                break
            conn.SendTML('<BR><YELLOW>Nick unavailable.<BR><PAUSE n=1>')
        if member is None:
            return

        # No second negotiation between the nick and the first message.
        conn.SendTML('<CLR>')
        conn.socket.settimeout(10)
        keys = KeyDecoder(conn.encoder, conn.mode)
        newline = conn.encoder.nl.encode('latin1')
        draft = ''
        target = None  # None specifically represents ALL.
        status = ''
        screen.render(member, *ROOM.snapshot(member), target, draft, status)
        old_nodelay = _enable_nodelay(conn.socket)
        last_refresh = monotonic()
        next_refresh = last_refresh + ROOM_INTERVAL

        while conn.connected:
            # This deadline is for room updates only. A single incoming key
            # wakes select immediately and is echoed after the current burst.
            now = monotonic()
            if now >= next_refresh:
                screen.render(member, *ROOM.snapshot(member), target, draft, status)
                last_refresh = monotonic()
                next_refresh = last_refresh + ROOM_INTERVAL
            if not conn.connected:
                break
            try:
                ready, _, _ = select.select([conn.socket], [], [],
                                             max(0, next_refresh - monotonic()))
                if not ready:
                    continue
                raw = _read_keys(conn.socket, newline)
            except (OSError, ValueError):
                conn.connected = False
                break
            if not raw:
                conn.connected = False
                break
            conn.inbytes += len(raw)

            old_status = status
            edited = selected = submitted = False
            for byte in raw:
                event = keys.feed(byte)
                if event is None:
                    continue
                action, char = event
                if action in ('up', 'down'):
                    users, _ = ROOM.snapshot(member)
                    target = move_selection(member, users, target,
                                            -1 if action == 'up' else 1)
                    status = ''
                    selected = True
                elif action == 'delete':
                    draft = draft[:-1]
                    edited = True
                    if status == LIMIT_WARNING:
                        status = ''
                elif action == 'enter':
                    if draft == '.':
                        return
                    if draft.strip():
                        if ROOM.send(member, target, draft):
                            draft = ''
                            status = ''
                        else:
                            # Never redirect a private draft if the peer left.
                            status = 'User left. Pick target.'
                        submitted = True
                elif action == 'char':
                    if len(draft) < MAX_MESSAGE:
                        draft += char
                        edited = True
                    if len(draft) == MAX_MESSAGE:
                        status = LIMIT_WARNING

            screen.echo(draft)
            if selected or status != old_status:
                next_refresh = 0
            elif submitted:
                next_refresh = min(next_refresh, monotonic() + 0.025)
            elif edited:
                # Coalesce other users' traffic while the keyboard is busy,
                # but keep incoming messages live even during sustained typing.
                next_refresh = min(last_refresh + MAX_REFRESH_DELAY,
                                   monotonic() + TYPING_PAUSE)
    finally:
        if member is not None:
            ROOM.leave(member)
        try:
            conn.socket.settimeout(old_timeout)
            if old_nodelay is not None:
                conn.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, old_nodelay)
        except OSError:
            conn.connected = False
        if conn.connected:
            # Restore full screen and cursor; the main loop redraws MAINMENU.
            conn.SendTML(f'<RVSOFF>{screen.full_window}<WHITE>{screen.cursor_on}<CLR>')
