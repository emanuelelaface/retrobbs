"""Offline tests of the lists in Music, Radio, Podcast and HVSC Search."""
from html import unescape
from io import BytesIO
import re
import socket
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from plugins import music   # The first one, circular imports in common
from plugins import hvsc, podcast
with patch('pyradios.RadioBrowser'):    # Looks for a server when it's created
    from plugins import radio
from common import extensions
from plugins._listview import ListView

KEYS = {'UP': b'\x91', 'DOWN': b'\x11', 'LEFT': b'\x9d', 'RIGHT': b'\x1d', 'ENTER': b'\r', 'BACK': b'_', 'DEL': b'\x14'}


class Conn:
    """A PET64 connection. Types [terms] at the prompts and [keys] on the lists, then hangs up.
    A number among the keys is a pause in seconds
    """
    def __init__(self, keys=(), terms=()):
        self.keys, self.terms = list(keys), list(terms)
        self.encoder = SimpleNamespace(
            nl='\r', bs='\x14', back='_', ellipsis='...', txt_geo=(40, 25), colors={'BLACK': 0},
            tml_mono=dict.fromkeys(('HOME', 'GREY1', 'WHITE'), True), tml_multi={'HLINE': True},
            ctrlkeys={'CRSRU': '\x91', 'CRSRD': '\x11', 'CRSRL': '\x9d', 'CRSRR': '\x1d'},
            decode=lambda raw: raw)
        self.mode, self.T56KVer, self.connected, self.outbytes = 'PET64', 0.8, True, 0
        self.output, self.clock = [], 0
        self.socket, self.terminal = socket.socketpair()

    def close(self):
        self.socket.close()
        self.terminal.close()

    def QueryFeature(self, command):
        return 0

    def Receive(self, count):
        while self.keys and not isinstance(self.keys[0], str):
            self.clock += self.keys.pop(0)
        key = self.keys.pop(0) if self.keys else None
        return KEYS.get(key) or key.encode() if key else b''

    def ReceiveStr(self, *args):
        if not self.terms:
            self.connected = False
            return ''
        return self.terms.pop(0)

    def ReceiveKey(self, keys):
        return self.encoder.back

    def SendTML(self, tml):
        self.output.append(tml)
        self.outbytes += len(tml)

    Sendall = SendTML


def screen(ui):
    """The text on every row"""
    return {y: unescape(re.sub('<[^>]*>', '', row)).rstrip() for y, row in ui.last.items()}


def run_plugin(test, plugin, keys, terms=('monty', '_')):
    """Returns everything that was sent, and the rows on the screen at every key"""
    conn, screens, key = Conn(keys, terms), [], ListView.key
    test.addCleanup(conn.close)

    def snapshot(ui):
        screens.append(screen(ui))
        return key(ui)
    with patch.object(ListView, 'key', snapshot), patch('plugins._listview.HELD', 0):
        plugin.plugFunction(conn)
    test.assertEqual((conn.keys, conn.terms, conn.connected), ([], [], True))
    return ''.join(conn.output), screens


