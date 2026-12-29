"""Small offline reference for the 6510 routines of this exact ADVENTURE.prg.

Run only for extraction and regression tests. No C64 ROM, disk I/O, network
or external CPU library. The display, LOAD and keyboard are replaced by events.
"""
from pathlib import Path
from hashlib import sha256

PRG = Path(__file__).with_name("ADVENTURE.prg").read_bytes()
if sha256(PRG).hexdigest() != '14d48154f3beaa2d73761f1ee7e7bcec38f71f7228be4d7f6979c9d16119811f':
    raise ValueError("This reference is for the attached ADVENTURE binary only")
BASE = bytearray(65536)
BASE[0x801:0x8a02] = PRG[2:]


def word(i, ram=BASE):
    return ram[i] + 256 * ram[i + 1]


def decode(b):
    if 193 <= b <= 218:
        return chr(b - 128)
    if 65 <= b <= 90:
        return chr(b + 32)
    return chr(b)


def string(i):
    return ''.join(map(decode, BASE[i:BASE.index(0, i)]))


def clean(line):
    return ' '.join(line.replace('\x12', '').replace('\x92', '').split())


COMMANDS = {string(word(i)): word(i + 2) for i in range(0x8075, 0x82b1, 4)}
ROOMS = [i for i in range(35) if word(0x8310 + 2*i) != 0x12fb]
ITEMS = {string(word(i + 2)): word(i) for i in range(0x82f0, 0x8310, 4)}


class Reference:
    """Subset actually reached by the game's logic. Relies on fixed addresses."""
    def __init__(self):
        self.mem = BASE.copy()
        self.out = []
        self.images = []

    def step(self, command):
        self.out.clear()
        self.images.clear()
        data = bytes(ord(c) + (128 if c.isalpha() else 0) for c in command.upper()) + b'\0'
        self.mem[0x33c:0x33c + len(data)] = data
        self.run(0x09a1)
        self.run(0x7fdf)

    def start(self):
        self.run(0x7cab)
        self.run(0x12e0)

    def run(self, pc):
        m = self.mem
        a = x = y = val = carry = 0
        stack, ret = [], []
        for _ in range(20000):
            # External I/O and raster/positioning routines. Preserve logical registers.
            if pc in (0xab1e, 0xffd2, 0xfff0, 0x10de, 0x10ea, 0x10f1, 0x106e,
                      0x7ef8, 0x7cd5, 0x7ab2, 0xffbd, 0x7cab):
                if pc == 0xab1e:
                    self.out.append(a + 256*y)
                elif pc == 0xffbd:
                    self.images.append(string(x + 256*y).upper())
                elif pc == 0x7cab:
                    self.run(0x7bc7)
                elif pc == 0x7cd5:
                    self.images.append('IMAGE')
                if not ret:
                    return
                pc = ret.pop()
                continue
            if pc == 0xa659:  # BASIC warm start
                return
            op, lo, addr = m[pc], m[pc+1], word(pc+1, m)
            pc += 1
            if op == 0x60:
                if not ret:
                    return
                pc = ret.pop()
            elif op == 0x20:
                ret.append(pc + 2)
                pc = addr
            elif op == 0x4c:
                pc = addr
            elif op == 0x6c:
                pc = word(addr, m)
            elif op in (0xd0, 0xf0, 0x90, 0xb0, 0x30, 0x10):
                take = {0xd0: val != 0, 0xf0: val == 0, 0x90: not carry,
                        0xb0: carry, 0x30: val & 128, 0x10: val < 128}[op]
                pc += 1 + (lo - (256 if lo >= 128 else 0) if take else 0)
            elif op in (0xa9, 0xa2, 0xa0, 0xa5, 0xa4, 0xa6, 0xad, 0xae, 0xac,
                        0xbd, 0xb9, 0xb1, 0xc9, 0xe0, 0xc0, 0xc5, 0xcd, 0xd1,
                        0xd9, 0x05, 0x69, 0xe9):
                pc += 1
                if op in (0xa5, 0xa4, 0xa6, 0xc5, 0x05):
                    arg = m[lo]
                elif op in (0xad, 0xae, 0xac, 0xbd, 0xb9, 0xcd, 0xd9):
                    pc += 1
                    arg = m[addr + (x if op == 0xbd else y if op in (0xb9, 0xd9) else 0)]
                elif op in (0xb1, 0xd1):
                    arg = m[word(lo, m) + y]
                else:
                    arg = lo
                if op in (0xc9, 0xe0, 0xc0, 0xc5, 0xcd, 0xd1, 0xd9):
                    left = x if op == 0xe0 else y if op == 0xc0 else a
                    carry, val = left >= arg, (left - arg) & 255
                elif op in (0xa2, 0xa6, 0xae):
                    x = val = arg
                elif op in (0xa0, 0xa4, 0xac):
                    y = val = arg
                elif op == 0x05:
                    a = val = a | arg
                elif op in (0x69, 0xe9):
                    total = a + carry + (arg if op == 0x69 else 255 - arg)
                    carry, a = total > 255, total & 255
                    val = a
                else:
                    a = val = arg
            elif op in (0x85, 0x86, 0x84, 0x8d, 0x8e, 0x8c):
                m[lo if op < 0x88 else addr] = a if op & 7 == 5 else x if op & 7 == 6 else y
                pc += 1 if op < 0x88 else 2
            elif op in (0xe6, 0xee):
                target = addr if op == 0xee else lo
                m[target] = val = (m[target] + 1) & 255
                pc += 2 if op == 0xee else 1
            elif op == 0xe8:
                x = val = (x + 1) & 255
            elif op == 0xc8:
                y = val = (y + 1) & 255
            elif op == 0x0a:
                carry, a = a >= 128, (a * 2) & 255
                val = a
            elif op in (0x18, 0x38):
                carry = int(op == 0x38)
            elif op == 0xaa:
                x = val = a
            elif op == 0x8a:
                a = val = x
            elif op == 0x98:
                a = val = y
            elif op == 0xa8:
                y = val = a
            elif op == 0x48:
                stack.append(a)
            elif op == 0x68:
                a = val = stack.pop()
            else:
                raise ValueError(f'Unexpected opcode ${op:02x} at ${pc-1:04x}')
        raise RuntimeError(f'Instruction budget exhausted at ${pc:04x}')
