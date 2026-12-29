"""Read-only resources of the C64 2.3 release supplied with this port."""
from functools import lru_cache
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIGESTS = (
    "2401bdd320c1c90a6f428ff2bf4b130fc5fb553124b6fbb4145b38336388324e",
    "bc2109f3471b2ee9c455f644a1e9d33f98556ac82a06aa1d20ba832a6dcead3f",
    "50ee25081560ef7a746130e3b028e7815c8cbdeb7e1d10224d4603bc4244f961",
)
WIDTHS = (21,) * 17 + (19,) * 7 + (18,) * 6 + (17,) * 5


def validated(disk, number):
    if hashlib.sha256(disk).hexdigest() != DIGESTS[number]:
        raise ValueError(f'PAWN{number}.D64 non corrisponde alla versione C64 prevista.')
    return disk


def offset(track, sector):
    if not 1 <= track <= 35 or not 0 <= sector < WIDTHS[track-1]:
        raise ValueError('Invalid D64 sector')
    return (sum(WIDTHS[:track-1]) + sector) * 256


def prg(disk, track, sector):
    data = bytearray()
    seen = set()
    while track:
        i = offset(track, sector)
        if i in seen:
            raise ValueError('Loop in PRG chain')
        seen.add(i)
        track, sector = disk[i:i+2]
        data.extend(disk[i+2:i+(256 if track else sector+1)])
    return bytes(data)


class Disks:
    def __init__(self, a, b):
        self.sides = (validated(a, 0), validated(b, 1))
        self.program = prg(a, 33, 0)
        self.catalog = tuple(tuple(a[i:i+4]) for i in range(512, 656, 4))
        if self.catalog != tuple(tuple(b[i:i+4]) for i in range(512, 656, 4)):
            raise ValueError('Catalogues differ')

    def sector(self, entry, number):
        tr, se, total, side = self.catalog[entry]
        if not 0 <= number < total:
            raise ValueError(f'Unexpected sector {entry}/{number}')
        pos = offset(tr, se) + number*256
        if tr < 18 and pos >= offset(18, 0):
            pos += WIDTHS[17]*256
        data = self.sides[int(side == 2)][pos:pos+256]
        if len(data) != 256:
            raise ValueError('Short D64 sector')
        return data

    def resource(self, entry):
        return b''.join(self.sector(entry, j) for j in range(self.catalog[entry][2]))

    def page(self, group, index):
        # The drive addresses pages relative to a base. The 6510 pager also
        # requests indices past the nominal end (e.g. 1/168 for TAKE NOTE).
        # Groups 1..3 are contiguous and present on both disks.
        if group in (1, 2, 3):
            while index >= self.catalog[group][2] and group < 4:
                index -= self.catalog[group][2]
                group += 1
        return self.sector(group, index)


@lru_cache(maxsize=1)
def disks():
    return Disks(*((HERE / 'data' / f'PAWN{i}.D64').read_bytes() for i in (0, 1)))