class ListTests(unittest.TestCase):
    def setUp(self):
        held = patch('plugins._listview.HELD', 0)
        held.start()
        self.addCleanup(held.stop)

    def browse(self, *keys, count=40, pos=0, **options):
        self.conn = Conn(keys)
        self.addCleanup(self.conn.close)
        self.ui = ListView(self.conn, 'Title', **options)
        return self.again(count, pos)

    def again(self, count=40, pos=0):
        return self.ui.browse('Results:', range(count), lambda i: f'Item {i}'.ljust(self.ui.columns), pos, ['Play'])

    def test_pages_follow_the_cursor(self):
        # 17 rows per page
        for keys, pos in ((['UP'], 0), (['DOWN'], 1), (['DOWN']*17, 17), (['DOWN']*17 + ['UP'], 16), (['RIGHT'], 17),
                          (['DOWN', 'RIGHT', 'RIGHT'], 35), (['RIGHT']*3, 39), (['DOWN']*50, 39),
                          (['RIGHT', 'RIGHT', 'LEFT'], 17), (['DOWN']*3 + ['LEFT'], 0), (['j', 'j', 'k', '+'], 18), (['+', '-'], 0)):
            self.assertEqual(self.browse(*keys, 'ENTER'), ('ENTER', pos), keys)
            rows, first = screen(self.ui), pos//17*17
            self.assertEqual(rows[3].split(), ['Results:', f'{pos+1}/40'])
            self.assertEqual([rows.get(y) for y in range(5, 22)],
                             [('> ' if i == pos else '  ') + f'Item {i}' if i < 40 else None for i in range(first, first+17)])
            self.assertIn('<RVSON>', self.ui.last[5 + pos - first])
        self.assertEqual({y: row for y, row in rows.items() if y > 21}, {23: 'Play', 24: 'Back  Up/Dn move  L/R page'})

    def test_other_keys_end_the_selection(self):
        for key, name in ((' ', ' '), ('P', 'p'), ('BACK', 'BACK'), ('DEL', 'BACK'), ('x', 'x')):
            self.assertEqual(self.browse('DOWN', key), (name, 1))

    def test_only_the_changes_are_sent(self):
        def sent(*keys, pos=1):
            start = len(self.conn.output)
            self.conn.keys += [*keys, ' ']
            self.again(pos=pos)
            return ''.join(self.conn.output[start:])
        self.browse(' ')
        page, move = ''.join(self.conn.output), sent('DOWN', pos=0)
        self.assertEqual((page.count('<CLR>'), page.count('<AT ')), (1, 22))
        self.assertEqual((move.count('<CLR>'), move.count('<AT ')), (0, 3))     # Position, old and new row
        self.assertNotIn('<AT ', sent())
        self.ui.message('Wait')
        self.assertEqual(re.findall('<AT [^>]*>[^<]*', sent()), ['<AT x=0 y=22>    '])
        self.conn.SendTML('Something else')
        self.assertIn('<CLR>', sent())

    def test_below_a_picture(self):
        self.assertEqual(self.browse(*['DOWN']*7, 'ENTER', split=12), ('ENTER', 7))
        rows = screen(self.ui)
        self.assertEqual((rows[1].split(), rows[3], max(rows)), (['Results:', '8/40'], '> Item 7', 12))
        sent = ''.join(self.conn.output)
        for tag in ('<AT ', '<SPLIT', '<WINDOW', '<TEXT'):
            self.assertNotIn(tag, sent)
        self.assertEqual(sent.count('<CLR>'), 1)

    def test_hang_up_and_keys_typed_before(self):
        self.assertEqual(self.browse('DOWN'), ('BACK', 1))
        self.assertFalse(self.conn.connected)
        self.browse('DOWN', ' ', 'ENTER')
        self.conn.terminal.sendall(b'\r\r')
        self.conn.SendTML('A track was played')
        self.again()
        with self.assertRaises(BlockingIOError):
            self.conn.socket.recv(1, socket.MSG_DONTWAIT)

    def test_space_that_stopped_the_audio(self):
        self.browse('ENTER')
        with patch('plugins._listview.HELD', .5), patch('plugins._listview.time.monotonic', lambda: self.conn.clock):
            for keys, result in (([.1, ' ', .3, ' ', .1, ' ', .1, ' ', 'DOWN', 'ENTER'], ('ENTER', 1)),
                                 ([.1, ' ', .3, ' ', .6, ' '], (' ', 0)), (['DOWN', .6, ' '], (' ', 1))):
                self.conn.SendTML('A track was played')
                self.conn.keys = keys
                self.assertEqual((self.again(), self.conn.keys), (result, []))

    def test_arrows_of_every_terminal(self):
        for name, encoder in extensions.RegisterEncoders().items():
            conn = Conn()
            conn.encoder, conn.mode = encoder, name
            ui = ListView(conn)
            conn.close()
            arrows = {key: name for name, key in ui.keys.items()}
            self.assertEqual({'UP', 'DOWN', 'LEFT', 'RIGHT', 'ENTER', 'BACK'} - set(arrows), set(), name)
            if name in ('ASCII', 'VT52'):
                self.assertEqual((arrows['LEFT'], ui.moves[:3]), ({'ASCII': '\x1b[D', 'VT52': '\x1bD'}[name], 'K/J'))
            else:
                self.assertEqual((arrows['LEFT'], ui.moves[:5]), (encoder.ctrlkeys['CRSRL'], 'Up/Dn'))


