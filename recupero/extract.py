"""Read the supplied D81 and export the assets and editable data to a new folder."""
import argparse
import hashlib
import json
from pathlib import Path
if __package__:
    from .reference import BASE, PRG, COMMANDS, ROOMS, ITEMS, Reference, clean, string, word
else:
    from reference import BASE, PRG, COMMANDS, ROOMS, ITEMS, Reference, clean, string, word


def disk_files(disk):
    if len(disk) != 819200:
        raise ValueError("Expected 80 tracks, 40 sectors, 256 bytes per sector")

    def blocks(track, sector):
        seen = set()
        while track:
            if not (1 <= track <= 80 and 0 <= sector < 40) or (track, sector) in seen:
                raise ValueError("Invalid D81 sector chain")
            seen.add((track, sector))
            start = ((track - 1) * 40 + sector) * 256
            block = disk[start:start + 256]
            track, sector = block[:2]
            yield block

    header = next(blocks(40, 0))
    for directory in blocks(*header[:2]):
        for n in range(0, 256, 32):
            rec = directory[n:n+32]
            if rec[2] != 0x82:
                continue
            name = rec[5:21].rstrip(b'\xa0').decode('ascii')
            data = list(blocks(*rec[3:5]))
            if len(data) != int.from_bytes(rec[30:32], 'little'):
                raise ValueError(name)
            yield name, b''.join(b[2:256 if b[0] else b[1] + 1] for b in data)


def text(*addresses):
    # The disc pads text manually for 40 columns. Join it for variable widths.
    result = clean(' '.join(string(a) for a in addresses))
    for a, b in [('notsafe.', 'not safe.'), ('keeper.The', 'keeper. The'),
                 ('why,and', 'why, and'), ('wall,its', 'wall, its'),
                 ('dark,no', 'dark, no'), ('chair.Everything', 'chair. Everything'),
                 ('island.The', 'island. The'), ('seals.You', 'seals. You'),
                 ('Its your first', "It's your first"), ('beach A narrow', 'beach. A narrow'),
                 ('dark cave The air', 'dark cave. The air'), ('curse ends the doorway', 'curse ends, the doorway')]:
        result = result.replace(a, b)
    return result


def describe(i, *, visited=True, lamp=False):
    r = Reference()
    r.mem[0x8058] = i
    r.mem[0x8059] = int(visited)
    for p in ITEMS.values():
        r.mem[p] = 254
    if lamp:
        r.mem[ITEMS['lamp']] = 255
    r.start()
    return dict(title=text(r.out[0]), image=r.images[0], description=text(*r.out[1:]))


