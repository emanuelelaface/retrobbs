"""Run inside the installed RetroBBS folder, with its normal Python environment.

No server is opened. Capture the real Connection, parser, Turbo56K and PET64
byte stream on a simulated socket and compare its three planes with the KLA.
"""
import os
from pathlib import Path
import sys

ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else '.').resolve()
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

from common import turbo56k
from common.classes import BBS
from common.connection import Connection
from encoders import ascii, petscii
from plugins import lighthouse
from plugins.lighthouse import terminal


class Wire:
    def __init__(self, keys):
        self.keys = bytearray(keys)
        self.sent = []

    def recv(self, count):
        assert count == 1
        return bytes([self.keys.pop(0)]) if self.keys else b''

    def sendall(self, packet):
        self.sent.append(packet)

    def close(self):
        pass


def check_stream(stream, filename):
    data = (terminal.HERE / 'images' / filename).read_bytes()
    expected = (b'\x00\xff\x81\x10\x82\x40\x1f' + data[2:8002]
                + b'\x81\x00\x82\xe8\x03' + data[8002:9002]
                + b'\x81\x20\x82\xe8\x03' + data[9002:10002]
                + b'\x92\x00\x00' + data[-1:] + b'\xfe')
    assert stream == expected, filename


def main():
    board = BBS('Offline', '', 0)
    board.encoders = {enc.name:enc for enc in ascii._Register() + petscii._Register()}
    wire = Wire(b'   N\r TAKE KEY\rINVENTORY\rS\r IMAGE\r EXIT\r')
    c = Connection(wire, 'offline', board, 1)
    # This version uses the built-in capability matrix and never queries a peer.
    c.SetMode(b'PET64', 0.5)
    lighthouse.plugFunction(c)
    assert c.connected and not wire.keys
    frames = [i for i, packet in enumerate(wire.sent) if len(packet) >= 10000]
    assert len(frames) == 5
    for i, filename in zip(frames, ('00.KLA', '06A.KLA', '01.KLA', '06B.KLA', '06B.KLA')):
        check_stream(wire.sent[i], filename)
        assert b''.join(wire.sent[i+1:i+5]).startswith(b'\x00\x00\xff\xb3\x8d\x00\xfe')
    post = b''.join(wire.sent[frames[-1]+1:])
    assert b'\xff\xb3\0\0\xfe' in post and b'\xff\xb2\x01\xfe' in post
    assert b'yOU TAKE THE KEY.' in b''.join(wire.sent)
    wire.sent.clear()
    session = terminal.Session(c)
    files = sorted((terminal.HERE / 'images').glob('*.KLA'))
    for f in files:
        wire.keys.extend(b' ')
        session.picture(f.name)
        packet, = (b for b in wire.sent if len(b) >= 10000)
        check_stream(packet, f.name)
        wire.sent.clear()
    assert len(files) == 26
    print('OK  PET64 / TML / Turbo56K, 26 Koala, split 13, comandi e uscita')


if __name__ == '__main__':
    main()
