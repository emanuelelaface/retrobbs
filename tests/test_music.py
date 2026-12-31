"""Offline Music Search tests. The replies are synthetic, in YouTube Music's format."""
import configparser
from pathlib import Path
import socket
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from plugins import music
from test_listview import run_plugin

try:
    from ytmusicapi import YTMusic
except ImportError:
    YTMusic = None


def item(video, title, artist, duration, available=True):
    def run(text, browse=None):
        return {'text': text} | ({'navigationEndpoint': {'browseEndpoint': {'browseId': browse}}} if browse else {})

    def column(*runs):
        return {'musicResponsiveListItemFlexColumnRenderer': {'text': {'runs': list(runs)}}}
    row = {
        'flexColumns': [column(run(title)), column(run(artist, 'UC1'), run(' • '), run('Album', 'MPREb1'),
                                                   run(' • '), run(duration))],
        'overlay': {'musicItemThumbnailOverlayRenderer': {'content': {'musicPlayButtonRenderer': {
            'playNavigationEndpoint': {'watchEndpoint': {'videoId': video}}}}}},
        'thumbnail': {'musicThumbnailRenderer': {'thumbnail': {'thumbnails': [
            {'url': f'https://example.com/{video}/60'}, {'url': f'https://example.com/{video}/120'}]}}}}
    if not available:
        row['musicItemRendererDisplayPolicy'] = 'MUSIC_ITEM_RENDERER_DISPLAY_POLICY_GREY_OUT'
    return {'musicResponsiveListItemRenderer': row}


def reply(title, *items):
    return {'contents': {'tabbedSearchResultsRenderer': {'tabs': [{'tabRenderer': {'content': {
        'sectionListRenderer': {'contents': [{'musicShelfRenderer': {
            'title': {'runs': [{'text': title}]}, 'contents': list(items)}}]}}}}]}}}


SONGS = reply('Songs', item('song1', 'Monty on the Run', 'Rob Hubbard', '5:52'),
              item('song2', '夜 - Déjà Vu', 'Björk', '4:00'), item('gone', 'Blocked', 'Nobody', '1:00', False))
VIDEOS = reply('Videos', item('song1', 'Same video', 'Rob Hubbard', '5:52'),
               item('video1', '夜', '夜', '1:02:03'))


# yt_dlp's flat search results
YOUTUBE = {'entries': [
    {'ie_key': 'YoutubeTab', 'id': 'UC1', 'title': 'Rob Hubbard', 'channel': 'Rob Hubbard', 'duration': None},
    {'ie_key': 'Youtube', 'id': 'yt1', 'title': 'Commando', 'channel': 'Rob Hubbard - Topic', 'duration': 253},
    {'ie_key': 'Youtube', 'id': 'yt2', 'title': 'Live', 'channel': None, 'duration': None}]}


class SearchTests(unittest.TestCase):
    def search(self, *replies, youtube=OSError()):
        music.ytm = None
        with patch.object(music.yt_dlp.YoutubeDL, 'extract_info', side_effect=[youtube]) as self.youtube, \
                patch.object(music, '_LOG') as self.log:
            if YTMusic is None:
                return music.searchMusic('monty')
            with patch.object(YTMusic, '_send_request', side_effect=replies) as send:
                result = music.searchMusic('monty')
        self.assertEqual([call.args[1]['query'] for call in send.call_args_list], ['monty']*send.call_count)
        return result

    @unittest.skipUnless(YTMusic, 'ytmusicapi is not installed')
    def test_songs_then_videos(self):
        source, tracks = self.search(SONGS, VIDEOS)
        self.assertEqual(source, 'YouTube Music')
        self.assertEqual([t['id'] for t in tracks], ['song1', 'song2', 'video1'])
        self.assertEqual(tracks[0], {'id': 'song1', 'title': 'Monty on the Run', 'artist': 'Rob Hubbard',
                                     'duration': '5:52', 'image': 'https://example.com/song1/120'})
        self.assertEqual([(t['title'], t['artist']) for t in tracks[1:]], [('Deja Vu', 'Bjork'), ('???', '')])

    @unittest.skipUnless(YTMusic, 'ytmusicapi is not installed')
    def test_partial_and_empty_results(self):
        source, tracks = self.search(SONGS, OSError())
        self.assertEqual((source, [t['id'] for t in tracks]), ('YouTube Music', ['song1', 'song2']))
        self.youtube.assert_not_called()
        nothing = reply('Songs', {}), reply('Videos', {})
        self.assertEqual(self.search(*nothing, youtube={'entries': []}), ('YouTube', []))
        self.assertEqual(self.search(*nothing), ('YouTube Music', []))
        self.assertEqual(self.search(*nothing, youtube=YOUTUBE)[0], 'YouTube')

    def test_youtube_when_music_is_refused(self):
        source, tracks = self.search(OSError('HTTP 403'), youtube=YOUTUBE)
        self.assertEqual(source, 'YouTube')
        self.assertEqual(self.youtube.call_args.args[0], 'ytsearch30:monty')
        self.assertEqual([(t['id'], t['title'], t['artist'], t['duration'], t['image']) for t in tracks],
                         [('yt1', 'Commando', 'Rob Hubbard', '4:13', ''), ('yt2', 'Live', '', '', '')])
        self.assertIsNone(music.ytm)
        self.assertEqual(self.search(OSError()), (None, []))
        self.assertEqual(self.log.call_count, 2)

    def test_youtube_without_ytmusicapi(self):
        with patch.dict('sys.modules', ytmusicapi=None):
            source, tracks = self.search(youtube=YOUTUBE)
        self.assertEqual((source, len(tracks)), ('YouTube', 2))
        self.assertIn('ytmusicapi', self.log.call_args.args[0])


