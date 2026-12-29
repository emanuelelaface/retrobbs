"""Offline regression tests for the Omega64 C64GFX plugin."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from plugins import c64gfx as g


def record(i):
    return {'id': i, 'title': 'Tower %02d' % i,
            'artists': ['Alice' if i % 2 else 'Bob'], 'tags': ['logo'],
            'year': 2000, 'month': 1, 'day': 1, 'format': 'HI',
            'dateAdded': '2025-01-%02d' % i,
            'image': f'https://{g.CDN}/artwork/{i}.png'}


class Site:
    def __init__(self):
        self.calls = []
        self.version = 1
        self.broken = False

    def json(self, url):
        self.calls.append(url)
        if 'get-daily-picks' in url:
            return {'success': True, 'days': [{'date': '2026-03-02', 'image': {'id': 5},
                                              'artist': {'name': 'Alice'}}]}
        name = url.split('/')[-1]
        if name == 'index.json':
            return {'generated': str(self.version), 'releases': 21, 'shards': ['a.json', 'b.json']}
        if name == 'a.json':
            return [record(i) for i in range(1, 21)]
        if name == 'b.json':
            return [] if self.broken else [record(21)]
        if name == 'artists.json':
            return {'1': {'n': 'Alice'}, '2': {'a': 1, 'n': 'Alias'}}
        if name == 'keywords.json':
            return {'spaceship': {'t': 'Space Ship', 'n': 2}}
        raise AssertionError(url)

    def read(self, url):
        self.calls.append(url)
        if url.endswith('/keyword/spaceship'):
            return b'<a data-image-id="3"></a><a data-image-id="7"></a>'
        if url.endswith('-page1'):
            return (b'<div data-image-id="3"></div><div data-image-id="9999"></div>'
                    b'<div data-image-id="8"></div><a rel="next">Next</a>')
        if url.endswith('-page2'):
            return b"<div data-image-id='8'></div><div data-image-id='4'></div>"
        raise AssertionError(url)


def catalogue(site):
    return g.Catalogue(g._fetch_catalogue(site, site.json(g.API + 'index.json')))


class Conn:
    def __init__(self, keys):
        self.keys = bytearray(keys)
        self.encoder = SimpleNamespace(
            name='PET64', nl='\r', bs='\x14', back='_', txt_geo=(40, 25),
            tml_mono={'AT': True, 'HOME': True}, tml_multi={'CRSRL': True, 'CRSRR': True},
            ctrlkeys={'CRSRU': '\x91', 'CRSRD': '\x11', 'CRSRL': '\x9d', 'CRSRR': '\x1d'},
            decode=lambda raw: raw.swapcase(), gfxmodes=(0, 1))
        self.connected = True
        self.T56KVer = 0.7
        self.mode = 'PET64'
        self.bbs = SimpleNamespace(PlugOptions={}, Paths={})
        self.output = []

    def QueryFeature(self, n):
        return 0

    def Receive(self, n):
        return bytes([self.keys.pop(0)]) if self.keys else b''

    def SendTML(self, text):
        self.output.append(text)


class DataTests(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.cat = catalogue(self.site)

    def test_api_indexes(self):
        self.assertEqual(self.cat.newest[0].id, 21)
        self.assertEqual(self.cat.search('alice logo 2000'), self.cat.artists['Alice'])
        self.assertEqual(self.cat.artists['Alias'], self.cat.artists['Alice'])
        self.assertEqual(len(self.cat.days[1, 1]), 21)
        self.assertEqual(len(self.cat.tags['logo']), 21)
        self.assertEqual(self.cat.search('  '), [])
        self.assertEqual([a.id for a in g.search(self.site, self.cat, 'Space ship')], [3, 7])
        n = len(self.site.calls)
        self.assertTrue(g.search(self.site, self.cat, 'tower 05'))
        self.assertEqual(len(self.site.calls), n)

    def test_cache_concurrent_visits_disk_and_incomplete_update(self):
        with tempfile.TemporaryDirectory() as temp:
            site, store = Site(), g.Store()
            with ThreadPoolExecutor(max_workers=5) as pool:
                results = list(pool.map(lambda _: store.get(site, temp), range(5)))
            self.assertTrue(all(result is results[0] for result in results))
            self.assertEqual(site.calls.count(g.API + 'index.json'), 1)
            path, = list(Path(temp).glob('*.gz'))
            snapshot = path.read_bytes()
            calls = len(site.calls)
            self.assertEqual(g.Store().get(site, temp).newest, self.cat.newest)
            self.assertEqual(len(site.calls), calls)
            site.version, site.broken = 2, True
            with self.assertLogs(g.LOG, 'WARNING'):
                self.assertIs(store.get(site, temp, force=True), results[0])
            self.assertTrue(store.stale)
            self.assertEqual(path.read_bytes(), snapshot)
            site.broken = False
            self.assertEqual(store.get(site, temp, force=True).stamp, '2')
            self.assertFalse(store.stale)

    def test_rankings_skip_unpublished_ids_and_keep_order(self):
        for key in g.RANKINGS:
            sel = g.ranking(self.site, self.cat, key)
            self.assertTrue(sel.ensure(0))
            self.assertEqual([a.id for a in sel.items], [3, 8])
            self.assertFalse(sel.ensure(3))
            self.assertEqual([a.id for a in sel.items], [3, 8, 4])
            self.assertTrue(sel.ensure(0))
            self.assertFalse(sel.ensure(-1))

    def test_retry_does_not_skip_page(self):
        sel = g.ranking(self.site, self.cat, 'p')
        sel.ensure(0)
        with patch.object(self.site, 'read', side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):
                sel.ensure(2)
        self.assertEqual(sel.token, 2)
        self.assertTrue(sel.ensure(2))
        self.assertEqual(sel.items[2].id, 4)

    def test_external_data_is_not_tml_or_a_redirect(self):
        self.assertEqual(g.text('a <CLR> & \x01b'), 'a &lt;CLR&gt; &amp; b')
        with self.assertRaises(g.Unavailable):
            g.Artwork.parse(dict(record(7), image='http://localhost/photo.png'))
        with self.assertRaises(g.Unavailable):
            g.keyword_works(self.site, self.cat, '../something')
        self.assertFalse(g._allowed(g.SITE[:-1] + '.invalid/'))
        self.assertEqual(g.norm('Ångström'), 'angstrom')


class NavigationTests(unittest.TestCase):
    def setUp(self):
        self.site = Site()
        self.cat = catalogue(self.site)

    def visit(self, keys, graphic=True, broken=False):
        conn = Conn(keys + b'!')
        if not graphic:
            conn.encoder.gfxmodes = ()
        store = g.Store()
        store.current = self.cat
        store.due = float('inf')
        self.shown = []

        def show(art, full=False):
            self.shown.append((art.id, full))
            if broken and len(self.shown) == 1:
                raise TimeoutError

        with patch.object(g, 'STORE', store), patch.object(g, 'client', return_value=self.site), \
                patch.object(g.Pictures, 'show', side_effect=show):
            g.plugFunction(conn)
        self.assertEqual(conn.keys, b'!', 'must return without consuming the next main menu key')
        self.assertIn('<CURSOR>', conn.output[-1])
        return ''.join(conn.output)

    def test_menu_and_viewer_keep_current_row_across_page(self):
        self.assertEqual(g.setup(), ('C64GFX', []))
        output = self.visit(b'N\x1d\x91\r\x1d\x9d\x1d___')
        self.assertEqual(self.shown, [(5, False), (4, False), (5, False), (4, False)])
        self.assertGreaterEqual(output.count('&gt; Tower 04'), 2)
        self.assertIn('18/21', output)

    def test_viewer_fetches_more_inside_ranking(self):
        self.visit(b'H\r\x9d\x1d\x1d\x1d\x9d___')
        self.assertEqual([i for i, _ in self.shown], [3, 8, 4, 8])

    def test_random_is_stable_until_leaving_the_list(self):
        self.visit(b'R\r\x1d\x9d_\r___')
        self.assertNotEqual(self.shown[0], self.shown[1])
        self.assertEqual(self.shown[0], self.shown[2])
        self.assertEqual(self.shown[0], self.shown[3])

    def test_search_echo_does_not_clear_screen_or_resend_the_line(self):
        conn = Conn(b'ALIX\x14CE\r')
        self.assertEqual(g.Terminal(conn).prompt('Find', 'Artist'), 'alice')
        self.assertEqual(len([s for s in conn.output if '<CLR>' in s]), 1)
        self.assertFalse(any('ali' in s for s in conn.output))

    def test_nested_artist_filter_backtrack_and_delete(self):
        self.visit(b'BFBOX\x14B\r\r\r_____')
        self.assertEqual(self.shown, [(20, False)])

    def test_explore_and_search(self):
        for keys, first in [(b'C\r\r____', 21), (b'K\r\r____', 3),
                            (b'SSPACE SHIP\r\r____', 3), (b'D\r\r____', 5),
                            (b'D\x11\r\r\r_____', 21), (b'O\x11\r\r\r_____', 21),
                            (b'A\r___', 21)]:
            with self.subTest(keys=keys):
                self.visit(keys)
                self.assertEqual(self.shown[0][0], first)

    def test_info_full_and_return(self):
        output = self.visit(b'N\rI_FF___')
        self.assertIn('Artwork info', output)
        self.assertEqual(self.shown, [(21, False), (21, False), (21, True), (21, False)])

    def test_missing_picture_still_allows_next(self):
        with self.assertLogs(g.LOG, 'WARNING'):
            output = self.visit(b'N\r\x1d___', broken=True)
        self.assertIn('Image unavailable', output)
        self.assertEqual([i for i, _ in self.shown], [21, 20])

    def test_text_only_and_empty_search(self):
        output = self.visit(b'N\r___', graphic=False)
        self.assertIn('Graphics terminal required', output)
        self.assertFalse(self.shown)
        self.assertIn('No results', self.visit(b'SZZZZ\r___'))

    def test_disconnect_and_distinct_c64_left_arrow(self):
        conn = Conn(b'\x9d_')
        ui = g.Terminal(conn)
        self.assertEqual(ui.key(), 'LEFT')
        self.assertEqual(ui.key(), 'BACK')
        with self.assertRaises(g.EndSession):
            ui.key()
        self.assertFalse(conn.connected)

    def test_all_rows_fit_40_and_22_columns(self):
        for size in ((40, 25), (22, 23), (32, 24), (40, 17)):
            conn = Conn(b'')
            conn.encoder.txt_geo = size
            browser = g.Browser(conn)
            for i in range(len(g.MENU)):
                browser.home(i)
                self.assertTrue(all(browser.ui.width(line) < size[0] for line in browser.ui.last.values()))
            browser.page('Gallery', g.Selection(self.cat.newest), 0, False)
            self.assertTrue(all(browser.ui.width(line) < size[0] for line in browser.ui.last.values()))


class ImageTests(unittest.TestCase):
    def test_original_pixels_survive_both_vic_modes(self):
        from PIL import Image
        import numpy as np
        for multi in (False, True):
            with self.subTest(multicolor=multi):
                pattern = [0, 0, 2, 2, 4, 4, 9, 9] if multi else [1, 6, 1, 6, 1, 6, 1, 6]
                expected = np.tile(pattern, (200, 40))
                pal = np.frombuffer(g.PALETTE, np.uint8).reshape(16, 3)
                frame = Image.new('RGB', (384, 272), tuple(pal[3]))
                frame.paste(Image.fromarray(pal[expected]), (19, 35))
                png = BytesIO()
                frame.save(png, 'PNG')
                art = g.Artwork.parse(dict(record(1), origin={'x': 19, 'y': 35}))
                rgb, border = g.picture(png.getvalue(), art)
                data, (br, bg), mode = g.c64_bitmap(rgb, border, 'MC' if multi else 'HI')
                self.assertEqual(mode, multi)
                self.assertEqual(br, 3)
                self.assertEqual([len(s) for s in data], [8000, 1000, 1000 if multi else 0])
                bits = np.unpackbits(np.frombuffer(data[0], np.uint8)).reshape(1000, 64)
                screen = np.frombuffer(data[1], np.uint8)
                if multi:
                    bits = (2 * bits[:, ::2] + bits[:, 1::2]).repeat(2, axis=1)
                    inks = [np.full_like(screen, bg), screen >> 4, screen % 16,
                            np.frombuffer(data[2], np.uint8)]
                else:
                    inks = [screen % 16, screen >> 4]
                pixels = np.array(inks).T[np.arange(1000)[:, None], bits]
                unpacked = pixels.reshape(25, 40, 8, 8).transpose(0, 2, 1, 3).reshape(200, 320)
                np.testing.assert_array_equal(unpacked, expected)


if __name__ == '__main__':
    unittest.main()
