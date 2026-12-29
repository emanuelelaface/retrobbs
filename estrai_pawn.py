"""Esportazione ripetibile dei dati del gioco fornito. Solo libreria standard."""
import argparse
import json
from pathlib import Path
from zipfile import ZipFile
from plugins.pawn.disks import Disks, disks, validated, prg


def strings(bank, table):
    """The first 256 bytes contain two 128-way node tables, then BE offsets."""
    previous = -1
    for i in range(256, len(table)-1, 2):
        start = int.from_bytes(table[i:i+2], 'big')
        if start == 0 and previous >= 0:
            return
        if start <= previous or start >= len(bank):
            raise ValueError('Indice testi non valido')
        previous = start
        node, text, bit = 0, bytearray(), start*8
        while bit < len(bank)*8:
            branch = (bank[bit//8] >> (bit % 8)) & 1
            bit += 1
            node = table[node + 128*branch]
            if node == 128:
                break
            if node > 128:
                text.append(node & 127)
                node = 0
        else:
            raise ValueError('Testo troncato')
        yield dict(id=(i-256)//2, offset=start, text=text.decode('ascii'))


def packed(data):
    """MSB first. Four six-bit leaves supply three bytes."""
    if data[:3] != bytes.fromhex('3e8281'):
        raise ValueError('Intestazione immagine non valida')
    parts, node = [], 0
    for byte in data[1+2*(data[0]+1):]:
        for shift in range(7, -1, -1):
            v = data[2 + 2*node - ((byte >> shift) & 1)]
            if v & 128:
                node = v & 127
                continue
            node = 0
            if len(parts) == 3:
                for j, part in enumerate(parts):
                    yield part | (((v >> (4-2*j)) & 3) << 6)
                parts.clear()
            else:
                parts.append(v)


def unpack(data):
    stream = packed(data)
    bg, third, count = next(stream), next(stream), next(stream)
    codes = {next(stream): n + 1 for n in range(count)}
    buf = bytearray()
    while len(buf) < 6904:
        k = next(stream)
        if k in codes:
            buf.extend(buf[-1:] * codes[k])
        else:
            buf.append(k)
    # The last run may extend into the padding after colour RAM.
    if max(bg, third) > 15:
        raise ValueError('Dimensioni o colori non validi')
    return bytes([bg, third]) + buf[:6904]


def koala(pic):
    # The 19 rows are centred on the 25-row screen. 01 selects black in
    # the bars even on scenes whose global 00 colour is not black.
    bars, screen, attrs = bytes([0x55])*960, bytes(120), bytes([pic[1]])*760
    kla = (b'\x00\x60' + bars + pic[2:6082] + bars + screen + pic[6146:] +
           screen + screen + attrs + screen + pic[:1])
    if len(kla) != 10003:
        raise ValueError('Koala non valido')
    return kla


def read_extras(dox, hints):
    """Run the two original PRG loaders, transcribe just the game-related pages."""
    from plugins.pawn.processor import Machine
    import re

    def load(prg, runs):
        m = Machine()
        r, c = m.ram, m.cpu
        c.s, c.p = 246, 32
        r[0:2] = b'\x2f\x37'
        r[0x2b:0x2f] = b'\x01\x08' + (2049+len(prg)-2).to_bytes(2,'little')
        r[2049:2049+len(prg)-2] = prg[2:]
        m.stop[0xa659] = 1
        for _ in range(runs):
            c.pc = 2065
            m.run(4_000_000)
            if c.pc not in (0xff5b, 0xa659):
                raise ValueError('Avvio del documento C64 non riuscito')
        return bytes(r)

    def transcript(block):
        chars = []
        for v in block:
            if v == 20 and chars:
                chars.pop()
            elif v == 13:
                chars.append('\n')
            elif 32 <= v < 127:
                chars.append(chr(v))
        return ''.join(chars)

    guide = transcript(load(dox,1)[0x457d:0x49ad])
    clues = transcript(load(hints,3)[0x2c76:0x33a9])
    quiz = []
    for item in clues.split('QUESTION:')[1:]:
        lines = [' '.join(x.split()) for x in re.split(r'CLUE\s*\d\s*=', item)]
        quiz.append(dict(question=lines[0], clues=lines[1:]))
    if len(quiz) != 11 or any(not item['clues'] for item in quiz):
        raise ValueError('Suggerimenti non validi')
    return guide, quiz


def export(dest, archive=None):
    if archive:
        with ZipFile(archive) as z:
            sides = []
            for i in range(3):
                info = z.getinfo(f'PAWN{i}.D64')
                if info.file_size != 174848:
                    raise ValueError('Dimensione D64 inattesa')
                sides.append(validated(z.read(info), i))
        d = Disks(*sides[:2])
    else:
        d = disks()
    dest.mkdir(parents=True, exist_ok=False)
    images = dest / 'images'
    images.mkdir()
    (dest/'THE-PAWN.prg').write_bytes(d.program)
    (dest/'CAMEO.bin').write_bytes(d.resource(4))
    if archive:
        for name, track in [('DOX', 17), ('HINTS', 19)]:
            (dest/f'{name}.prg').write_bytes(prg(sides[2],track,0))
        guide, hints = read_extras((dest/'DOX.prg').read_bytes(), (dest/'HINTS.prg').read_bytes())
        (dest/'istruzioni-grezze.txt').write_text(guide+'\n', encoding='utf8')
        (dest/'indizi.json').write_text(json.dumps(hints, indent=2)+'\n', encoding='utf8')
    texts = list(strings(d.resource(2), d.resource(3)))
    (dest/'testi.json').write_text(json.dumps(texts, indent=2)+'\n', encoding='utf8')
    for pic in range(30):
        (images/f'{pic:02}.KLA').write_bytes(koala(unpack(d.resource(5+pic))))
    (dest/'catalogo.json').write_text(json.dumps([
        dict(id=i, track=t, sector=s, blocks=n, side=f)
        for i, (t,s,n,f) in enumerate(d.catalog)], indent=2)+'\n', encoding='utf8')
    print(f'{len(texts)} stringhe, 30 immagini Koala e programma C64 in {dest}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('destinazione', type=Path, help='Nuova cartella da creare')
    parser.add_argument('--zip', type=Path, help='The-Pawn_C64_EN.zip per includere DOX e HINTS')
    args = parser.parse_args()
    export(args.destinazione, args.zip)
