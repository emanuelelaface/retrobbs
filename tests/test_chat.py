"""Standard-library tests; run from the BBS directory:
python -m unittest discover -s tests -v
"""
import configparser
from html.parser import HTMLParser
from pathlib import Path
import socket
import threading
import time
import unittest
from unittest.mock import patch

from plugins import chat


class FakeEncoder:
    """Relevant input/geometry properties of RetroBBS's ANSI encoder."""
    nl = '\r'
    bs = '\x08'
    ctrlkeys = {'CRSRU': '\x1b[A', 'CRSRD': '\x1b[B'}
    tml_mono = dict.fromkeys(('AT', 'HOME', 'LTGREEN', 'LTPURPLE', 'CYAN',
                             'YELLOW', 'LTBLUE', 'WHITE', 'GREY3'), object())
    non_printable = [chr(i) for i in range(32)]
    txt_geo = (40, 25)

    def decode(self, value):
        return value


class FakePETEncoder(FakeEncoder):
    """Actual RetroBBS PETSCII cursor and DELETE values, case conversion."""
    tml_mono = dict.fromkeys(('AT', 'HOME', 'LTGREEN', 'PINK', 'CYAN',
                             'YELLOW', 'LTBLUE', 'WHITE', 'GREY3'), object())
    bs = '\x14'
    ctrlkeys = {'CRSRU': '\x91', 'CRSRD': '\x11'}
    non_printable = [chr(i) for i in range(32)] + [chr(i) for i in range(128, 160)]

    def decode(self, value):
        return value.swapcase()


class FakeConn:
    """Socket-pair input, capture TML on the server side without external deps."""
    mode = 'ANSI'
    T56KVer = 0

    def __init__(self, sock, nick, encoder=None, mode='ANSI'):
        self.socket = sock
        self.socket.settimeout(2)
        self.encoder = encoder or FakeEncoder()
        self.mode = mode
        self.connected = True
        self.inbytes = 0
        self.nick = nick
        self.tml = []
        self.ready = threading.Event()

    def SendTML(self, text):
        self.tml.append(text)
        if 'Messages' in text and 'Online' in text:
            self.ready.set()

    def ReceiveStr(self, keys, maxlen):
        # The real BBS collects and returns terminal-encoded text.
        return self.nick

    def ReceiveKey(self):
        return b'\r'


class DataParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.data = ''
        self.tags = []

    def handle_data(self, data):
        self.data += data

    def handle_starttag(self, name, attrs):
        self.tags.append(name)


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.room = chat.Room()
        self.alice = self.room.join('Alice')
        self.bob = self.room.join('Bob')
        self.carl = self.room.join('Carl')

    def test_registration_and_menu(self):
        self.assertEqual(chat.setup(), ('CHAT', []))
        cfg = configparser.ConfigParser()
        cfg.read(Path(__file__).resolve().parents[1] / 'omega.ini')
        section = cfg['MAINMENUSECTION1']
        entries = {section[f'entry{i}key']: section[f'entry{i}func']
                   for i in range(1, section.getint('entries') + 1)}
        self.assertEqual(len(entries), 14)
        self.assertEqual(entries['s'], 'ESSPOS')
        self.assertEqual(entries['g'], 'C64GFX')
        self.assertEqual(entries['v'], 'CERN')
        self.assertEqual(entries['c'], 'CHAT')
        self.assertEqual(set(entries.values()),
                         {'RADIO', 'PODCAST', 'MUSIC', 'HVSC', 'CERN', 'ARTEMIS', 'CHAT', 'C64GFX', 'MUCSUFLI',
                          'APODHIRES', 'LIGHTHOUSE', 'PAWN', 'ESSPOS', 'EXIT'})
        self.assertEqual(cfg['MAIN'].getint('lines'), 5)

    def test_nicks_and_case_insensitive_collision(self):
        for nick in ('alice', 'ALL', 'all', '', 'nick space', 'a' * 11, '<CLR>'):
            self.assertIsNone(self.room.join(nick), nick)
        self.assertIsNotNone(self.room.join('Zed-1'))

    def test_simultaneous_nick_claim(self):
        barrier = threading.Barrier(8)
        results = []
        def join():
            barrier.wait()
            results.append(self.room.join('SameNick'))
        threads = [threading.Thread(target=join) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(2)
        self.assertEqual(len(results), 8)
        self.assertEqual(sum(member is not None for member in results), 1)

    def test_public_and_private(self):
        self.assertTrue(self.room.send(self.alice, None, 'hello everyone'))
        self.assertTrue(self.room.send(self.alice, self.bob, 'secret'))
        for user in (self.alice, self.bob, self.carl):
            _, messages = self.room.snapshot(user)
            self.assertIn(chat.Message('public', 'Alice: hello everyone', self.alice.color),
                          messages)
            self.assertEqual(any('secret' in post.text for post in messages),
                             user is not self.carl)
        for user, label in ((self.alice, 'PM to Bob'), (self.bob, 'PM Alice')):
            private = self.room.snapshot(user)[1][-1]
            self.assertEqual(private, chat.Message('private', label + ': secret', self.alice.color))

    def test_colors_assigned_once_and_visible_to_all_five_users(self):
        members = [self.alice, self.bob, self.carl, self.room.join('Zed'), self.room.join('Ada')]
        self.assertEqual(len({u.color for u in members}), 5)
        for user in members:
            self.room.send(user, None, 'hello')
        for viewer in members:
            users, messages = self.room.snapshot(viewer)
            target = next(user for user in users if user is not viewer)
            frame = chat._panels(viewer, users, messages, target, '', 40, 25)
            self.assertEqual(frame[0][0].color, viewer.color)
            self.assertEqual(frame[-2][0].color, target.color)
            roster = {row[2].value[2:].strip(): row[2] for row in frame[3:-3]}
            posts = {row[0].value: row[0].color for row in frame[3:-3]}
            self.assertEqual(roster['ALL'].color, 'WHITE')
            for user in members:
                self.assertEqual(posts[user.nick + ': hello'], user.color)
                if user is not viewer:
                    self.assertEqual(roster[user.nick].color, user.color)
                    self.assertEqual(roster[user.nick].reverse, user is target)

    def test_history_retains_ink_after_leaving_and_reusing_nick(self):
        self.room.send(self.bob, None, 'old post')
        self.room.leave(self.bob)
        self.room.join('NewMember')
        replacement = self.room.join('Bob')
        self.assertNotEqual(replacement.color, self.bob.color)
        self.room.send(replacement, None, 'new post')
        users, messages = self.room.snapshot(self.alice)
        frame = chat._panels(self.alice, users, messages, None, '', 40, 25)
        lines = {row[0].value: row[0].color for row in frame[3:-3]}
        self.assertEqual(lines['Bob: old post'], self.bob.color)
        self.assertEqual(lines['Bob: new post'], replacement.color)
        self.assertEqual(lines['* Bob left'], chat.SYSTEM_COLOR)

    def test_wrapped_public_and_private_lines_keep_author_ink(self):
        for target in (None, self.alice):
            self.room.send(self.bob, target, 'x' * 180)
            for viewer in (self.bob, self.alice):
                users, messages = self.room.snapshot(viewer)
                frame = chat._panels(viewer, users, messages, None, '', 40, 12)
                for row in frame[3:-3]:
                    self.assertIn('x', row[0].value)
                    self.assertEqual(row[0].color, self.bob.color)

    def test_ansi_and_low_color_clients_have_distinct_inks(self):
        for tags in (FakeEncoder.tml_mono, FakePETEncoder.tml_mono,
                     ('GREEN', 'RED', 'CYAN', 'YELLOW', 'PURPLE', 'WHITE', 'BLUE')):
            mapping = chat._terminal_colors(tags)
            inks = [mapping.get(c, c) for c in chat.USER_COLORS[:5]]
            self.assertEqual(len(set(inks)), 5)
            self.assertTrue(all(ink in tags for ink in inks))

    def test_draft_color_restored_after_update_and_scroll(self):
        for encoder, mode, ink in ((FakePETEncoder(), 'PET64', 'PINK'),
                                   (FakeEncoder(), 'ANSI', 'LTPURPLE')):
            server, client = socket.socketpair()
            with server, client:
                conn = FakeConn(server, 'Bob', encoder, mode)
                screen = chat.Screen(conn)
                screen.scroll = True
                screen.full_window = '<WINDOW top=0 bottom=24>'
                for i in range(25):
                    self.room.send(self.carl, None, 'abc' + str(i))
                screen.render(self.bob, *self.room.snapshot(self.bob), None, 'typing', '')
                self.assertTrue(conn.tml[-2].endswith('<' + ink + '>'))
                self.assertEqual(conn.tml[-1], '&gt; typing')
                self.room.send(self.alice, None, 'incoming')
                screen.render(self.bob, *self.room.snapshot(self.bob), self.carl, 'typing', '')
                self.assertIn('<SCROLL rows=1>', conn.tml[-1])
                self.assertIn('<LTGREEN>Alice: incoming', conn.tml[-1])
                self.assertTrue(conn.tml[-1].endswith('<' + ink + '>'))
                screen.echo('typing!')
                self.assertEqual(conn.tml[-1], '!')

    def test_leave_and_reused_nick_cannot_receive_old_private(self):
        self.room.leave(self.bob)
        new_bob = self.room.join('BOB')
        self.assertFalse(self.room.send(self.alice, self.bob, 'old private'))
        for user in (self.alice, new_bob, self.carl):
            self.assertNotIn('old private', str(self.room.snapshot(user)[1]))
        self.room.leave(self.bob)  # Delayed old cleanup must not remove new Bob.
        self.assertIn(new_bob, self.room.snapshot(self.alice)[0])
        self.assertEqual(chat.move_selection(self.alice, (self.alice, new_bob),
                                             self.bob, -1), None)

    def test_navigation(self):
        users, _ = self.room.snapshot(self.alice)
        self.assertIs(chat.move_selection(self.alice, users, None, 1), self.bob)
        self.assertIs(chat.move_selection(self.alice, users, self.bob, 1), self.carl)
        self.assertIs(chat.move_selection(self.alice, users, self.carl, 1), self.carl)
        self.assertIsNone(chat.move_selection(self.alice, users, self.bob, -1))

    def test_bounded_history_and_safe_messages(self):
        for i in range(150):
            self.room.send(self.bob, None, str(i))
        self.assertEqual(len(self.room.snapshot(self.alice)[1]), chat.HISTORY)
        self.assertFalse(self.room.send(self.bob, None, '\x1b[2J'))
        self.assertFalse(self.room.send(self.bob, None, 'x' * 241))

    def test_keys_ansi_and_petscii(self):
        ansi = chat.KeyDecoder(FakeEncoder(), 'ANSI')
        for seq, action in ((b'\x1b[A', 'up'), (b'\x1bOB', 'down')):
            events = [ansi.feed(b) for b in seq]
            self.assertEqual(events[:-1], [None] * (len(seq) - 1))
            self.assertEqual(events[-1], (action, ''))
        self.assertEqual([ansi.feed(b) for b in b'\x1b[5~'], [None] * 4)
        self.assertEqual(ansi.feed(127), ('delete', ''))
        self.assertEqual(ansi.feed(13), ('enter', ''))
        self.assertEqual(ansi.feed(ord('.')), ('char', '.'))
        pet = chat.KeyDecoder(FakePETEncoder(), 'PET64')
        self.assertEqual(pet.feed(0x91), ('up', ''))
        self.assertEqual(pet.feed(0x11), ('down', ''))
        self.assertEqual(pet.feed(0x14), ('delete', ''))
        self.assertEqual(pet.feed(0xC1), ('char', 'A'))

    def test_frames_fit_and_escape_tml(self):
        self.room.send(self.bob, None, '<CLR> & <PAUSE n=99>')
        users, messages = self.room.snapshot(self.alice)
        for width, height in ((22, 23), (32, 24), (40, 25), (80, 25), (22, 12)):
            frame, cursor = chat._screen(self.alice, users, messages, self.bob,
                                         'x' * chat.MAX_MESSAGE, '', width, height)
            self.assertEqual(len(frame), height)
            self.assertLess(cursor, width)
            result = ''
            for row in frame:
                parser = DataParser()
                parser.feed(row)
                self.assertEqual(len(parser.data), width - 1)
                self.assertNotIn('clr', parser.tags)
                self.assertNotIn('pause', parser.tags)
                result += parser.data
            self.assertIn('ALL', result)
            self.assertIn('Bob', result)
        frame, _ = chat._screen(self.alice, users, messages, self.bob,
                               '', '', 40, 25)
        self.assertIn('&lt;CLR&gt;', ''.join(frame))
        self.assertIn('&amp;', ''.join(frame))

    def test_roster_scroll_preserves_all(self):
        for i in range(20):
            self.room.join('Z' + str(i).zfill(2))
        users, messages = self.room.snapshot(self.alice)
        frame, _ = chat._screen(self.alice, users, messages, users[-1],
                                '', '', 40, 12)
        joined = ''.join(frame)
        self.assertIn('ALL', joined)
        self.assertIn('Z19', joined)

    def test_echo_is_incremental_even_with_full_history(self):
        for i in range(chat.HISTORY):
            self.room.send(self.bob, None, 'hello ' + str(i))
        server, client = socket.socketpair()
        with server, client:
            conn = FakeConn(server, 'ALICE', FakePETEncoder(), 'PET64')
            screen = chat.Screen(conn)
            users, messages = self.room.snapshot(self.alice)
            with patch.object(chat, '_panels', wraps=chat._panels) as panels:
                screen.render(self.alice, users, messages, None, '', '')
                conn.tml.clear()
                draft = ''
                for ch in 'abcdefghij0123456789abcdefghij':
                    draft += ch
                    screen.render(self.alice, users, messages, None, draft, '')
                    self.assertEqual(conn.tml[-1], ch)
                self.assertEqual(panels.call_count, 1)
                self.assertEqual(''.join(conn.tml), draft)
                screen.echo(draft + '<CLR>&')
                self.assertEqual(conn.tml[-1], '&lt;CLR&gt;&amp;')

    def test_input_scroll_and_delete(self):
        text = '0123456789' * 24
        for width in (22, 32, 40, 80):
            offset = changes = 0
            for n in list(range(241)) + list(reversed(range(240))):
                line, new_offset = chat._input_line(text[:n], width, offset)
                changes += new_offset != offset
                offset = new_offset
                self.assertEqual(line[2:], text[offset:n])
                self.assertEqual(line[:2], '< ' if offset else '> ')
                self.assertLessEqual(len(line), width - 2)
                if n:
                    self.assertGreater(len(line), 2)
            self.assertEqual(offset, 0)
            self.assertLess(changes, 60)

    def test_input_limit_keeps_recipient_visible(self):
        users, messages = self.room.snapshot(self.alice)
        frame, _ = chat._screen(self.alice, users, messages, self.bob, 'z' * 240,
                                chat.LIMIT_WARNING, 40, 25)
        self.assertIn('Bob (private)', frame[-3])
        self.assertIn('240', frame[-2])

    def test_petscii_bursts_leave_menu_key_unread(self):
        server, client = socket.socketpair()
        with server, client, patch.object(chat, 'ROOM', self.room):
            conn = FakeConn(server, 'DAVE', FakePETEncoder(), 'PET64')
            thread = threading.Thread(target=chat.plugFunction, args=(conn,), daemon=True)
            thread.start()
            self.assertTrue(conn.ready.wait(2))
            # The first 120 characters, two corrections and the last 120
            # characters may all arrive in one packet. Include several lines,
            # two changes of recipient and a menu key following the exit.
            lines = [str(i).zfill(3) + 'abc0123xyz' * 23 + 'abcdefg' for i in range(25)]
            packet = b''.join((s[:120] + 'xx\x14\x14' + s[120:] + '\r').upper().encode('ascii')
                              for s in lines)
            packet += b'\x11PRIVATE\r\x91PUBLIC\r.\r'
            client.sendall(packet + b'V')
            thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertEqual(conn.inbytes, len(packet))
            self.assertEqual(server.recv(1), b'V')
            self.assertTrue(conn.connected)
            users, messages = self.room.snapshot(self.alice)
            public = [post.text for post in messages if post.kind == 'public']
            self.assertEqual(public, ['dave: ' + s for s in lines + ['public']])
            private = next(post for post in messages if post.kind == 'private')
            self.assertEqual(private.text, 'PM dave: private')
            self.assertEqual(private.color, next(p.color for p in messages if p.kind == 'public'))
            self.assertNotIn(private, self.room.snapshot(self.bob)[1])
            self.assertEqual(len(users), 3)

    def test_tcp_nodelay_is_temporary(self):
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            listener.listen(1)
            with socket.create_connection(listener.getsockname(), timeout=2) as client:
                server, _ = listener.accept()
                with server, patch.object(chat, 'ROOM', self.room):
                    conn = FakeConn(server, 'Dave')
                    server.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 0)
                    thread = threading.Thread(target=chat.plugFunction, args=(conn,), daemon=True)
                    thread.start()
                    self.assertTrue(conn.ready.wait(2))
                    deadline = time.monotonic() + 2
                    while not server.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY):
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.005)
                    client.sendall(b'.\r')
                    thread.join(2)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(server.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY), 0)
                    self.assertEqual(server.gettimeout(), 2)

    def test_socket_sessions(self):
        room = chat.Room()
        sessions = []

        def start(nick, encoder=None, mode='ANSI'):
            server, client = socket.socketpair()
            conn = FakeConn(server, nick, encoder, mode)
            errors = []

            def run():
                try:
                    chat.plugFunction(conn)
                except BaseException as exc:
                    errors.append(exc)

            thread = threading.Thread(target=run, daemon=True)
            sessions.append((conn, client, thread, errors))
            thread.start()
            self.assertTrue(conn.ready.wait(3))
            return conn, client, thread, errors

        def wait_until(predicate):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                if predicate():
                    return
                time.sleep(0.02)
            self.fail('chat action timed out')

        def has(conn, value):
            return value in ''.join(conn.tml)

        with patch.object(chat, 'ROOM', room):
            try:
                a, ac, at, ae = start('Alice')
                b, bc, bt, be = start('Bob')
                c, cc, ct, ce = start('cARL', FakePETEncoder(), 'PET64')
                ac.sendall(b'hello everyone\r')
                for session in (a, b, c):
                    wait_until(lambda session=session: has(session, 'hello everyone'))

                # PET cursor-down selects Alice (first other name).
                cc.sendall(b'\x11PRIVATE\r')
                wait_until(lambda: has(a, 'PM Carl: private'))
                wait_until(lambda: has(c, 'PM to Alice: private'))
                self.assertFalse(has(b, 'private'))

                # ANSI arrow sequence split across network writes selects Bob.
                ac.sendall(b'\x1b')
                time.sleep(0.04)
                ac.sendall(b'[B')
                wait_until(lambda: has(a, 'To: Bob (private)'))
                # Preserve draft through asynchronous incoming message.
                ac.sendall(b'dra')
                wait_until(lambda: has(a, 'dra'))
                bc.sendall(b'asynchronous\r')
                wait_until(lambda: has(a, 'asynchronous'))
                ac.sendall(b'ft\r')
                wait_until(lambda: has(b, 'PM Alice: draft'))
                self.assertFalse(has(c, 'PM Alice: draft'))

                # Exit command returns normally to caller and restores timeout.
                ac.sendall(b'.\r')
                at.join(3)
                self.assertFalse(at.is_alive())
                self.assertTrue(a.connected)
                self.assertEqual(a.socket.gettimeout(), 2)
                wait_until(lambda: has(b, 'Alice left'))

                # TCP disconnect cleans membership, including PET client.
                cc.close()
                ct.join(3)
                self.assertFalse(ct.is_alive())
                wait_until(lambda: has(b, 'Carl left'))
                self.assertFalse(c.connected)

                bc.sendall(b'.\r')
                bt.join(3)
                self.assertFalse(bt.is_alive())
                for conn, client, thread, errors in sessions:
                    self.assertFalse(errors)
                self.assertEqual(room._members, {})
            finally:
                for conn, client, thread, _ in sessions:
                    client.close()
                    thread.join(3)
                    conn.socket.close()


if __name__ == '__main__':
    unittest.main()
