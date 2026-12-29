"""Small instruction-level 6510 for this exact PRG. Native acceleration is optional."""
import ctypes as ct
from functools import lru_cache
import os
from pathlib import Path
import sys


class MachineError(RuntimeError):
    pass


class Core(ct.Structure):
    _fields_ = [('ram', ct.c_ubyte*65536), ('io', ct.c_ubyte*4096),
                ('stop', ct.c_ubyte*65536), ('ticks', ct.c_uint32), ('pc', ct.c_uint16),
                *((n, ct.c_uint8) for n in 'axyps')]


LIBNAME = 'pawn6510' + ('.dll' if os.name == 'nt' else (
    '.dylib' if sys.platform == 'darwin' else '.so'))


@lru_cache(maxsize=1)
def native():
    if os.environ.get('PAWN_PYTHON') != '1':
        path = Path(__file__).resolve().with_name(LIBNAME)
        if path.is_file():
            try:
                f = ct.CDLL(str(path)).execute
                f.argtypes = [ct.POINTER(Core), ct.c_uint32]
                f.restype = ct.c_int
                return f
            except (OSError, AttributeError):
                pass
    return None


class Machine:
    def __init__(self, state=None, python=False):
        self.mem = bytearray(ct.sizeof(Core)) if state is None else bytearray(state)
        self.cpu = Core.from_buffer(self.mem)
        self.ram = memoryview(self.mem)[:65536]
        self.io = memoryview(self.mem)[65536:69632]
        self.stop = memoryview(self.mem)[69632:135168]
        self.impl = None if python else native()

    def run(self, limit):
        if self.impl is not None:
            return self.impl(ct.byref(self.cpu), limit)
        return interpret(self, limit)

    def back(self):
        c = self.cpu
        c.s += 1
        lo = self.ram[256+c.s]
        c.s += 1
        c.pc = 1 + lo + 256*self.ram[256+c.s]

    def acc(self, value):
        self.cpu.a = value
        self.cpu.p = (self.cpu.p & 125) | NZ[value]


# Mnemonic and addressing mode for each opcode, including the loader's DCP.
TABLE = """
BRK ORAi - - - ORAz ASLz - PHP ORA# ASLa - - ORAw ASLw -
BPLr ORAj - - - ORAx ASLx - CLC ORAY - - - ORAX ASLX -
JSRw ANDi - - BITz ANDz ROLz - PLP AND# ROLa - BITw ANDw ROLw -
BMIr ANDj - - - ANDx ROLx - SEC ANDY - - - ANDX ROLX -
RTI EORi - - - EORz LSRz - PHA EOR# LSRa - JMPw EORw LSRw -
BVCr EORj - - - EORx LSRx - CLI EORY - - - EORX LSRX -
RTS ADCi - - - ADCz RORz - PLA ADC# RORa - JMPp ADCw RORw -
BVSr ADCj - - - ADCx RORx - SEI ADCY - - - ADCX RORX -
- STAi - - STYz STAz STXz - DEY - TXA - STYw STAw STXw -
BCCr STAj - - STYx STAx STXy - TYA STAY TXS - - STAX - -
LDY# LDAi LDX# - LDYz LDAz LDXz - TAY LDA# TAX - LDYw LDAw LDXw -
BCSr LDAj - - LDYx LDAx LDXy - CLV LDAY TSX - LDYX LDAX LDXY -
CPY# CMPi - DCPi CPYz CMPz DECz - INY CMP# DEX - CPYw CMPw DECw -
BNEr CMPj - - - CMPx DECx - CLD CMPY - - - CMPX DECX -
CPX# SBCi - - CPXz SBCz INCz - INX SBC# NOP - CPXw SBCw INCw -
BEQr SBCj - - - SBCx INCx - SED SBCY - - - SBCX INCX -
""".split()
OPS = [(t[:3], t[3:]) for t in TABLE]
NZ = [2 if not k else k & 128 for k in range(256)]
FLAGS = dict(C=1, I=4, D=8, V=64)
BRANCH = dict(BEQ=(2,2), BNE=(2,0), BMI=(128,128), BPL=(128,0),
              BCC=(1,0), BCS=(1,1), BVS=(64,64), BVC=(64,0))


