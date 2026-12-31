##############################################################################
# HVSC Plugin 20240411 written by Emanuele Laface                            #
#                                                                            #
# This plugin uses the HVSC API to search for SID files                      #
# ############################################################################

from common import turbo56k as TT
from common.style import bbsstyle
from common import filetools as FT
from common.helpers import formatX, crop, text_displayer
from common.connection import Connection
from common.bbsdebug import _LOG
from common.imgcvt import cropmodes, PreProcess
from common import audio as AA
from plugins._listview import ListView
from plugins.c64gfx import pair

import string
import requests
import sys, os
import tempfile
import re

###############
# Plugin setup
###############
def setup():
    fname = "HVSC"
    parpairs = []
    return(fname,parpairs)

###################################
# Plugin callable function
###################################
def plugFunction(conn:Connection):

    def HVSCTitle(conn:Connection):
        conn.SendTML('<WINDOW top=0 bottom=24><CLR><YELLOW>Browse HVSC Database<BR>')
        if conn.QueryFeature(TT.LINE_FILL) < 0x80:
            conn.SendTML('<GREEN><LFILL row=1 code=64>')
        else:
            conn.SendTML('<GREEN><HLINE n=40>')
        conn.Sendall(TT.set_Window(2,24))	#Set Text Window
    ecolors = conn.encoder.colors
    ui = ListView(conn,'Browse HVSC Database')
    row = lambda sid: pair(sid['title'],sid['year'],ui.columns)
    conn.Sendall(TT.to_Text(0,ecolors['BLACK'],ecolors['BLACK']))
    loop = True
    while loop == True:
        HVSCTitle(conn)
        conn.SendTML('<BR>Search: <BR>(<LARROW> to exit)<CRSRU><CRSRL n=3>')
        keys = string.ascii_letters + string.digits + ' +-_,.$%&'
        termino = ''
        #Receive search term
        while termino == '':
            termino = conn.ReceiveStr(bytes(keys,'ascii'), 30, False)
            if conn.connected == False :
                return()
            if termino == '_':
                conn.Sendall(TT.set_Window(0,25))
                return()
        conn.SendTML(' <BR><BR>Results:<BR><BR>')
        searchRes = searchHVSC(termino)
        if searchRes == False:
            conn.SendTML('<ORANGE>Service unavailable...<PAUSE n=2>')
            continue
        if len(searchRes) == 0:
            continue
        pos = 0
        while True:
            key,pos = ui.browse('Results:',searchRes,row,pos,[f'<KPROMPT t=RETURN>{ui.grey}Play'])
            if key == 'BACK':
                break
            if key == 'ENTER':
                ui.message('<YELLOW>Loading...<SPINNER>')
                url = searchRes[pos]['url']
                try:
                    sidData = requests.get(url,timeout=15)
                except requests.RequestException:
                    sidData = None
                if sidData != None and sidData.ok:
                    sidFile = tempfile.NamedTemporaryFile(suffix='.sid')
                    with open(sidFile.name, "wb") as f:
                        f.write(sidData.content)
                    AA.CHIPStream(conn,sidFile.name,300,True)
                else:
                    ui.message('<ORANGE>Tune not available...<PAUSE n=2>')
                conn.SendTML(f'<NUL><CURSOR><TEXT border={ecolors["BLACK"]} background={ecolors["BLACK"]}>')

    conn.Sendall(TT.set_Window(0,24))	#Set Text Window

def searchHVSC(termino):
    query_url = 'https://www.hvsc.c64.org/api/v1/sids?q='
    dl_url = 'https://www.hvsc.c64.org/download/sids/'
    try:
        query = requests.get(query_url+termino,timeout=15)
        query.raise_for_status()
        query_json = query.json()
    except (requests.RequestException,ValueError):
        return False

    res = []
    for i in query_json:
        entry = {}
        if i['title'] == "<?>":
            entry['title'] = "No Title"
        else:
            entry['title'] = i['title']
        entry['url'] = dl_url+str(i['id'])
        year = re.findall(r"[0-9]{4,7}", i['released'])
        if len(year) > 0:
            entry['year'] = year[0]
        else:
            entry['year'] = 'UNKN'
        res.append(entry)
    return res
