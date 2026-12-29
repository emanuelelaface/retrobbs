"""Two-pass assembler for the subset used in The Lighthouse.

Labels, $hex, low/high bytes, a constant offset and 6502 addressing modes.
No external packages, no input PRG and no evaluation of Python expressions.
"""
import argparse
import hashlib
from pathlib import Path
import re

TABLE = """BRK ORAi - - - ORAz ASLz - PHP ORA# ASLa - - ORAw ASLw -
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
CPY# CMPi - - CPYz CMPz DECz - INY CMP# DEX - CPYw CMPw DECw -
BNEr CMPj - - - CMPx DECx - CLD CMPY - - - CMPX DECX -
CPX# SBCi - - CPXz SBCz INCz - INX SBC# NOP - CPXw SBCw INCw -
BEQr SBCj - - - SBCx INCx - SED SBCY - - - SBCX INCX -""".split()
OP = {name: code for code, name in enumerate(TABLE) if name != '-'}
ORIGINAL = '14d48154f3beaa2d73761f1ee7e7bcec38f71f7228be4d7f6979c9d16119811f'


def petscii(chars):
    if chars[:1] != '"' or chars[-1:] != '"':
        raise ValueError('Expected a string in double quotes')
    for ch in chars[1:-1]:
        if 'A' <= ch <= 'Z':
            yield ord(ch) + 128
        elif 'a' <= ch <= 'z':
            yield ord(ch) - 32
        elif 32 <= ord(ch) <= 64 or 91 <= ord(ch) <= 95:
            yield ord(ch)
        else:
            raise ValueError('Unsupported PETSCII character ' + repr(ch))


def operand(mnemonic, arg):
    if not arg:
        return '', ''
    if arg == 'A':
        return 'a', ''
    if mnemonic + 'r' in OP:
        return 'r', arg
    if arg[0] == '#':
        return '#', arg[1:]
    if arg.startswith('('):
        if arg.endswith('),Y'):
            return 'j', arg[1:-3]
        if arg.endswith(',X)'):
            return 'i', arg[1:-3]
        return 'p', arg[1:-1]
    base, _, index = arg.partition(',')
    zp = bool(re.fullmatch(r'\$[0-9a-fA-F]{1,2}', base))
    return (index.lower() if zp else index) or ('z' if zp else 'w'), base


def assemble(source):
    symbols = {}
    for emit in (False, True):
        start = None
        pc = 0
        data = bytearray()

        def value(expr):
            expr = expr.strip()
            prefix = expr[0] if expr[0] in '<>' else ''
            raw, _, offset = expr[len(prefix):].partition('+')
            if raw.startswith('$'):
                n = int(raw[1:], 16)
            elif raw.isdecimal():
                n = int(raw)
            else:
                n = symbols[raw] if emit else 0
            n += int(offset or '0')
            return n & 255 if prefix == '<' else n >> 8 if prefix == '>' else n

        for num, rawline in enumerate(source.splitlines(), 1):
            try:
                line = rawline.strip()
                if not line.startswith('!pet '):
                    line = line.partition(';')[0].strip()
                if not line:
                    continue
                if line.endswith(':') or ('=' in line and not line.startswith('!pet ')):
                    if line.endswith(':'):
                        label, address = line[:-1], pc
                    else:
                        label, expression = line.split('=', 1)
                        label, address = label.strip(), value(expression)
                    if label == '*':
                        if start is not None:
                            raise ValueError('Multiple origins')
                        start = pc = address
                    elif emit:
                        if symbols[label] != address:
                            raise ValueError('Passes disagree')
                    elif label in symbols:
                        raise ValueError('Duplicate symbol ' + label)
                    else:
                        symbols[label] = address
                    continue
                cmd, _, arg = line.partition(' ')
                arg = arg.strip()
                if cmd == '!pet':
                    data.extend(petscii(arg))
                elif cmd == '!fill':
                    count, fill = arg.split(',')
                    data.extend(bytes([value(fill)]) * value(count))
                elif cmd in ('!byte', '!word'):
                    for expr in arg.split(','):
                        data.extend(value(expr).to_bytes(1 if cmd == '!byte' else 2, 'little'))
                else:
                    mode, arg = operand(cmd, arg)
                    data.append(OP[cmd + mode])
                    if arg:
                        n = value(arg)
                        if mode == 'r':
                            rel = n - (pc + 2)
                            if emit and not -128 <= rel <= 127:
                                raise ValueError('Relative branch out of range')
                            n = rel & 255
                        data.extend(n.to_bytes(2 if mode in 'wXYp' else 1, 'little'))
                pc = start + len(data)
                if pc > 65536:
                    raise ValueError('Address exceeds 64 KiB')
            except (ValueError, KeyError, TypeError, IndexError, OverflowError) as err:
                raise ValueError(f'Line {num}, {rawline!r} ({err})') from err
    return start.to_bytes(2, 'little') + data


def main():
    parser = argparse.ArgumentParser(description='Riassembla il sorgente 6510 recuperato.')
    parser.add_argument('source', nargs='?', default=Path(__file__).with_name('ADVENTURE.asm'), type=Path)
    parser.add_argument('-o', '--output', type=Path, help='Nuovo file PRG da scrivere')
    args = parser.parse_args()
    data = assemble(args.source.read_text(encoding='utf8'))
    digest = hashlib.sha256(data).hexdigest()
    print(len(data), 'byte', digest)
    print('PRG identico al disco.' if digest == ORIGINAL else 'PRG diverso dal disco.')
    if args.output:
        with args.output.open('xb') as f:
            f.write(data)
        print(args.output)


if __name__ == '__main__':
    main()