class PluginTests(unittest.TestCase):
    def test_radio(self):
        found = [{'name': f'Radio {i} & <CLR>', 'countrycode': 'SE', 'url': f'http://radio/{i}', 'favicon': 'icon'*(i % 2)}
                 for i in range(20)]
        with patch.object(radio, 'searchRadio', return_value=found) as search, \
                patch.object(radio.webaudio, 'plugFunction', side_effect=[None, None, False]) as play:
            sent, screens = run_plugin(self, radio, ['DOWN', 'ENTER', 'RIGHT', 'ENTER', 'UP', 'ENTER', 'x', 'BACK'])
        search.assert_called_once_with('monty')
        self.assertEqual([call.args[1:] for call in play.call_args_list],
                         [('http://radio/1', 'icon', ''), ('http://radio/18', None, ''), ('http://radio/17', 'icon', '')])
        self.assertEqual(sent.count('Station not available'), 1)
        self.assertEqual(screens[0][5], '> Radio 0 & <CLR>'.ljust(37) + 'SE')
        self.assertNotIn('Next', sent + ''.join(row for rows in screens for row in rows.values()))

    def podcast(self, artwork, keys):
        found = {'resultCount': 2, 'results': [{'collectionName': 'News & more', 'artworkUrl100': 'http://image'}]*2}
        episodes = [{'title': 'No audio'}, {'title': 'One', 'links': [{'type': 'audio/mpeg', 'href': 'http://one'}, {}]}]
        with patch.object(podcast, 'searchPodcast', return_value=found), \
                patch.object(podcast, 'getEpisodes', side_effect=[False, [], episodes]), \
                patch.object(podcast.requests, 'get', return_value=SimpleNamespace(content=artwork)), \
                patch.object(podcast.FT, 'SendBitmap', lambda conn, *args, **options: conn.SendTML('PICTURE ') or '\x00'), \
                patch('common.omega_sid.offer', lambda conn, url: conn.SendTML(f'AUDIO {url} ') or True):
            return run_plugin(self, podcast, ['ENTER', 'ENTER', 'DOWN', 'ENTER', 'ENTER', *keys, 'BACK', 'BACK'])

    def test_podcast(self):
        artwork = BytesIO()
        Image.new('RGB', (9, 9)).save(artwork, 'PNG')
        sent, screens = self.podcast(artwork.getvalue(), ['DOWN', 'ENTER'])
        for text in ('Service unavailable', 'No episodes', 'Invalid Stream'):
            self.assertEqual(sent.count(text), 1, text)
        self.assertEqual((screens[4][1].split(), screens[4][3]), (['News', '&', 'more', '1/2'], '> No audio'))
        self.assertEqual((screens[-1][3].split(), screens[-1][6]), (['Results:', '2/2'], '> News & more'))
        # The audio turns the picture off, it's sent again below a clean screen
        steps = re.findall('PICTURE|AUDIO http://one|<SPLIT (?:row=12|bg)|<CLR>', sent[sent.index('PICTURE'):])
        self.assertEqual(steps, ['PICTURE', '<SPLIT row=12', '<CLR>', 'AUDIO http://one', '<SPLIT bg', '<CLR>',
                                 'PICTURE', '<SPLIT row=12', '<CLR>', '<SPLIT bg', '<CLR>', '<CLR>', '<CLR>'])

    def test_podcast_without_artwork(self):
        sent, screens = self.podcast(b'Not found', ['DOWN', 'ENTER'])
        self.assertNotIn('PICTURE', sent)
        self.assertIn('AUDIO http://one', sent)
        self.assertEqual((screens[4][0], screens[4][5]), ('Search internet podcasts', '> No audio'))

    def test_hvsc_unknown_author(self):
        tune = (b'PSID' + struct.pack('>7HL', 2, 124, 4096, 4096, 4102, 1, 1, 0) +
                b''.join(text.ljust(32, b'\0') for text in (b'Ghostbusters B', b'<?>', b'1984 <?>')) + bytes(6))
        with patch.object(hvsc, 'searchHVSC', return_value=[{'title': 'Ghostbusters B', 'year': '1984', 'url': ''}]), \
                patch.object(hvsc.requests, 'get', return_value=SimpleNamespace(ok=True, content=tune)), \
                patch.object(hvsc.AA.S, 'RenderDialog'):
            sent, screens = run_plugin(self, hvsc, ['ENTER', 'BACK'])
        self.assertIn(' Artist: &lt;?&gt;<BR>', sent)
        self.assertIn(' Copyright: 1984 &lt;?&gt;<BR>', sent)

    def test_hvsc(self):
        found = [{'title': f'Tune {i}', 'year': '1985', 'url': f'http://sid/{i}'} for i in range(3)]
        offline, tunes = hvsc.requests.ConnectionError(), []

        def play(conn, name, *args):
            with open(name, 'rb') as tune:
                tunes.append(tune.read())
        with patch.object(hvsc, 'searchHVSC', side_effect=[False, found]), patch.object(hvsc.AA, 'CHIPStream', play), \
                patch.object(hvsc.requests, 'get', side_effect=[SimpleNamespace(ok=True, content=b'PSID'), SimpleNamespace(ok=False),
                                                                offline]) as get:
            sent, screens = run_plugin(self, hvsc, ['DOWN', 'ENTER', 'DOWN', 'ENTER', 'ENTER', 'BACK'], ('monty', 'monty', '_'))
        self.assertEqual([call.args[0] for call in get.call_args_list], ['http://sid/1', 'http://sid/2', 'http://sid/2'])
        self.assertEqual(tunes, [b'PSID'])
        self.assertEqual((sent.count('Service unavailable'), sent.count('Tune not available')), (1, 2))
        self.assertEqual(screens[0][5], '> Tune 0'.ljust(35) + '1985')
        with patch.object(hvsc.requests, 'get', side_effect=offline):
            self.assertIs(hvsc.searchHVSC('monty'), False)


if __name__ == '__main__':
    unittest.main()
