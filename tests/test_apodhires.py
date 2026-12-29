"""Offline checks for the NASA APOD gallery. No network and no live BBS needed."""
import configparser
from io import BytesIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
import requests

from plugins import apodhires as apod
from test_muc_photos import Session

DAM = 'https://assets.science.nasa.gov/content/dam/science/cds/apod/apod/2026/december/'
RESIZER = DAM.replace('/content/dam/', '/dynamicimage/assets/')
SIZED = '?w=1024&h=1024&fit=clip'


def day(n, **fields):
    return {'date': f'2026-12-{n:02d}', 'title': f'Day {n}', 'media_type': 'image',
            'hdurl': f'{DAM}{n}.jpg', 'credit': '<a href="x">Someone</a>', **fields}


def image(kind='JPEG', color='red'):
    out = BytesIO()
    Image.new('RGB', (64, 48), color).save(out, kind)
    return out.getvalue()


class Reply:
    def __init__(self, url, data):
        self.url, self.data = url, data

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def raise_for_status(self):
        if self.data is None:
            raise requests.HTTPError('404 Client Error')

    def iter_content(self, size):
        yield from (self.data[i:i+size] for i in range(0, len(self.data), size))


class ApodTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.temp = Path(folder.name)
        self.rows = [day(n) for n in range(29, 19, -1)]
        self.files, self.asked = {}, []
        self.offline = False
        for target, value in ((apod.requests, {'get': self.get}), (apod, {'FEED': apod.Feed()})):
            mock = patch.multiple(target, **value)
            mock.start()
            self.addCleanup(mock.stop)

    def get(self, url, **options):
        self.asked.append(url)
        self.assertIn('timeout', options)
        if self.offline:
            raise requests.ConnectionError('offline')
        if url.startswith(apod.API):
            return Reply(url, json.dumps(self.rows).encode())
        return Reply(url, self.files.get(url, image()))

    def visit(self, keys, **terminal):
        c = Session(keys, **terminal)
        c.bbs = SimpleNamespace(Paths={'temp': str(self.temp)})
        apod.plugFunction(c)
        return c

    def test_menu_entry(self):
        self.assertEqual(apod.setup(), ('APODHIRES', []))
        cfg = configparser.ConfigParser()
        cfg.read(Path(__file__).resolve().parents[1] / 'omega.ini')
        menu = cfg['MAINMENUSECTION1']
        keys = {menu[f'entry{n}key']: menu[f'entry{n}func'] for n in range(1, menu.getint('entries')+1)}
        self.assertEqual(len(keys), menu.getint('entries'))
        self.assertEqual(keys['n'], 'APODHIRES')

    def test_days_and_texts(self):
        parse = apod.Entry.parse
        entry = parse(day(12, title='Phaethon&#8217;s <i>Brood</i>', media_type='video', credit=(
            '<b>Image Credit &amp; Copyright: </b><a href="x">\u0141ukasz W\u00f3jcik</a> ( <a href="x">PTMA</a>),<br>'
            '<a href="x">NASA</a>/<a href="x">CXC</a>')))
        self.assertEqual(entry[:4], ('2026-12-12', "Phaethon's Brood", 'Lukasz Wojcik (PTMA), NASA/CXC', True))
        self.assertEqual(entry.sources, (RESIZER + '12.jpg' + SIZED, DAM + '12.jpg'))
        # The same upload keeps its local file, whichever address NASA lists.
        self.assertEqual(parse(day(12, hdurl=RESIZER + '12.jpg?w=0&h=0&fit=clip')).filename, entry.filename)
        self.assertNotEqual(parse(day(12, hdurl=DAM + 'new.jpg')).filename, entry.filename)
        for url in ('', None, 'https://example.com/a.jpg', 'http://assets.science.nasa.gov/a.jpg',
                    'https://example.com/.nasa.gov/a.jpg', RESIZER + 'news-thumbnail.png?w=594&h=516'):
            self.assertIsNone(parse(day(12, hdurl=url)), url)

    def test_keys_cache_and_text_screen(self):
        c = self.visit(b'\rVM  -Q')
        # Same transfers as the local gallery: MUC, other view, Koala, then three pictures.
        self.assertEqual([f[1] for f in c.binary], [0x93, 0x93, 0x81, 0x81, 0x81, 0x81])
        self.assertEqual([f[3] for f in c.binary[:2]], [0, 1])
        self.assertEqual(c.binary[3], c.binary[5])
        self.assertEqual(self.asked[1:], [f'{RESIZER}{n}.jpg{SIZED}' for n in (29, 28, 27)])
        self.assertIn('Receiving picture', ''.join(c.output))
        self.assertIn('<TEXT', c.output[-1])
        self.visit(b'\r2Q')
        self.assertEqual(len(self.asked), 4)  # shared list and pictures
        self.assertEqual(len(list((self.temp / 'apod').iterdir())), 3)

    def test_pages(self):
        c = self.visit(b'\x11\x114\r2Q')  # third page: two days, so 4 does nothing
        self.assertEqual(self.asked[1:], [f'{RESIZER}{n}.jpg{SIZED}' for n in (21, 20)])
        self.assertIn('Picture 9/10', ''.join(c.output))

    def test_original_replaces_a_bad_copy(self):
        for bad in (None, b'<html>Sorry</html>', image()[:-200]):
            with self.subTest(bad=bad):
                self.files[RESIZER + '29.jpg' + SIZED] = bad
                self.assertEqual(len(self.visit(b'\rQ').binary), 1)
                self.assertEqual(self.asked[-1], DAM + '29.jpg')
                next((self.temp / 'apod').iterdir()).unlink()

    def test_missing_picture_can_be_skipped(self):
        self.files.update({RESIZER + '29.jpg' + SIZED: None, DAM + '29.jpg': None})
        with self.assertLogs(apod.LOG, 'WARNING') as log:
            c = self.visit(b'\r Q')
        self.assertIn('404', log.output[0])
        self.assertIn('Not available', ''.join(c.output))
        self.assertEqual(len(c.binary), 1)

    def test_other_formats(self):
        self.files[RESIZER + '29.jpg' + SIZED] = image('GIF')
        self.assertEqual(len(self.visit(b'\rQ').binary), 1)

    def test_nasa_unreachable(self):
        self.offline = True
        with self.assertLogs(apod.LOG, 'WARNING'):
            c = self.visit(b'\r')
        self.assertIn('NASA is not answering', ''.join(c.output))
        self.assertFalse(c.binary)
        self.offline = False
        self.visit(b'\rQ')
        # An expired list stays on offer, with the pictures already seen.
        self.offline, apod.FEED.due = True, 0
        with self.assertLogs(apod.LOG, 'WARNING'):
            self.assertEqual(len(self.visit(b'\rQ').binary), 1)

    def test_old_pictures_are_removed(self):
        folder = self.temp / 'apod'
        folder.mkdir()
        for name in ('2026-12-19-0.img', '2026-12-20-0.img'):
            (folder / name).touch()
        self.visit(b'Q')
        self.assertEqual([p.name for p in folder.iterdir()], ['2026-12-20-0.img'])

    def test_simpler_terminals(self):
        c = self.visit(b'\rVMQ', muc=False)
        self.assertEqual([f[1] for f in c.binary], [0x81])
        self.asked.clear()
        self.assertFalse(self.visit(b'\r', muc=False, koa=False).binary)
        self.assertFalse(self.asked)


if __name__ == '__main__':
    unittest.main()
