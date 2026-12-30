"""Experimental, opt-in OmegaTerm $87 audio for RetroBBS. Standard library + FFmpeg."""
from __future__ import annotations

import logging
import os
from pathlib import Path
import queue
import select
import shutil
import subprocess
import threading
import time
from urllib.parse import urlsplit

# Non-musical D418 transfer curves from the user's EasyFlash player.
# Technique by Pex "Mahoney" Tufvesson, player by Antonio Savona.
# Input is unsigned linear mono. Output is a *register setting*, not a DAC level.
TABLES = {
    "6581": bytes.fromhex(
        "9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9e9e9e9e9e9d9d9d9d9d9d9c9c"
        "9c9c9c9c9b9b9b9b9bdcdc9a9a9a9adb999999999999da9898989898d9baba97"
        "97979797979797d7d796969696d6d6d69595959595d5d5d594949494b5d4d4d4"
        "b4b49393f4d3d3b3b3b3929292d2d2b2b2f2f2919191d1b1f1f1125151719030"
        "00a1a2a3a4a4a541612121010142424262622222222243436363632323232344"
        "6464644545452424242465464646462525254747476767262626264848486868"
        "272727494969694a4a4a4a282828284b4b6b29292929296c6c2a2a2a2a2a2a4e"
        "4e2b2b2b2b2b2b2c2c2c2c2c2c2c2d2d2d2d2d2d2d2e2e2e2e2e2e0e2f2f2f2f"
    ),
    "8580": bytes.fromhex(
        "9f9fdfdfdfdfdf9e9e9e9e9ededededede9d9d9d9d9d9ddddddddddd9c9c9c9c"
        "9cdcdcdcdcdc9b9b9b9b9b9bdbdbdbdbdb9a9a9a9a9adadadadada9999999999"
        "99d9d9d9d9d99898989898d8d8d8d8d8d83f3f3f3f979797d7d73e3e7e7e7e3d"
        "3d7d7d7d3c3c7c7c7c3b3b7b7b7b3a3a7a7a7a39393979791818585858781717"
        "3757771616165656561515555555141414545413131353535312121252521111"
        "115151f090808080800101014141410202424242030303034343040404044444"
        "440505054545060606064646070707074747472808080848482909090949490a"
        "0a0a0a4a4a0b0b0b4b4b4b2c0c0c0c4c4c2d0d0d4d4d4d2e0e0e4e4e4e2f0f0f"
    ),
}

COMMAND = 0x87
BLOCK = 768
WINDOW = 5
RATES = {62: round(985248 / 62), 64: round(1022727 / 64),
         89: round(985248 / 89), 93: round(1022727 / 93)}
KEYS = {b'\r': (1, None), b'1': (1, '6581'), b'2': (1, '8580'),
        b'3': (0, '6581'), b'4': (0, '8580'), b'5': (0, None)}
MENU = ('RETURN  Auto SID   16 kHz', '1  6581    2  8580   16 kHz',
        '3  6581    4  8580   11 kHz', '5  Auto SID          11 kHz',
        '0  Standard 4 bit    X  Back', 'SPACE stops playback')
LOG = logging.getLogger(__name__)


def capable(conn):
    terminal = getattr(conn, 'TermString', b'')
    if isinstance(terminal, str):
        terminal = terminal.encode('ascii', 'ignore')
    return (terminal.strip() in (b'OMEGATERM 1.0 UCI', b'RTOMEGATERM 1.0 UCI')
            and getattr(conn, 'T56KVer', 0) >= 0.8
            and conn.QueryFeature(COMMAND) == 1)


def decode(source, rate, offset=0, *, local=False, seconds=None):
    """Yield unsigned PCM blocks. Only the test server may use a local file."""
    cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error']
    if local:
        source = str(Path(source).resolve(strict=True))
        cmd += ['-protocol_whitelist', 'file']
    else:
        source = os.fsdecode(source)
        if urlsplit(source).scheme.lower() not in ('http', 'https'):
            raise ValueError('Expected an HTTP(S) stream')
        cmd += ['-protocol_whitelist', 'http,https,tcp,tls,crypto,httpproxy',
                '-rw_timeout', '5000000']
    if offset and float(offset) > 0:
        cmd += ['-ss', str(float(offset))]
    cmd += ['-i', source, '-vn', '-sn', '-dn', '-ac', '1', '-ar', str(rate),
            '-af', 'highpass=f=35']
    if seconds:
        cmd += ['-t', str(float(seconds))]
    cmd += ['-f', 'u8', 'pipe:1']
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    try:
        while True:
            block = p.stdout.read(BLOCK)
            if not block:
                if p.wait(timeout=2):
                    raise RuntimeError('FFmpeg could not decode the audio')
                break
            yield block
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        p.stdout.close()