class ScreenTests(unittest.TestCase):
    def test_menu(self):
        self.assertEqual(music.setup(), ('MUSIC', []))
        cfg = configparser.ConfigParser(interpolation=None)
        cfg.read(Path(__file__).resolve().parents[1]/'omega.ini')
        menu = cfg['MAINMENUSECTION1']
        keys = {menu[f'entry{n}key']: menu[f'entry{n}func'] for n in range(1, menu.getint('entries')+1)}
        self.assertEqual(len(keys), menu.getint('entries'))
        self.assertEqual(keys['u'], 'MUSIC')

    def test_row(self):
        def row(title, artist, width=35, duration='4:19'):
            text = music.TrackRow({'title': title, 'artist': artist, 'duration': duration}, width)
            self.assertEqual(len(text), width)
            return text
        self.assertEqual(row('Wonderwall', 'Oasis'), 'Wonderwall - Oasis             4:19')
        self.assertEqual(row('Smells Like Teen Spirit', 'Nirvana'), 'Smells Like Teen... - Nirvana  4:19')
        self.assertEqual(row('Stairway to Heaven (Remaster)', 'Led Zeppelin'), 'Stairway to He... - Led Ze...  4:19')
        self.assertEqual(row('Live set', '', duration='1:02:03'), 'Live set                    1:02:03')
        for width in (17, 27, 75):
            row('T'*90, 'A'*90, width, '')

    def session(self, played, *keys, terms=('monty', '_')):
        track = {'title': '<PAUSE n=9> & more', 'artist': 'AC/DC', 'duration': '1:00', 'image': 'cover'}
        with patch.object(music, 'searchMusic',
                          return_value=('YouTube Music', [dict(track, id=f'abc{n}') for n in range(30)])), \
                patch.object(music.webaudio, 'plugFunction', return_value=played) as play:
            sent, self.screens = run_plugin(self, music, keys, terms)
        return sent, play.call_args_list

    def test_play_from_second_page(self):
        sent, calls = self.session(None, *['DOWN']*17, 'ENTER', 'BACK')
        self.assertEqual([call.args[1:] for call in calls], [('https://www.youtube.com/watch?v=abc17', 'cover', 'AC/DC')])
        self.assertNotIn('not available', sent)
        self.assertEqual(self.screens[0][5], '> <PAUSE n=9> & more - AC/DC'.ljust(35) + '1:00')
        for rows, row, position in ((self.screens[0], 5, '1/30'), (self.screens[15], 20, '16/30'),
                                    (self.screens[16], 5, '17/30'), (self.screens[-1], 6, '18/30')):
            self.assertEqual(([y for y in rows if rows[y][:1] == '>'], rows[3].split()), ([row], ['YouTube', 'Music:', position]))

    def test_unavailable_track_and_new_search(self):
        sent, calls = self.session(False, 'ENTER', 'BACK', 'BACK', terms=('monty', 'commando', '_'))
        self.assertEqual(len(calls), 1)
        self.assertEqual((sent.count('Track not available'), sent.count('Searching...')), (1, 2))

    def test_selection(self):
        with patch.object(music, 'PlayList') as play, patch.object(music.random, 'shuffle', side_effect=list.reverse):
            sent, calls = self.session(None, 'p', 's', 'DOWN', ' ', 'UP', ' ', 'RIGHT', ' ', 'p', ' ', 'BACK',
                                       's', 'c', 'p', 'BACK', terms=('monty', 'commando', '_'))
        self.assertEqual(calls, [])
        self.assertEqual([[t['id'] for t in call.args[1]] for call in play.call_args_list],
                         [['abc1', 'abc0', 'abc16'], ['abc0', 'abc1']])
        self.assertEqual(sent.count('Select some tracks with SPACE first'), 3)
        self.assertEqual([[rows[y][:2] for y in (5, 6)] + rows[3].split()[2:-1] for rows in self.screens],
                         [['> ', '  ']]*3 + [['  ', '> '], ['  ', '>*', '1', 'selected'], ['> ', ' *', '1', 'selected'],
                          ['>*', ' *', '2', 'selected'], ['> ', '  ', '2', 'selected'], ['>*', '  ', '3', 'selected'],
                          ['>*', '  ', '3', 'selected'], ['> ', '  ', '2', 'selected']]
                         + [['>*', ' *', '2', 'selected']]*2 + [['> ', '  ']]*2)


