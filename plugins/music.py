##############################################################################
# Music Search Plugin                                                        #
#                                                                            #
# Searches the YouTube Music catalogue, the source YMusic uses, and plays    #
# the results through the WebAudio plugin, or as a playlist.                 #
# YouTube Music requires https://github.com/sigma67/ytmusicapi. If it can't  #
# be used, the plugin searches YouTube with yt_dlp.                          #
#                                                                            #
# To test search and playback from the BBS directory:                        #
#   python -m plugins.music daft punk                                        #
##############################################################################

from common import turbo56k as TT   # Has to be the first one, circular import
from common import audio as AA
from common import omega_sid
from common.bbsdebug import _LOG, bcolors
from common.filetools import SendBitmap
from common.helpers import crop, formatX
from common.imgcvt import PreProcess, dithertype
from common.connection import Connection
from plugins import webaudio
from plugins._listview import KeyPressed, ListView
from plugins.c64gfx import plain

import random
import string
import subprocess
import sys
from functools import partial
from html import escape
from io import BytesIO
import requests
import yt_dlp
from PIL import Image

WATCH = 'https://www.youtube.com/watch?v='
ytm = None  # ytmusicapi client, shared by all the connections

##################
# Plugin setup
##################
def setup():
    fname = "MUSIC"
    parpairs = []
    return(fname,parpairs)

##############################
# Plugin callable function
##############################
def plugFunction(conn:Connection):

    columns,lines = conn.encoder.txt_geo
    _dec = conn.encoder.decode
    black = conn.encoder.colors.get('BLACK',0)
    back = _dec(conn.encoder.back)
    keys = string.ascii_letters + string.digits + " +-_,.$%&'!?()/:#"
    if back not in keys:
        keys += back

    def MusicTitle():
        conn.SendTML(f'<WINDOW top=0 bottom={lines-1}><CLR><YELLOW>Search music<BR>')
        if conn.QueryFeature(TT.LINE_FILL) < 0x80:
            if 'MSX' in conn.mode:
                conn.SendTML('<GREEN><LFILL row=1 code=23>')
            elif 'ZX' in conn.mode:
                conn.SendTML('<GREEN><LFILL row=1 code=45>')
            else:
                conn.SendTML('<GREEN><LFILL row=1 code=64>')
        else:
            conn.SendTML(f'<GREEN><HLINE n={columns}>')
        conn.SendTML(f'<WINDOW top=2 bottom={lines-1}>')	#Set Text Window

    ui = ListView(conn,'Search music')
    row = lambda track: TrackRow(track,ui.columns,conn.encoder.ellipsis)
    commands = [f'<KPROMPT t=RETURN>{ui.grey}Play  <KPROMPT t=SPACE>{ui.grey}Select',
                f'<RED>P{ui.grey}laylist  <RED>S{ui.grey}huffle  <RED>C{ui.grey}lear']
    selected = {}   # Tracks for the playlist, in order. Kept between searches
    conn.SendTML(f'<TEXT page=0 border={black} background={black}>')
    while conn.connected:
        MusicTitle()
        conn.SendTML('<BR>Search: <BR>(<BACK> to exit)<CRSRU><CRSRL n=3>')
        termino = ''
        # Receive search term
        while termino == '' and conn.connected:
            termino = _dec(conn.ReceiveStr(keys, columns-10, False)).strip()
        if termino in ['',back]:
            break
        conn.SendTML('<BR><BR>Searching...<SPINNER>')
        source,tracks = searchMusic(termino)
        if source == None:
            conn.SendTML('<ORANGE>Service unavailable...<PAUSE n=2>')
            continue
        elif len(tracks) == 0:
            conn.SendTML('<YELLOW>No results...<PAUSE n=2>')
            continue
        pos = 0
        while conn.connected:
            heading = f'{source}: {len(selected)} selected' if len(selected) > 0 else f'{source}:'
            key,pos = ui.browse(heading,tracks,row,pos,commands,lambda track: track['id'] in selected)
            track = tracks[pos]
            if key == 'BACK':
                break
            elif key == ' ':
                if selected.pop(track['id'],None) == None:
                    selected[track['id']] = track
            elif key == 'c':
                selected.clear()
            elif key == 'ENTER':
                ui.message('<YELLOW>Loading...')
                # Called directly: the TML parser evaluates tag parameters as Python code
                if webaudio.plugFunction(conn,WATCH+track['id'],track['image'],track['artist']) == False:
                    ui.message('<ORANGE>Track not available...<PAUSE n=2>')
                conn.SendTML(f'<NUL><CURSOR><TEXT border={black} background={black}>')
            elif key in ['p','s'] and len(selected) == 0:
                ui.message('<YELLOW>Select some tracks with SPACE first<PAUSE n=2>')
            elif key in ['p','s']:
                playlist = list(selected.values())
                if key == 's':
                    random.shuffle(playlist)
                PlayList(conn,playlist)
                conn.SendTML(f'<NUL><CURSOR><TEXT border={black} background={black}>')

    conn.SendTML(f'<WINDOW top=0 bottom={lines-1}>')	# Set Text Window

