###############################################################################
# Podcast Plugin 20240826 written by Emanuele Laface                          #
#                                                                             #
# This plugin requires feedpareser to work and it is a Python                 #
# implementation of https://performance-partners.apple.com/search-api         #
###############################################################################

from common import turbo56k as TT
from common import filetools as FT
from common import audio as AA
from common.imgcvt import cropmodes, PreProcess, gfxmodes, dithertype
from common.connection import Connection
from plugins import webaudio
from plugins._listview import ListView
from plugins.c64gfx import fit

import string
import feedparser
import requests
import io
from PIL import Image

##################
# Plugin setup
##################
def setup():
    fname = "PODCAST"
    parpairs = []
    return(fname,parpairs)

##############################
# Plugin callable function
##############################
def plugFunction(conn:Connection):

    _dec = conn.encoder.decode
    columns,lines = conn.encoder.txt_geo
    tml = f'<NUL n=2><SPLIT bgbottom={conn.encoder.colors["BLACK"]} mode="_C.mode"><CLR>'

    def PodcastTitle(conn:Connection):
        conn.SendTML(f'<WINDOW top=0 bottom={lines-1}><CLR><YELLOW>Search internet podcasts<BR>')
        if conn.QueryFeature(TT.LINE_FILL) < 0x80:
            if 'MSX' in conn.mode:
                conn.SendTML('<GREEN><LFILL row=1 code=23>')
            elif 'ZX' in conn.mode:
                conn.SendTML('<GREEN><LFILL row=1 code=45>')
            else:
                conn.SendTML('<GREEN><LFILL row=1 code=64>')
        else:
            conn.SendTML(f'<GREEN><HLINE n={conn.encoder.txt_geo[0]}>')
        conn.SendTML(f'<WINDOW top=2 bottom={lines-1}>') 	# Set Text Window
    ecolors = conn.encoder.colors
    ui = ListView(conn,'Search internet podcasts')
    row = lambda podcast: fit(podcast['collectionName'],ui.columns)
    eprow = lambda episode: fit(episode.get('title',''),ui.columns)
    conn.SendTML(f'<TEXT page=0 border={ecolors["BLACK"]} background={ecolors["BLACK"]}>')
    loop = True
    while loop == True:
        PodcastTitle(conn)
        conn.SendTML('<BR>Search: <BR>(<BACK> to exit)<CRSRU><CRSRL n=3>')
        keys = string.ascii_letters + string.digits + ' +-_,.$%&'
        back = conn.encoder.decode(conn.encoder.back)
        if back not in keys:
            keys += back
        termino = ''
        # Receive search term
        while termino == '':
            termino = _dec(conn.ReceiveStr(keys, columns-10, False))
            if conn.connected == False :
                return()
            if termino == back:
                conn.SendTML(f'<WINDOW top=0 bottom={lines}>')
                return()
        conn.SendTML('<BR><BR>Searching...<SPINNER>')
        searchRes = searchPodcast(termino)
        if searchRes == False:
            conn.SendTML('<ORANGE>Service unavailable...<PAUSE n=2>')
            continue
        elif searchRes['resultCount'] == 0:
            conn.SendTML('<YELLOW>No results...<PAUSE n=2>')
            continue
        pos = 0
        while True:
            key,pos = ui.browse('Results:',searchRes['results'],row,pos,[f'<KPROMPT t=RETURN>{ui.grey}Episodes'])
            if key == 'BACK':
                break
            if key == 'ENTER':
                podcast = searchRes['results'][pos]
                ui.message('<YELLOW>Loading...<SPINNER>')
                episodes = getEpisodes(podcast)
                if episodes == False:
                    ui.message('<ORANGE>Service unavailable...<PAUSE n=2>')
                    continue
                elif len(episodes) == 0:
                    ui.message('<YELLOW>No episodes...<PAUSE n=2>')
                    continue
                try:
                    r = requests.get(podcast['artworkUrl100'],timeout=15)
                    newimage = Image.open(io.BytesIO(r.content))
                    newimage.thumbnail((110,110))
                except:
                    newimage = None
                if conn.mode == "PET64":
                    gm = gfxmodes.C64HI
                elif conn.mode == "PET264":
                    gm = gfxmodes.P4HI
                else:
                    gm = conn.encoder.def_gfxmode

                # Show the image above the list, returns how many rows it takes
                def ShowImage():
                    if newimage == None or conn.QueryFeature(TT.SPLIT_SCR) >= 0x80:
                        return 0
                    favicon = FT.SendBitmap(conn,newimage, lines=12, cropmode=cropmodes.TOP ,gfxmode=gm,preproc=PreProcess(contrast=1.5,saturation=1.5),dither=dithertype.BAYER2, display=False)
                    if favicon == False:
                        return 0
                    conn.SendTML(f'<SPLIT row=12 mode=False bgtop={ord(favicon)} bgbottom={conn.encoder.colors.get("BLACK",0)} mode={conn.mode}>')
                    return 12

                epui = ListView(conn,'Search internet podcasts',ShowImage())
                eppos = 0
                while True:
                    key,eppos = epui.browse(podcast['collectionName'],episodes,eprow,eppos,[f'<KPROMPT t=RETURN>{ui.grey}Play'])
                    if key == 'BACK':
                        conn.SendTML(tml)
                        break
                    if key == 'ENTER':
                        url = None
                        for link in episodes[eppos].get('links',[]):
                            if 'mpeg' in link.get('type',''):
                                url = link['href']
                        if url == None:
                            epui.message('<YELLOW>Invalid Stream...<PAUSE n=2>')
                        else:
                            epui.message(f'<YELLOW>Press <KPROMPT t={webaudio._stop_key(conn)}><YELLOW> and wait to stop <SPINNER>')
                            from common import omega_sid
                            if not omega_sid.offer(conn, url):
                                AA.PlayAudio(conn, url, None)
                            conn.SendTML(f'<NUL><CURSOR><TEXT border={ecolors["BLACK"]} background={ecolors["BLACK"]}>')
                            if epui.split:  # OmegaTerm turns the image off to play the audio
                                conn.SendTML(tml)
                                ShowImage()

def searchPodcast(termino):
    baseurl = 'https://itunes.apple.com/search?entity=podcast&term='
    try:
        query = requests.get(baseurl+termino.replace(' ','+'))
    except:
        return False
    if (query.reason == 'OK'):
        return query.json()
    else:
        return False
def getEpisodes(podcast):
    try:
        query = feedparser.parse(podcast['feedUrl'])['entries']
    except:
        try:
            feedparser.api._XML_AVAILABLE = False
            query = feedparser.parse(podcast['feedUrl'])['entries']
        except:
            feedparser.api._XML_AVAILABLE = True
            return False
    return query