class _Source:
    """Bounded read-ahead. A slow decoder cannot prevent processing STOP."""
    def __init__(self, factory, rate):
        self.items = queue.Queue(maxsize=8)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._read, args=(factory, rate), daemon=True)
        self.thread.start()

    def _put(self, item):
        while not self.stop.is_set():
            try:
                self.items.put(item, timeout=0.1)
                return
            except queue.Full:
                pass

    def _read(self, factory, rate):
        stream = None
        try:
            stream = iter(factory(rate))
            for block in stream:
                if self.stop.is_set():
                    break
                if not 0 < len(block) <= BLOCK:
                    raise ValueError('Invalid PCM block size')
                self._put(block)
            self._put(None)
        except Exception as exc:
            self._put(exc)
        finally:
            if hasattr(stream, 'close'):
                stream.close()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=0.3)


def _send(conn, data):
    conn.Sendallbin(data)
    if not conn.connected:
        raise ConnectionError('Peer disconnected')


def _receive(conn, wait):
    sock = conn.socket
    if not select.select([sock], [], [], max(0, wait))[0]:
        return None
    data = sock.recv(1)
    if not data:
        raise ConnectionError('Peer closed the stream')
    if hasattr(conn, 'inbytes'):
        conn.inbytes += 1
    return data[0]


def _wait_for(conn, choices, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        reply = _receive(conn, deadline - time.monotonic())
        if reply in choices:
            return reply
    raise TimeoutError('No valid response from OmegaTerm')


def stream(conn, factory, fast=1, chip=None):
    """Send complete records only, under C64 flow control. Return playback info."""
    if chip is not None and chip not in TABLES:
        raise ValueError('Unknown SID profile')
    if fast not in (0, 1):
        raise ValueError('Unknown speed')
    _send(conn, bytes((255, COMMAND, fast)))
    choices = (62, 64) if fast else (89, 93)
    header = _wait_for(conn, choices + tuple(p | 0x80 for p in choices))
    rate = RATES[header & 127]
    chip = chip or ('6581' if header & 128 else '8580')
    table = TABLES[chip]
    quiet = bytes([table[128]])
    reader = _Source(factory, rate)
    outstanding, sent, cancelled, error = 0, 0, False, None
    last_progress = time.monotonic()
    tail = b''
    try:
        while True:
            # At most WINDOW complete records can be in flight, including
            # those already buffered in the TCP stack. No wall-clock pacing.
            answer = _receive(conn, 0.1 if outstanding >= WINDOW else 0)
            if answer == 255:
                cancelled = True
                break
            if answer == 1 and outstanding:
                outstanding -= 1
                last_progress = time.monotonic()
            if time.monotonic() - last_progress > 8:
                error = 'Audio timeout'
                break
            if outstanding >= WINDOW:
                continue
            try:
                raw = reader.items.get(timeout=0.035)
            except queue.Empty:
                continue
            if raw is None:
                if not sent:
                    error = 'Empty audio stream'
                break
            if isinstance(raw, Exception):
                error = 'Audio decoder error'
                break
            encoded = raw.translate(table)
            if len(encoded) != BLOCK:
                # A final partial record is followed by silence. Reserve its
                # last byte for EOF. Preserve even a 767-byte last fragment.
                tail = encoded
                sent += len(raw)
                break
            _send(conn, encoded)
            sent += BLOCK
            outstanding += 1
            last_progress = time.monotonic()

        # FF is never an entry in either calibration curve. The terminal
        # only tests byte 767, and drains in-flight records even on SPACE.
        _send(conn, tail.ljust(BLOCK - 1, quiet) + b'\xff\xfe')
        _wait_for(conn, (0,), timeout=9)
    finally:
        reader.close()
    return chip, rate, sent, cancelled, error


def offer(conn, source, offset=0):
    """True if consumed here. False keeps the existing BBS path untouched."""
    if not isinstance(source, (str, bytes)) or not shutil.which('ffmpeg'):
        return False
    if not os.fsdecode(source).lower().startswith(('http://', 'https://')):
        return False
    if not capable(conn):
        return False
    conn.SendTML('<BR><YELLOW>OmegaTerm SID<BR><WHITE>' + '<BR>'.join(MENU) + '<BR>')
    key = conn.ReceiveKey(b'\r012345xX')
    if key == b'0':
        return False
    if key not in KEYS or not conn.connected:
        return True
    fast, chip = KEYS[key]
    try:
        model, hz, count, cancelled, error = stream(
            conn, lambda rate: decode(source, rate, offset), fast, chip)
    except (OSError, ValueError):
        # Ambiguous binary state. Never inject text into a partial record.
        LOG.warning('OmegaTerm SID connection interrupted')
        conn.connected = False
        return True
    LOG.info('OmegaTerm SID %s %d Hz, %d samples, cancel=%s', model, hz, count, cancelled)
    if error:
        conn.SendTML('<BR><YELLOW>' + error + '. Try 0.<BR><PAUSE n=2>')
    return True