def interpret(m, limit):
    """Portable implementation. Executed guest bytes can only access guest memory."""
    c, r, io, stop = m.cpu, m.ram, m.io, m.stop
    a, x, y, p, s, pc = c.a, c.x, c.y, c.p, c.s, c.pc
    ticks = c.ticks
    result = 0
    for _ in range(limit):
        if stop[pc]:
            result = 1
            break
        if pc >= 0xe000 and r[1] & 2:
            result = 2
            break
        ticks += 1
        op, mode = OPS[r[pc]]
        pc = (pc+1) & 65535
        if mode == 'r':
            mask, want = BRANCH[op]
            d = r[pc]
            pc = (pc+1 + ((d if d < 128 else d-256) if p & mask == want else 0)) & 65535
            continue
        if not mode:
            if op == 'RTS' or op == 'RTI':
                if op == 'RTI':
                    s = (s+1) & 255
                    p = r[s+256]
                pc = (r[256+((s+1)&255)] + 256*r[256+((s+2)&255)] + (op == 'RTS')) & 65535
                s = (s+2) & 255
                continue
            if op == 'PHA' or op == 'PHP':
                r[256+s] = a if op == 'PHA' else p | 48
                s = (s-1) & 255
                continue
            if op == 'PLA' or op == 'PLP':
                s = (s+1) & 255
                if op == 'PLP':
                    p = (r[256+s] | 32) & 239
                    continue
                a = b = r[256+s]
            elif op == 'TXA': a = b = x
            elif op == 'TYA': a = b = y
            elif op == 'TAX': x = b = a
            elif op == 'TAY': y = b = a
            elif op == 'TSX': x = b = s
            elif op == 'TXS':
                s = x
                continue
            elif op == 'INY': y = b = (y+1) & 255
            elif op == 'INX': x = b = (x+1) & 255
            elif op == 'DEY': y = b = (y-1) & 255
            elif op == 'DEX': x = b = (x-1) & 255
            elif op.startswith('CL'):
                p &= ~FLAGS[op[-1]]
                continue
            elif op.startswith('SE'):
                p |= FLAGS[op[-1]]
                continue
            elif op == 'NOP':
                continue
            else:
                result, pc = 3, (pc-1)&65535
                break
            p = (p&125) | NZ[b]
            continue
        if mode == 'a':
            b = a
        else:
            t = r[pc]
            pc = (pc+1) & 65535
            if mode == '#':
                b = t
            else:
                if mode in 'wXYp':
                    t += r[pc] << 8
                    pc = (pc+1) & 65535
                    if mode == 'X': t = (t+x)&65535
                    elif mode == 'Y': t = (t+y)&65535
                    elif mode == 'p': t = r[t] + 256*r[(t&65280) | ((t+1)&255)]
                    if op == 'JMP':
                        pc = t
                        continue
                    if op == 'JSR':
                        r[256+s] = ((pc-1)>>8)&255
                        r[256+((s-1)&255)] = (pc-1)&255
                        s, pc = (s-2)&255, t
                        continue
                elif mode == 'x': t = (t+x)&255
                elif mode == 'y': t = (t+y)&255
                elif mode in 'ij':
                    if mode == 'i': t = (t+x)&255
                    t = r[t] + 256*r[(t+1)&255]
                    if mode == 'j': t = (t+y)&65535
                bank = r
                if 0xd000 <= t < 0xe000 and r[1]&4 and r[1]&3:
                    t -= 0xd000
                    bank = io
                    if t == 17: b = (io[17]&127) | ((((ticks//16)%312)>>1)&128)
                    elif t == 18: b = ((ticks//16)%312)&255
                    elif t == 0xc01: b = 255
                    elif t == 0x41b: b = ticks&255
                    else: b = io[t]
                else:
                    b = r[t]
                if op == 'STA':
                    bank[t] = a
                    continue
                if op == 'STX':
                    bank[t] = x
                    continue
                if op == 'STY':
                    bank[t] = y
                    continue
        if op == 'LDA': a = b
        elif op == 'LDX': x = b
        elif op == 'LDY': y = b
        elif op == 'EOR': a = b = a^b
        elif op == 'AND': a = b = a&b
        elif op == 'ORA': a = b = a|b
        elif op == 'BIT':
            p = (p&61) | (b&192) | (0 if a&b else 2)
            continue
        elif op in ('CMP','CPX','CPY','DCP'):
            if op == 'DCP': bank[t] = b = (b-1)&255
            k = (x if op == 'CPX' else y if op == 'CPY' else a) - b
            p = (p&124) | (k >= 0) | NZ[k&255]
            continue
        elif op in ('ADC','SBC'):
            carry = p&1
            if op == 'ADC':
                k = a+b+carry
                if p&8:
                    if (a&15)+(b&15)+carry > 9: k += 6
                    if k >= 160: k += 96
                ov = ~(a^b)&(a^k)&128
                carryout = k>255
            else:
                k = a-b-1+carry
                ov = (a^b)&(a^k)&128
                if p&8:
                    if (a&15)-(b&15)-1+carry < 0: k -= 6
                    if k < 0: k -= 96
                carryout = k>=0
            p = (p&190) | (ov>>1) | carryout
            a = b = k&255
        else:
            if op == 'INC': b = (b+1)&255
            elif op == 'DEC': b = (b-1)&255
            elif op in ('ASL','ROL'):
                p, b = (p&254)|(b>>7), ((b<<1)&255) | ((p&1) if op=='ROL' else 0)
            else:
                p, b = (p&254)|(b&1), (b>>1) | ((p&1)<<7 if op=='ROR' else 0)
            if mode == 'a': a = b
            else: bank[t] = b
        p = (p&125) | NZ[b]
    c.a,c.x,c.y,c.p,c.s,c.pc,c.ticks = a,x,y,p,s,pc,ticks
    return result
