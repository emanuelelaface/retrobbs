##############################################################################
# Radio Plugin 20240411 written by Emanuele Laface                           #
#                                                                            #
# This plugin requires pyradios to work and it is a Python implementaiton of #
# https://api.radio-browser.info/ free API (It uses GPL 3).                  #
##############################################################################

from common import turbo56k as TT
from common.connection import Connection
from plugins import webaudio
from plugins._listview import ListView
from plugins.c64gfx import pair

import string
from pyradios import RadioBrowser

rb = RadioBrowser()

##################
# Plugin setup
##################
def setup():
    fname = "RADIO"
    parpairs = []
    return(fname,parpairs)

##############################
# Plugin callable function
##############################
def plugFunction(conn:Connection):

    columns,lines = conn.encoder.txt_geo
    _dec = conn.encoder.decode

    def RadioTitle(conn:Connection):
        conn.SendTML(f'<WINDOW top=0 bottom={lines-1}><CLR><YELLOW>Search internet radios<BR>')
        if conn.QueryFeature(TT.LINE_FILL) < 0x80:
            if 'MSX' in conn.mode:
                conn.SendTML('<GREEN><LFILL row=1 code=23>')
            elif 'ZX' in conn.mode:
                conn.SendTML('<GREEN><LFILL row=1 code=45>')
            else:
                conn.SendTML('<GREEN><LFILL row=1 code=64>')
        else:
            conn.SendTML(f'<GREEN><HLINE n={conn.encoder.txt_geo[0]}>')
        conn.SendTML(f'<WINDOW top=2 bottom={lines-1}>')	#Set Text Window
    ecolors = conn.encoder.colors
    ui = ListView(conn,'Search internet radios')
    row = lambda radio: pair(radio['name'],radio['countrycode'],ui.columns)
    conn.SendTML(f'<TEXT page=0 border={ecolors["BLACK"]} background={ecolors["BLACK"]}>')
    loop = True
    while loop == True:
        RadioTitle(conn)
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
        searchRes = searchRadio(termino)
        if searchRes == False:
            conn.SendTML('<ORANGE>Service unavailable...<PAUSE n=2>')
            continue
        elif len(searchRes) == 0:
            conn.SendTML('<YELLOW>No results...<PAUSE n=2>')
            continue
        pos = 0
        while True:
            key,pos = ui.browse('Results:',searchRes,row,pos,[f'<KPROMPT t=RETURN>{ui.grey}Play'])
            if key == 'BACK':
                break
            if key == 'ENTER':
                ui.message('<YELLOW>Connecting...')
                url = searchRes[pos]['url']
                image = searchRes[pos]['favicon'] if len(searchRes[pos]['favicon']) > 0 else None
                # Called directly: the TML parser evaluates tag parameters as Python code
                if webaudio.plugFunction(conn,url,image,'') == False:
                    ui.message('<ORANGE>Station not available...<PAUSE n=2>')
                conn.SendTML(f'<NUL><CURSOR><TEXT border={ecolors["BLACK"]} background={ecolors["BLACK"]}>')

    conn.SendTML(f'<WINDOW top=0 bottom={lines}>')	# Set Text Window

def searchRadio(termino):
    urls = []
    res = []
    try:
        query = rb.search(name=termino, name_exact=False)
        for i in query:
            if i['url'] not in urls:
                res.append(i)
                urls.append(i['url'])
    except:
        return False
    return res