class PlaylistTests(unittest.TestCase):
    def play(self, streams, keys=(), addresses=('a', 'b', 'c'), cover=False, **client):
        """Returns what is sent to the terminal and the order of the events"""
        self.events, self.lookup = [], Mock(**{'poll.return_value': None})
        encoder = SimpleNamespace(txt_geo=(40, 25), colors={}, back='_', nl='\r', ellipsis='...')
        sent, keys, streams, addresses = [], iter(keys), iter(streams), iter(addresses)
        conn = SimpleNamespace(**{'mode': 'PET64', **client}, encoder=encoder, connected=True, SendTML=sent.append,
                               QueryFeature=lambda command: 0, ReceiveKey=lambda allowed: next(keys))
        tracks = [{'id': i, 'title': 'Title '+i, 'artist': 'R&B', 'duration': '3:00', 'image': ''} for i in 'abc']
        find = lambda conn, track: self.events.append('find '+track['id']) or self.lookup
        stream = lambda conn, url: self.events.append('play '+url) or next(streams)
        with patch.object(music, 'FindAudio', find), patch.object(music, 'StreamTrack', stream), \
                patch.object(music, 'AudioAddress', lambda conn, audio: next(addresses)), \
                patch.object(music, 'KeyPressed', return_value=False), patch.object(music, 'ShowCover', return_value=cover), \
                patch.object(music.webaudio, '_disable_split_preview', lambda conn: sent.append('COVER OFF')):
            music.PlayList(conn, tracks)
        self.assertIsNone(next(keys, None))
        return ''.join(sent)

    def test_next_track_is_looked_up_during_the_current_one(self):
        sent = self.play([False, False, False])
        self.assertEqual(self.events, ['find a', 'find b', 'play a', 'find c', 'play b', 'play c'])
        self.assertIn('R&amp;B<BR>', sent)
        self.assertIn('Track 2 of 3  3:00<BR>Next: Title c<BR>', sent)
        self.assertNotIn('Next track', sent)

    def test_skip_and_stop(self):
        self.play([True, False, True], [b'\r'])    # No question after the last track
        self.assertEqual(self.events[-1], 'play c')
        self.assertIn('Next track', self.play([True, True], [b'\r', b'_']))
        self.assertEqual(self.events[-2:], ['find c', 'play b'])
        self.lookup.kill.assert_called_once()

    def test_question_on_a_clean_screen(self):
        sent = self.play([True, False, False], [b'\r'], cover=True)
        self.assertEqual(sent.count('COVER OFF'), 3)
        self.assertRegex(sent, 'COVER OFF<CLR><WHITE>Title a[^/]*Track 1 of 3  3:00<BR>Next: Title b<BR><BR><KPROMPT t=RETURN>[^ ]*Next track')

    def test_key_that_stops_the_audio(self):
        for client, key in (({}, 'X'), ({'omega_sid_hz': 22000}, 'SPACE'), ({'mode': 'MSX1'}, 'STOP')):
            self.assertEqual(self.play([False]*3, **client).count(f'Press <KPROMPT t={key}><YELLOW> and wait'),
                             3, key)

    def test_unavailable_track(self):
        self.assertIn('Track not available', self.play([False, False], addresses=('a', '', 'c')))
        self.assertEqual(self.events[-1], 'play c')

    def test_late_replies_are_not_keys(self):
        for data, pressed in ((b'', False), (b'\x01\x01\x00', False), (b'\x01X', True), (b'\xff', True)):
            bbs, terminal = socket.socketpair()
            with bbs, terminal:
                terminal.sendall(data)
                conn = SimpleNamespace(socket=bbs, connected=True)
                self.assertEqual((music.KeyPressed(conn), conn.connected), (pressed, True))
                terminal.close()
                self.assertEqual((music.KeyPressed(conn), conn.connected), (False, False))