##################################################################
# "Title - Artist  4:19", always [width] characters long
# If it doesn't fit, a third of the space is left to the artist
##################################################################
def TrackRow(track, width, ellipsis='...'):
    time = ' '+track['duration'].rjust(5)
    width -= len(time)
    title,artist = track['title'],track['artist']
    if artist != '':
        artist = ' - '+crop(artist,max(width-len(title)-3,width//3),ellipsis)
    return (crop(title,width-len(artist),ellipsis)+artist).ljust(width)+time

##################################################################
# Play the tracks one after the other
##################################################################
def PlayList(conn:Connection, tracks):
    if conn.QueryFeature(TT.STREAM) >= 0x80:
        conn.SendTML('<CLR><BR><FORMAT>Your terminal does not support audio streaming!</FORMAT><PAUSE n=2>')
        return
    columns = conn.encoder.txt_geo[0]
    ellipsis = conn.encoder.ellipsis
    grey = '<GREY>' if 'MSX' in conn.mode else '<GREY1>'
    stop = webaudio._stop_key(conn)
    nl,back = [bytes(k,'latin1') for k in (conn.encoder.nl,conn.encoder.back)]

    audio = FindAudio(conn,tracks[0])
    for n,track in enumerate(tracks,1):
        upcoming = tracks[n] if n < len(tracks) else None
        info = '<CLR><WHITE>'+''.join(formatX(crop(track['title'],columns*2-1,ellipsis),columns))
        info += '<YELLOW>'+''.join(formatX(crop(track['artist'],columns-1,ellipsis),columns))
        info += f'{grey}<BR>Track {n} of {len(tracks)}  {track["duration"]}<BR>'
        if upcoming != None:
            info += f'Next: {escape(crop(upcoming["title"],columns-7,ellipsis),quote=False)}<BR>'
        loading = info+f'<BR><YELLOW>Press <KPROMPT t={stop}><YELLOW> and wait to skip or stop<BR><SPINNER>'
        conn.SendTML(loading)
        cover = ShowCover(conn,track['image'])
        if cover:
            conn.SendTML(loading)   # Again, below the cover
        url = AudioAddress(conn,audio)
        if upcoming != None:
            audio = FindAudio(conn,upcoming)    # Gets ready while this track is playing
        if url == '':
            conn.SendTML('<ORANGE>Track not available...<PAUSE n=2>')
        # A key pressed while loading also stops the track
        stopped = KeyPressed(conn) or (url != '' and StreamTrack(conn,url))
        if cover:
            webaudio._disable_split_preview(conn)
        leave = False
        if stopped and upcoming != None and conn.connected:
            conn.SendTML(f'{info}<BR><KPROMPT t=RETURN>{grey}Next track  <RED><BACK>{grey}Stop')
            leave = conn.ReceiveKey(nl+back) != nl
        if leave or not conn.connected:
            break
    if audio.poll() == None:
        audio.kill()
        audio.communicate()

##################################################################
# Start looking for the audio of a track, in another process:
# in this one it would interrupt the track being played
##################################################################
def FindAudio(conn:Connection, track):
    command = [sys.executable,'-m','yt_dlp','--ignore-config','--no-warnings','--socket-timeout','15',
               '--remote-components','ejs:npm','-f','worstaudio/worst','--print','url']   # Same format as WebAudio
    cookies = conn.bbs.PlugOptions.get('ytcookies','')
    if cookies != '':
        command += ['--cookies',cookies]
    return subprocess.Popen(command+[WATCH+track['id']],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,text=True,errors='replace')

##################################################################
# Wait for FindAudio(), returns '' if there is no audio
##################################################################
def AudioAddress(conn:Connection, audio):
    try:
        url,error = audio.communicate(timeout=60)
    except subprocess.TimeoutExpired:
        audio.kill()
        url,error = audio.communicate()
    if url.strip() == '':
        _LOG(f'Music Search - yt_dlp:{bcolors.FAIL} {error.strip() or "no answer"}{bcolors.ENDC}',id=conn.id,v=1)
    return url.strip()

##################################################################
# Show an image on the top half of the screen
# Returns False if it isn't possible
##################################################################
def ShowCover(conn:Connection, image):
    gfxmode = webaudio._choose_gfxmode(conn)
    if image == '' or gfxmode == None or not webaudio._supports_split_preview(conn):
        return False
    try:
        with Image.open(BytesIO(requests.get(image,headers=webaudio.hdrs,timeout=10).content)) as cover:
            logo = webaudio._build_split_logo(cover,gfxmode)
    except Exception as e:
        _LOG(f'Music Search - cover: {type(e).__name__}: {e}',id=conn.id,v=2)
        return False
    if SendBitmap(conn,logo,lines=12,display=False,gfxmode=gfxmode,preproc=PreProcess(contrast=1.5,saturation=1.5),dither=dithertype.BAYER2) is False:
        return False
    black = conn.encoder.colors.get('BLACK',0)
    conn.SendTML(f'<SPLIT row=12 multi=False bgtop={black} bgbottom={black} mode={conn.mode}><CURSOR>')
    return True

##################################################################
# Stream an audio address, returns True if the user stopped it
##################################################################
def StreamTrack(conn:Connection, url):
    if not omega_sid.enabled(conn):
        return AA.PlayAudio(conn,url,None)
    try:
        stopped,error = omega_sid.stream(conn,lambda rate:omega_sid.decode(url,rate))[3:]
    except (OSError,ValueError):    # Same as omega_sid.offer()
        conn.connected = False
        return True
    if error:
        webaudio._disable_split_preview(conn)   # OmegaTerm turns the cover off to play the audio
        conn.SendTML(f'<CLR><BR><YELLOW>{error}.<BR><PAUSE n=2>')
    return stopped

##################################################################
# Search YouTube Music, then YouTube if there is nothing to show
# Returns the source and its list of tracks
# The source is None if neither of them could be used
##################################################################
def searchMusic(termino):
    global ytm
    reached = None
    for source,search in [('YouTube Music',searchYTMusic),('YouTube',searchYouTube)]:
        tracks = {}
        try:
            for id,title,artist,duration,image in search(termino):
                tracks.setdefault(id,{'id':id,
                                      'title':plain(title or '').strip(' -') or '???',
                                      'artist':plain(artist or ''),
                                      'duration':duration or '',
                                      'image':image})
            reached = source
        except Exception as e:
            _LOG(f'Music Search - {source}:{bcolors.FAIL} {type(e).__name__}: {e}{bcolors.ENDC}',v=1)
            ytm = None  # The next search opens a new session
        if len(tracks) > 0:
            return source,list(tracks.values())
    return reached,[]

# Songs first, then videos
def searchYTMusic(termino):
    global ytm
    from ytmusicapi import YTMusic  # Imported here so the BBS starts without it
    client = ytm
    if client == None:
        session = requests.Session()
        session.request = partial(session.request,timeout=10)
        client = ytm = YTMusic(requests_session=session)
    for kind in ['songs','videos']:
        for i in client.search(termino,filter=kind):
            if i.get('videoId') and i.get('isAvailable',True):
                artist = ', '.join(a['name'] for a in i.get('artists') or [])
                images = i.get('thumbnails') or [{'url':''}]
                yield i['videoId'],i['title'],artist,i.get('duration'),images[-1]['url']

def searchYouTube(termino):
    with yt_dlp.YoutubeDL({'quiet':True, 'extract_flat':True, 'socket_timeout':15}) as ydl:
        for i in ydl.extract_info('ytsearch30:'+termino,download=False)['entries']:
            if i.get('ie_key') == 'Youtube':    # Skip channels and playlists
                artist = (i.get('channel') or '').removesuffix(' - Topic')
                minutes,seconds = divmod(int(i.get('duration') or 0),60)
                duration = f'{minutes}:{seconds:02}' if minutes+seconds > 0 else ''
                images = i.get('thumbnails') or [{'url':''}]
                yield i['id'],i['title'],artist,duration,images[-1]['url']

##################################################################
# Command line test, doesn't need the BBS to be running
##################################################################
if __name__ == '__main__':
    import argparse
    import asyncio
    import configparser
    from types import SimpleNamespace
    from common.audio import PcmStream

    parser = argparse.ArgumentParser(prog='python -m plugins.music', description='Search, then try to play the first result')
    parser.add_argument('-c', '--config', default='omega.ini', help='BBS configuration file')
    parser.add_argument('term', nargs='+')
    args = parser.parse_args()
    config = configparser.ConfigParser(interpolation=configparser.ExtendedInterpolation())
    config.read(args.config)
    options = dict(config.items('PLUGINS')) if config.has_section('PLUGINS') else {}

    source,tracks = searchMusic(' '.join(args.term))
    if tracks == []:
        raise SystemExit('No results' if source else 'Search failed')
    print(f'{source}:')
    for i,track in enumerate(tracks):
        print(f'{i:>2} {TrackRow(track,75)}')
    conn = SimpleNamespace(id=0, bbs=SimpleNamespace(PlugOptions=options), encoder=SimpleNamespace(txt_geo=(80,25)))
    for name,address in [('Playback',webaudio.ytdlp_resolve(conn,WATCH+tracks[0]['id'],'')[0]),
                         ('Playlist',AudioAddress(conn,FindAudio(conn,tracks[0])))]:
        pcm = PcmStream(address,11520)
        samples = len(asyncio.run(pcm.read(11520*5)))
        pcm.stop()
        if samples == 0:
            raise SystemExit(f'{name} failed')
        print(f'{name} OK')
