"""Anteprima locale facoltativa. Il motore e il plugin sono quelli della BBS.

Il terminale qui sotto implementa solo i tag usati dal gioco. Non è un emulatore
del C64. La mappa dei caratteri proviene da docs/pet-screencodes.png del progetto
RetroBBS allegato. Palette Colodore come in common/imgcvt/c64.py.
"""
import base64
import sys
from html.parser import HTMLParser
from pathlib import Path
from plugins import pawn
from plugins.pawn.game import Game, Slots
from plugins.pawn.terminal import ALPHABET, helptext, hint_text

LOCAL = Path.home() / '.retrobbs-pawn'

FONT = base64.b64decode(
    'PGZubmBiPAAAADwGPmY+AABgYHxmZnwAAAA8YGBgPAAABgY+ZmY+AAAAPGZ+YDwAAA4YPhgYGAAAAD5mZj4G'
    'fABgYHxmZmYAABgAOBgYPAAABgAGBgYGPABgYGx4bGYAADgYGBgYPAAAAGZ/f2tjAAAAfGZmZmYAAAA8ZmZm'
    'PAAAAHxmZnxgYAAAPmZmPgYGAAB8ZmBgYAAAAD5gPAZ8AAAYfhgYGA4AAABmZmZmPgAAAGZmZjwYAAAAY2t/'
    'PjYAAABmPBg8ZgAAAGZmZj4MeAAAfgwYMH4APDAwMDAwPAAMEjB8MGL8ADwMDAwMDDwAABg8fhgYGBgAEDB/'
    'fzAQAAAAAAAAAAAAGBgYGAAAGABmZmYAAAAAAGZm/2b/ZmYAGD5gPAZ8GABiZgwYMGZGADxmPDhnZj8ABgwY'
    'AAAAAAAMGDAwMBgMADAYDAwMGDAAAGY8/zxmAAAAGBh+GBgAAAAAAAAAGBgwAAAAfgAAAAAAAAAAABgYAAAD'
    'BgwYMGAAPGZudmZmPAAYGDgYGBh+ADxmBgwwYH4APGYGHAZmPAAGDh5mfwYGAH5gfAYGZjwAPGZgfGZmPAB+'
    'ZgwYGBgYADxmZjxmZjwAPGZmPgZmPAAAABgAABgAAAAAGAAAGBgwDhgwYDAYDgAAAH4AfgAAAHAYDAYMGHAA'
    'PGYGDBgAGAAAAAD//wAAABg8Zn5mZmYAfGZmfGZmfAA8ZmBgYGY8AHhsZmZmbHgAfmBgeGBgfgB+YGB4YGBg'
    'ADxmYG5mZjwAZmZmfmZmZgA8GBgYGBg8AB4MDAwMbDgAZmx4cHhsZgBgYGBgYGB+AGN3f2tjY2MAZnZ+fm5m'
    'ZgA8ZmZmZmY8AHxmZnxgYGAAPGZmZmY8DgB8ZmZ8eGxmADxmYDwGZjwAfhgYGBgYGABmZmZmZmY8AGZmZmZm'
    'PBgAY2Nja393YwBmZjwYPGZmAGZmZjwYGBgAfgYMGDBgfgAYGBj//xgYGMDAMDDAwDAwGBgYGBgYGBgzM8zM'
    'MzPMzDOZzGYzmcxm'
)
COLORS = {name:n for n,name in enumerate(
    'BLACK WHITE RED CYAN PURPLE GREEN BLUE YELLOW ORANGE BROWN PINK GREY1 GREY2 LTGREEN LTBLUE GREY3'.split())}
PALETTE = [bytes.fromhex(v) for v in (
    '000000 ffffff 96282e 5bd6ce 9f2dad 41b936 2724c4 eff347 9f4815 5e3500 '
    'da5f66 474747 787878 91ff84 6864ff aeaeae').split()]


