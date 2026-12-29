"""Offline checks for the CERN plugin. A drawing stands in for LHC Page 1."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

try:
    # The BBS loads these two first. Without them cern.py would be a circular import.
    import common.turbo56k
    import common.audio
    from common.imgcvt import gfxmodes
    from plugins import cern
except ImportError as exc:
    raise unittest.SkipTest(f'BBS dependencies unavailable: {exc}')
from test_muc_photos import Session, pixel

# A frame around each panel, in the colour that identifies it. VIC-II inks on the right.
PANELS = {'Intensity': ('#ff0000', 2), 'Luminosity': ('#00ff00', 5),
          'Status': ('#ffff00', 7), 'BIS': ('#ffffff', 1)}


def page(beam=True):
    img = Image.new('RGB', (1024, 768))
    draw = ImageDraw.Draw(img)
    for title, (left, top, right, bottom) in cern._panel_boxes(*img.size).items():
        if beam or title in ('Status', 'BIS'):
            draw.rectangle((left, top, right-1, bottom-1), outline=PANELS[title][0], width=5)
    return img


class CernTests(unittest.TestCase):
    def run_keys(self, keys, source, **options):
        conn = Session(keys, **options)
        conn.id, conn.bbs = 1, None
        conn.style = SimpleNamespace(BoColor=0, BgColor=0)
        with patch.object(cern, '_fetch_dashboard', side_effect=[source]), patch.object(cern, '_LOG'):
            cern.plugFunction(conn)
        self.assertTrue(conn.output[-1].endswith('<CURSOR>'))
        return conn

    def shown(self, conn):
        names = {ink: title for title, (_, ink) in PANELS.items()}
        for frame in conn.binary:
            self.assertEqual(frame[:6], bytes.fromhex('ff 93 01 01 3e 7a'))
            self.assertEqual((len(frame), frame[-1]), (31301, 254))
        inks = [[pixel(frame[6:-1], x, y, field) for field in (0, 1) for x, y in ((0, 0), (279, 183))]
                for frame in conn.binary]
        self.assertTrue(all(len(set(corners)) == 1 for corners in inks))
        return [names[corners[0]] for corners in inks]

    def test_every_key_of_the_viewer_gets_a_picture(self):
        conn = self.run_keys(b' \x11\x1d\x9d\r\rv-Q ', page())
        self.assertEqual(self.shown(conn), ['Intensity', 'Luminosity', 'Status', 'BIS', 'Status',
                                            'BIS', 'Intensity', 'Intensity', 'BIS'])
        self.assertEqual(conn.keys, b' ')    # Q leaves
        self.assertIn('BIS 4/4', ''.join(conn.output))

    def test_shutdown_leaves_out_the_black_charts(self):
        conn = self.run_keys(b'  _', page(beam=False))
        self.assertEqual(self.shown(conn), ['Status', 'BIS', 'Status'])
        self.assertIn('Status 1/2', ''.join(conn.output))

    def test_lost_line(self):
        conn = self.run_keys(b' ', page())
        self.assertFalse(conn.connected)
        self.assertEqual(len(conn.binary), 2)

    def test_cern_is_down(self):
        conn = self.run_keys(b' ', OSError('timeout'))
        self.assertIn('Unable to load', ''.join(conn.output))
        self.assertFalse(conn.binary)

    def test_other_terminals_keep_their_bitmap(self):
        sent = []
        keys = iter((' ', '_'))
        with patch.object(cern, 'SendBitmap', side_effect=lambda conn, img, **kw: sent.append((img.size, kw))), \
                patch.object(Session, 'ReceiveKey', create=True, side_effect=lambda wanted: next(keys)):
            conn = self.run_keys(b'', page(), muc=False)
        self.assertFalse(conn.binary)
        self.assertEqual([size for size, _ in sent], [(320, 200)] * 2)
        self.assertEqual(sent[0][1]['gfxmode'], gfxmodes.C64HI)


if __name__ == '__main__':
    unittest.main()
