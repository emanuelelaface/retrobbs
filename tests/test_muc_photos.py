"""Offline gallery checks. No external files, network, ROMs or live BBS needed."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from plugins import mucsufli as gallery
from plugins import _mucencode as encoder


class Session:
    def __init__(self, keys, muc=True, koa=True):
        self.encoder = SimpleNamespace(
            name='PET64', nl='\r', bs='\x14', back='_', txt_geo=(40, 25),
            tml_mono={'AT': True, 'HOME': True}, tml_multi={},
            ctrlkeys={'CRSRU':'\x91', 'CRSRD':'\x11', 'CRSRL':'\x9d', 'CRSRR':'\x1d'},
            decode=lambda raw:raw)
        self.keys, self.connected = bytearray(keys), True
        self.mode, self.T56KVer = 'PET64', 0.8
        self.muc, self.koa = muc, koa
        self.output, self.binary = [], []

    def QueryFeature(self, op):
        if op in (0x81, 0x82, 0x92):
            return 1 if self.koa else 128
        return {0x93: 4, 0xa4: 1}.get(op, 128)

    def QueryClient(self, n):
        return {'GFXModes': 128 if self.muc else 0}

    def Receive(self, n):
        return bytes([self.keys.pop(0)]) if self.keys else b''

    def SendTML(self, text):
        self.output.append(text)

    def Sendallbin(self, data):
        self.binary.append(data)


def pixel(data, x, y, field):
    # Independent reference, programmed exactly like the 1.0.1 viewer.
    n = 2*(91-y) if y < 92 else 2*(y-92)+1
    row = 14 + n*170
    pos = row + 35*field + x//8
    if data[pos+70] & (128 >> (x % 8)):
        return data[pos] >> 4
    sx = x - 8 - 2*field
    if 0 <= sx < 240:
        code = (data[row+140+15*field+sx//16] >> (6-2*((sx//4)%4))) & 3
        if code:
            return data[7*field + (0, 0, 2+sx//48, 1)[code]]
    return data[pos] & 15


class PhotoTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name)
        cfg = patch.object(gallery, 'DATA', self.path)
        cfg.start()
        self.addCleanup(cfg.stop)
        gallery._converted.cache_clear()
        self.addCleanup(gallery._converted.cache_clear)

    def photo(self, name):
        y, x = np.indices((184, 280))
        src = np.stack((x*255//279, y*255//183, (x*7 + y*3) % 256), 2).astype('uint8')
        Image.fromarray(src).save(self.path/name)
        return self.path/name

    def test_jpeg_and_png_protocol_cache_and_controls(self):
        self.photo('A.JpEg')
        self.photo('B.PNG')
        c = Session(b'\rVVVMV +Q')
        with patch.object(encoder, 'convert', wraps=encoder.convert) as convert:
            gallery.plugFunction(c)
            self.assertEqual(convert.call_count, 3)  # two MUC files and just one KOA
        self.assertEqual([frame[1] for frame in c.binary], [147]*4+[129]+[147]*3)
        self.assertEqual([f[3] for f in c.binary[:4]], [0, 1, 2, 3])
        self.assertEqual(c.binary[0], c.binary[5])
        self.assertEqual(c.binary[0], c.binary[7])
        self.assertNotEqual(c.binary[0], c.binary[6])
        self.assertEqual(c.binary[0][:6], bytes.fromhex('ff 93 01 00 3e 7a'))
        self.assertEqual(len(c.binary[0]), 31301)
        self.assertLessEqual(max(c.binary[0][6:20]), 15)
        self.assertEqual(c.binary[0][-1], 254)
        self.assertEqual(len(list(self.path.iterdir())), 2)
        self.assertIn('<TEXT', c.output[-1])

    def test_native_pixel_order_and_transparency(self):
        img = Image.new('RGBA', (280, 184), (255, 255, 255, 0))
        for y in (0, 91, 93, 183):
            for x in range(0, 280, 2):
                img.putpixel((x, y), (255, 255, 255, 255))
        img.save(self.path/'marks.png')
        data = gallery.packet(1, True)[6:-1]
        for field in (0, 1):
            for y in range(184):
                for x in (0, 1, 24, 55, 144, 151, 248, 249, 278, 279):
                    self.assertEqual(pixel(data, x, y, field),
                                     int(y in (0, 91, 93, 183) and x % 2 == 0))

    def test_underlays_and_bitmap_agree_with_the_encoder(self):
        self.photo('test.png')
        results = []
        real = encoder._field

        def observe(*args):
            result = real(*args)
            results.append(result[0].reshape(184, 280))
            return result
        with patch.object(encoder, '_field', side_effect=observe):
            data = gallery.packet(1, True)[6:-1]
        self.assertTrue(np.any(results[0] != results[1]))
        for field in (0, 1):
            self.assertTrue(any(data[14+i*170+140+field*15+j] for i in range(184) for j in range(15)))
            # The C64 viewer needs the first sprite to draw a black border.
            self.assertFalse(any(data[14+i*170+140+field*15+j] for i in range(184) for j in range(3)))
            actual = [[pixel(data, x, y, field) for x in range(280)] for y in range(184)]
            np.testing.assert_array_equal(actual, results[field])

    def decoded(self, data):
        return [np.array([[pixel(data, x, y, field) for x in range(280)] for y in range(184)])
                for field in (0, 1)]

    def test_painted_dots_are_exact_and_still(self):
        # Any two inks in each strip of eight dots. No compromise is needed.
        rng = np.random.default_rng(3)
        pairs = rng.integers(0, 16, (184, 35, 2)).repeat(8, axis=1)
        dots = np.take_along_axis(pairs, rng.integers(0, 2, (184, 280, 1)), axis=2)[:, :, 0]
        for field in self.decoded(encoder.paint(dots)):
            np.testing.assert_array_equal(field, dots)

    def test_third_ink_of_a_strip_uses_a_sprite(self):
        dots = np.zeros((184, 280), dtype=int)
        dots[:, 80:88] = 6, 6, 6, 1, 2, 2, 2, 2
        data = encoder.paint(dots)
        np.testing.assert_array_equal(self.decoded(data)[0], dots)
        self.assertFalse(any(data[14+i*170+140+j] for i in range(184) for j in range(3)))

    def test_screen_keeps_flat_colours_and_every_thin_line(self):
        page = Image.new('RGB', (512, 238), (238, 238, 238))
        page.paste('white', (60, 20, 450, 200))
        inks = {'#000000': 0, '#ff0000': 2, '#0000ff': 6, '#00ff00': 5, '#ffff00': 7}
        for i, color in enumerate(inks):
            page.paste(color, (100 + 57*i, 30, 101 + 57*i, 190))    # one pixel wide
        page.paste('#000000', (60, 20, 450, 21))                    # between two backgrounds
        page.paste('#808080', (470, 40, 500, 60))
        fields = self.decoded(encoder.screen(page))
        np.testing.assert_array_equal(fields[0], fields[1])         # no flicker
        dots = fields[0]
        self.assertEqual(set(dots.ravel()), {0, 1, 2, 5, 6, 7, 12})
        for i, ink in enumerate(inks.values()):
            column = (100 + 57*i) * 280 // 512
            self.assertTrue((dots[30:140, column-1:column+2] == ink).any(axis=1).all(), ink)
        self.assertTrue((dots[13:19, 40:240] == 0).any(axis=0).all())

    def test_koala_only_and_no_graphics(self):
        self.photo('album.jpg')
        c = Session(b'\rMVQ', muc=False)
        with patch.object(encoder, '_muc', side_effect=AssertionError):
            gallery.plugFunction(c)
        self.assertEqual(len(c.binary), 1)
        p = c.binary[0]
        self.assertEqual(p[:6], bytes.fromhex('ff 81 10 82 40 1f'))
        self.assertEqual(p[8006:8011], bytes.fromhex('81 00 82 e8 03'))
        self.assertEqual(p[9011:9016], bytes.fromhex('81 20 82 e8 03'))
        self.assertLessEqual(max(p[9016:10016]), 15)
        self.assertEqual(p[10016:], bytes.fromhex('92 00 00 00 fe'))
        c = Session(b'1Q', muc=False, koa=False)
        gallery.plugFunction(c)
        self.assertFalse(c.binary)

    def test_invalidation_and_parallel_requests(self):
        path = self.photo('test.png')
        with ThreadPoolExecutor(4) as pool:
            frames = list(pool.map(lambda i: gallery.packet(1, True, i), range(4)))
        self.assertEqual(gallery._converted.cache_info().misses, 1)
        self.assertEqual(len({f[6:] for f in frames}), 1)
        Image.new('RGB', (4, 4), 'black').save(path)
        self.assertNotEqual(frames[0], gallery.packet(1, True))
        self.assertEqual(gallery._converted.cache_info().misses, 2)

    def test_discovery_precedence_and_page_keys(self):
        for name in ('10.jpg', '2.png', '2.jpg', 'tree.jpeg', 'a.PNG', '5.jpg', '.hidden.png'):
            self.photo(name)
        (self.path/'z.koa').write_bytes(b'\x00\x60' + bytes(10001))
        (self.path/'z.muc').write_bytes(bytes(gallery.SIZE))
        (self.path/'2.muc').write_bytes(bytes(gallery.SIZE))
        (self.path/'2.koa').write_bytes(b'\x00\x60' + bytes(10001))
        names = gallery.gallery()
        self.assertEqual([x.title for x in names], ['2', '5', '10', 'a', 'tree', 'z'])
        self.assertEqual(names[0].photo.name, '2.png')
        self.assertNotEqual(gallery.packet(1, True)[6:-1], bytes(gallery.SIZE))
        self.assertNotEqual(gallery.packet(1, False), gallery.packet(6, False))
        c = Session(b'\x112+Q')
        gallery.plugFunction(c)
        self.assertEqual(c.binary, [gallery.packet(6, True), gallery.packet(1, True)])

    def test_bad_image_does_not_close_the_gallery(self):
        (self.path/'1.jpg').write_bytes(b'not an image')
        self.photo('2.png')
        with self.assertLogs(gallery.LOG, 'WARNING'):
            c = Session(b'1 Q')
            gallery.plugFunction(c)
        self.assertEqual(c.binary, [gallery.packet(2, True)])
        self.assertTrue(any('File error' in t for t in c.output))
        with patch.object(encoder, 'MAX_PIXELS', 1):
            with self.assertRaises(ValueError):
                gallery.packet(2, False)
        with patch.object(encoder, 'MAX_BYTES', 1):
            with self.assertRaises(ValueError):
                gallery.packet(2, False)

    def test_exif_and_padding(self):
        p = self.path/'rotated.jpg'
        source = Image.new('RGB', (180, 90), 'white')
        exif = source.getexif()
        exif[274] = 6
        source.save(p, exif=exif.tobytes())
        frame = encoder._source(p, (280, 184))
        self.assertEqual(frame.getpixel((140, 0)), (255, 255, 255))
        self.assertEqual(frame.getpixel((60, 92)), (0, 0, 0))


if __name__ == '__main__':
    unittest.main()