class Preview(HTMLParser):
    name = 'PET64'
    mode = 'PET64'
    txt_geo = (40, 25)
    tml_mono = {}
    T56KVer = 0.7
    def_gfxmode = 1
    back, bs, nl = '_', '\x08', '\r'
    connected = True
    local_saves = LOCAL

    def __init__(self):
        super().__init__()
        self.encoder = self
        self.top = self.col = self.row = 0
        self.cursor = self.reverse = False
        self.ink = 1
        self.pixels = bytearray(320*200)

    def decode(self, raw):
        return raw

    def QueryFeature(self, cmd):
        return 0

    def get_bitmap_stream(self, planes, colors, border, mode, lines, show):
        return (*planes, colors[1])

    def Sendallbin(self, packet):
        bitmap, screen, color, bg = packet
        for cell, attr in enumerate(screen):
            colors = (bg, attr >> 4, attr & 15, color[cell] & 15)
            origin = (cell // 40)*2560 + (cell % 40)*8
            for line in range(8):
                value = bitmap[cell*8 + line]
                for pair in range(4):
                    i = origin + line*320 + 2*pair
                    self.pixels[i] = self.pixels[i+1] = colors[(value >> (6-2*pair)) & 3]

    def SendTML(self, text):
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        tag = tag.upper()
        opts = dict(attrs)
        if tag in COLORS:
            self.ink = COLORS[tag]
        elif tag == 'CLR':
            self.row, self.col = self.top, 0
            self.pixels[self.top*2560:] = bytes((25-self.top)*2560)
        elif tag == 'SPLIT':
            self.top = int(opts['row'])
        elif tag == 'BR':
            self.row += 1
            self.col = 0
        elif tag == 'DEL' and self.col:
            self.col -= 1
            self.handle_data(' ')
            self.col -= 1
        elif tag in ('RVSON', 'RVSOFF'):
            self.reverse = tag == 'RVSON'
        elif tag == 'CURSOR':
            self.cursor = opts.get('enable') != 'False'

    def handle_data(self, text):
        for ch in text:
            code = ord(ch)-96 if 'a' <= ch <= 'z' else ord(ch)
            if code >= 96:
                code = 63
            origin = self.row*2560 + self.col*8
            for y in range(8):
                mask = FONT[code*8+y]
                for x in range(8):
                    lit = bool(mask & (128 >> x)) ^ self.reverse
                    self.pixels[origin + y*320 + x] = self.ink if lit else 0
            self.col += 1

    def frame(self):
        pixels = self.pixels.copy()
        if self.cursor:
            for j in range(8):
                start = self.row*2560 + self.col*8 + j*320
                pixels[start:start+8] = bytes([self.ink])*8
        return b'P6\n320 200\n255\n' + b''.join(map(PALETTE.__getitem__, pixels))


class Window(Preview):
    def __init__(self, tk, root):
        super().__init__()
        self.tk = tk
        self.root = root
        root.title('The Pawn  /  RetroBBS')
        root.configure(background='black')
        scale = min(3, (root.winfo_screenwidth()-48)//320, (root.winfo_screenheight()-120)//200)
        self.scale = max(1, scale)
        self.display = tk.Label(root, borderwidth=0, background='black')
        self.display.pack(padx=12, pady=12)
        self.status = tk.Label(root, fg='#ffed72', background='black', font=('Courier', 12))
        self.status.pack(pady=(0,12))
        self.pending = tk.StringVar(root)
        root.bind('<KeyPress>', self.keypress)
        root.protocol('WM_DELETE_WINDOW', lambda: self.pending.set('_'))

    def keypress(self, event):
        key = {'Return':'\r', 'KP_Enter':'\r', 'BackSpace':'\x08',
               'Delete':'\x08', 'Escape':'_'}.get(event.keysym, event.char)
        if len(key) == 1 and key in ALPHABET + '\r\x08_':
            self.pending.set(key)

    def Receive(self, count):
        hint = 'INVIO  Comando      ?  Aiuto' if self.cursor else 'SPAZIO  Continua'
        self.status.config(text=hint + '      ESC  Esci')
        pic = self.tk.PhotoImage(data=self.frame(), format='PPM', master=self.root)
        self.pic = pic.zoom(self.scale, self.scale)
        self.display.config(image=self.pic)
        self.root.wait_variable(self.pending)
        return self.pending.get().encode('ascii')


def console():
    g = Game(Slots(LOCAL))
    r = g.start()
    print('THE PAWN   |   ?  Guida   /EXIT  Esci')
    while not r.leave:
        print(f'\n{r.title}   [{r.score}]\n{r.text}')
        while True:
            try:
                cmd = input('> ').strip().upper()
            except (KeyboardInterrupt, EOFError):
                return
            if cmd in ('/EXIT','/ESCI','/BBS'):
                return
            if cmd in ('?', '/HELP', '/AIUTO'):
                print(helptext(False))
            elif cmd == '/SAVES':
                print(', '.join(g.slots.names()) or 'No saves yet.')
            elif cmd.startswith('/HINT'):
                print(hint_text(cmd))
            elif cmd in ('IMAGE','/IMAGE','/TEXT'):
                print('Usa la finestra Tk per le immagini.')
            elif len(cmd)>110 or any(c not in ALPHABET for c in cmd):
                print('Usa fino a 110 caratteri inglesi.')
            else:
                r = g.play(cmd)
                break


if __name__ == '__main__':
    if '--testo' in sys.argv:
        console()
    else:
        try:
            import tkinter as tk
            window = tk.Tk()
        except (ImportError, OSError, RuntimeError) as err:
            print('Tk non disponibile.', err)
            console()
        except Exception as err:
            if err.__class__.__name__ != 'TclError':
                raise
            print('Nessun display grafico.', err)
            console()
        else:
            try:
                pawn.plugFunction(Window(tk, window))
            finally:
                window.destroy()