def story():
    rooms = {}
    for i in ROOMS:
        room = rooms[str(i)] = describe(i)
        room['exits'] = {string_char(BASE[p + 1]): BASE[p + 2]
                         for p in range(0x8356, 0x83ee, 4) if BASE[p] == i}
        details = room['examine'] = {}
        for cmd, pc in COMMANDS.items():
            if not cmd.startswith('EXAMINE ') or pc < 0x3000:
                continue
            r = Reference()
            r.mem[0x8058], r.mem[0x8059] = i, 1
            r.mem[0x33c:0x344] = BASE[0x285e:0x2866]
            r.run(pc)
            # Some 6510 routines keep printing even after the room check failed.
            if r.out[0] != 0x284c:
                p = r.out[0]
                # Point past the eight instruction bytes preceding the actual text.
                details[cmd[8:]] = text(0x45c0 if p == 0x45b8 else p)
    rooms['24']['lit'] = describe(24, lamp=True)['description']
    # The last line in the illuminated cave ends at 'East lies' on disk.
    # Its east exit goes to room 12, Caves Entrance.
    rooms['24']['lit'] += ' the cave entrance.'
    rooms['9']['arrival'] = describe(9, visited=False)
    objects = {}
    for name, pos in ITEMS.items():
        def response(action, location):
            r = Reference()
            r.mem[pos] = location
            r.run(COMMANDS[action + ' ' + name.upper()])
            return text(*r.out)
        objects[name.upper()] = dict(start=BASE[pos], take=response('TAKE', 9),
                                     absent=response('TAKE', 254), drop=response('DROP', 255),
                                     missing=response('DROP', 254), examine=response('EXAMINE', 255))
    messages = {
        'unknown':0x2969, 'unseen':0x284c, 'impossible':0x395a, 'blocked':0x28e6,
        'carrying':0x28fd, 'empty':0x2960, 'no_door':0x1b5e, 'no_key':0x1aee,
        'unlock':0x1b04, 'locked':0x1b2c, 'open':0x1b19, 'closed':0x1b46,
        'no_passage':0x23d4, 'dark':0x23ee, 'no_log':0x233d, 'read':0x2357,
        'no_light':0x2548, 'sputter':0x25aa, 'steady':0x257b, 'oil_found':0x517d,
        'bell':0x4aee, 'fading':0x2653,
        'turn20':0x26c0, 'turn40':0x270d, 'turn60':0x2756,
        'well_raised':0x524c, 'bucket_full':0x52b1, 'altar_open':0x4ee9,
        'rocks_broken':0x3c96, 'markings_broken':0x4c7a, 'floor_broken':0x4d71,
    }
    use = {'HANDLE': (30, 0x1e86, 0x1eb2, 0x1ecd, 0x1f15, 'MEDALLION'),
           'MEDALLION': (25, 0x1fb4, 0x1fcd, 0x1feb, 0x2044, 'HAMMER'),
           'HAMMER': (23, 0x20bc, 0x20db, 0x20f6, 0x2142, 'CRYSTAL'),
           'OIL': (8, 0x24d3, 0x2501, 0x2515, None, None),
           'CRYSTAL': (8, 0x21d3, 0x21e9, 0x2205, None, None)}
    for item, (location, wrong, need, ok, done, reveal) in use.items():
        objects[item]['use'] = dict(room=location, wrong=text(wrong), need=text(need),
                                    success=text(ok), repeat=text(done) if done else '', reveal=reveal)
    go = {}
    for command, pc in COMMANDS.items():
        if not command.startswith('GO ') or command in ('GO PASSAGE', 'GO DOOR'):
            continue
        routes = {}
        for location in ROOMS[:-1]:
            r = Reference()
            r.mem[0x8058] = location
            r.run(pc)
            if r.mem[0x8058] != location:
                routes[str(location)] = r.mem[0x8058]
            else:
                failure = text(*r.out)
        go[command] = dict(routes=routes, failure=failure)
    r = Reference()
    r.mem[0x8058] = 35
    r.run(0x7bc7)
    return dict(title=text(0x8800), cover=string(0x7ce5).upper(),
                intro=text(0x8812, 0x883b, 0x8864, 0x888d, 0x88b6, 0x88df),
                prompt=text(0x8908), rooms=rooms, objects=objects, go=go,
                messages={k:text(a) for k, a in messages.items()},
                end=dict(image=r.images[0], crystal=text(0x223f, 0x2268, 0x2291, 0x22ba),
                         bell=text(0x25d8, 0x2601, 0x262a) + '.'),
                commands=list(COMMANDS))


def string_char(value):
    return chr(value & 127).upper()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('d81', type=Path)
    parser.add_argument('destination', type=Path, help='New directory')
    args = parser.parse_args()
    disk = args.d81.read_bytes()
    if hashlib.sha256(disk).hexdigest() != 'eecdaf61e3cde8761e4f37e32bbc8e097f11e5dc0fefa85d369178b09916e89b':
        parser.error('This extractor targets the original The Lighthouse.d81 only.')
    files = dict(disk_files(disk))
    if files.pop('ADVENTURE') != PRG:
        parser.error('ADVENTURE does not match the reference version.')
    data = story()
    args.destination.mkdir(parents=True, exist_ok=False)
    (args.destination / 'ADVENTURE.prg').write_bytes(PRG)
    images = args.destination / 'images'
    images.mkdir()
    for name, content in files.items():
        if not name.endswith('.KLA') or len(content) != 10003 or content[:2] != b'\x00\x60':
            raise ValueError(name)
        (images / name).write_bytes(content)
    (args.destination / 'story.json').write_text(json.dumps(data, indent=2) + '\n', encoding='utf8')
    print(f'{len(files)} KLA, {len(COMMANDS)} commands, {len(ROOMS)-1} explorable locations')


if __name__ == '__main__':
    main()
