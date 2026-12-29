"""Portable integration tests, including non-Turbo terminals, without a running BBS."""
from html import unescape
import pkgutil
import re
import unittest
from unittest.mock import patch
import plugins
from plugins import lighthouse
from plugins.lighthouse import terminal
from plugins.lighthouse.game import STORY, ROOMS, HERE


class Encoder:
    txt_geo = (40, 25)
    tml_mono = {}
    def_gfxmode = 1
    name = 'PET64'
    back = '_'
    bs = '\x14'
    nl = '\r'

    def decode(self, raw):
        if self.name == 'ASCII':
            return raw
        return chr(ord(raw) - 128) if 193 <= ord(raw) <= 218 else raw.swapcase()

    def get_bitmap_stream(self, planes, colors, border, mode, lines, show):
        assert (colors, border, mode, lines, show) == ([0, 0], b'\0', 1, 25, True)
        assert list(map(len, planes)) == [8000, 1000, 1000]
        return b''.join(planes)


class Link:
    def __init__(self, keys=b'', turbo=True, missing=()):
        self.connected = True
        self.encoder = Encoder()
        if not turbo:
            self.encoder.name = 'ASCII'
        self.mode = self.encoder.name
        self.T56KVer = 0.7 if turbo else 0
        self.missing = missing
        self.keys = bytearray(keys)
        self.output = []

    def QueryFeature(self, n):
        if not self.T56KVer:
            raise AssertionError('No feature probes on a text connection')
        return 128 if n in self.missing else 0

    def Receive(self, n):
        assert n == 1
        return bytes([self.keys.pop(0)]) if self.keys else b''

    def SendTML(self, s):
        self.output.append(s)

    def Sendallbin(self, b):
        self.output.append(b)

    def frames(self):
        return [s for s in self.output if isinstance(s,bytes)]

    def text(self):
        return ''.join(s for s in self.output if isinstance(s,str))


def bits(image):
    return (HERE/'images'/image).read_bytes()[2:-1]


class Screen(unittest.TestCase):
    def test_registration(self):
        self.assertIn('lighthouse', [mod.name for mod in pkgutil.iter_modules(plugins.__path__)])
        self.assertEqual(lighthouse.setup(), ('LIGHTHOUSE', []))

    def test_complete_disk_art(self):
        names = {r['image'] for r in ROOMS.values()}
        names.update([STORY['cover'], STORY['end']['image'], ROOMS[9]['arrival']['image']])
        self.assertEqual(names, {p.name for p in (HERE/'images').glob('*.KLA')})
        self.assertEqual(len(names), 26)
        for name in names:
            planes, bg = terminal.koala(name)
            self.assertEqual(b''.join(planes), bits(name))
            self.assertEqual(bg, 0)

    def test_images_and_navigation(self):
        # Three pauses: cover, instructions, pier. DEL corrects the key command.
        link = Link(b'   LOOK\r\xce\r TAKE KEZ\x14Y\rINVENTORY\rS\r IMAGE\r EXIT\r')
        lighthouse.plugFunction(link)
        self.assertTrue(link.connected)
        self.assertFalse(link.keys)
        self.assertEqual(link.frames(), [bits(n+'.KLA') for n in ('00','06A','01','06B','06B')])
        self.assertIn('You take the key.', link.text())
        self.assertIn('You are carrying:', link.text())
        for i, out in enumerate(link.output):
            if isinstance(out, bytes):
                self.assertIn('<SPLIT row=13 multi=True bgtop=0 bgbottom=0', link.output[i+1])
        self.assertIn('<SPLIT row=0', link.output[-1])
        self.assertIn('<WINDOW top=0 bottom=24>', link.output[-1])
        self.assertIn('<CURSOR>', link.output[-1])

    def test_plain_text_and_no_split(self):
        for link in (Link(b' n\rtake key\rlook\rEXIT\r', False),
                     Link(b' N\rTAKE KEY\rEXIT\r', missing=(terminal.BLKTR,)),
                     Link(b'   N\r TAKE KEY\rEXIT\r', missing=(terminal.SPLIT,))):
            lighthouse.plugFunction(link)
            self.assertTrue(link.connected)
            self.assertIn('You take the key.', link.text())
            self.assertNotIn('row=13', link.text())
            self.assertEqual(len(link.frames()), 3 if terminal.SPLIT in link.missing else 0)

    def test_invalid_file_and_connection_loss(self):
        with patch.object(terminal, 'koala', side_effect=ValueError('bad file')):
            link = Link(b' EXIT\r')
            with self.assertLogs(terminal.LOG, 'WARNING'):
                lighthouse.plugFunction(link)
            self.assertIn('The Pier', link.text())
            self.assertFalse(link.frames())
        for keys in (b'', b' ', b'  ', b'   ', b'   N\r'):
            link = Link(keys)
            lighthouse.plugFunction(link)
            self.assertFalse(link.connected)
        link = Link(b'_')
        lighthouse.plugFunction(link)
        self.assertTrue(link.connected)
        self.assertIn('row=0', link.output[-1])

    def test_every_room_fits(self):
        for loc in ROOMS:
            conn = Link(b'    ')
            s = terminal.Session(conn)
            s.active_split = True
            reply = s.game.enter(loc)
            s.display(reply)
            self.assertEqual(conn.text().count('SPACE for more'), 0)
            for block in conn.output:
                if isinstance(block, bytes) or '<BR>' not in block:
                    continue
                rows = block.split('<BR>')
                self.assertLessEqual(len(rows), 12)
                for line in rows:
                    self.assertLessEqual(len(unescape(re.sub('<[^>]+>', '', line))), 39)

    def test_pagination_and_input(self):
        conn = Link(b'   <CLR>\rEXIT\r')
        lighthouse.plugFunction(conn)
        self.assertNotIn('<CLR>\r', conn.text())
        self.assertIn('&gt; CLR', conn.text())
        conn = Link(b'   ')
        session = terminal.Session(conn)
        session.active_split = True
        session.display(terminal.Game().start())
        from plugins.lighthouse.game import Reply
        session.display(Reply('\n'.join('line%02d' % i for i in range(24))))
        self.assertEqual(conn.text().count('SPACE for more'), 2)
        for i in range(24):
            self.assertIn('line%02d' % i, conn.text())


if __name__ == '__main__':
    unittest.main()
