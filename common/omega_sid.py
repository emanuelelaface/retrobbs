"""Automatic OmegaTerm $87 audio for RetroBBS. Standard library + FFmpeg."""
from __future__ import annotations

import logging
import os
import queue
import select
import shutil
import subprocess
import threading
import sys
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
COMMAND_HIGH = 0x88
BLOCK = 768
WINDOW = 5
RATES = {62: round(985248 / 62), 64: round(1022727 / 64),
         45: round(985248 / 45), 46: round(1022727 / 46)}
LOG = logging.getLogger(__name__)
LABEL = 'Mahoney 16 kHz'


def enabled(conn):
    return getattr(conn, 'omega_sid_hz', 0) in (16000, 22000)


def label(conn):
    return 'Mahoney 22 kHz' if getattr(conn, 'omega_sid_hz', 0) == 22000 else LABEL


def negotiate(conn):
    """Run on this connection only. Preserve the native $83 audio parameters."""
    conn.omega_sid_hz = 0
    terminal = getattr(conn, 'TermString', b'')
    if isinstance(terminal, str):
        terminal = terminal.encode('ascii', 'ignore')
    if not isinstance(terminal, (bytes, bytearray)):
        return False
    name = bytes(terminal).strip(b' \0').upper().split()
    if not name or name[0] not in (b'OMEGATERM', b'RTOMEGATERM'):
        return False
    if len(name) < 3 or name[-1] != b'UCI':
        result = 'client senza identificativo UCI'
    elif getattr(conn, 'T56KVer', 0) < 0.8:
        result = 'versione Turbo56K precedente a 0.8'
    elif not shutil.which('ffmpeg'):
        result = 'FFmpeg non trovato nel PATH del server'
    else:
        try:
            response = conn.QueryFeature(COMMAND)
        except (OSError, EOFError, IndexError, ValueError):
            response = None
        if response == 1:
            conn.omega_sid_hz = 16000
            result = 'CMD87=01'
            # The legacy profile is always retained. Only advertise 22 kHz
            # after an independent capability query, not based on the name.
            if os.environ.get('OMEGA_SID_MAX_HZ', '').strip() != '16000':
                try:
                    high = conn.QueryFeature(COMMAND_HIGH)
                except (OSError, EOFError, IndexError, ValueError):
                    high = None
                if high == 1:
                    conn.omega_sid_hz = 22000
                    result += ', CMD88=01'
        elif isinstance(response,int):
            result = f'CMD87={response:02X}'
        else:
            result = 'nessuna risposta a CMD87'
    # Do not log stream addresses, credentials or user input.
    selected = label(conn) if enabled(conn) else 'PCM standard'
    print(f'[SID04] {os.path.basename(sys.argv[0])} | {result} | {selected}', flush=True)
    return enabled(conn)


def decode(source, rate, offset=0):
    """Yield unsigned PCM blocks."""
    cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error']
    source = os.fsdecode(source)
    if urlsplit(source).scheme.lower() not in ('http', 'https'):
        raise ValueError('Expected an HTTP(S) stream')
    cmd += ['-protocol_whitelist', 'http,https,tcp,tls,crypto,httpproxy',
            '-rw_timeout', '5000000']
    if offset and float(offset) > 0:
        cmd += ['-ss', str(float(offset))]
    cmd += ['-i', source, '-vn', '-sn', '-dn', '-ac', '1', '-ar', str(rate),
            '-af', 'highpass=f=35']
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


def stream(conn, factory):
    """Use the negotiated profile; resample to the actual PAL/NTSC clock."""
    high = getattr(conn, 'omega_sid_hz', 0) == 22000
    command, mode = (COMMAND_HIGH, 2) if high else (COMMAND, 1)
    _send(conn, bytes((255, command, mode)))
    periods = (45, 46, 173, 174) if high else (62, 64, 190, 192)
    header = _wait_for(conn, periods)
    window = 8 if high else WINDOW
    rate = RATES[header & 127]
    chip = '6581' if header & 128 else '8580'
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
            answer = _receive(conn, 0.1 if outstanding >= window else 0)
            if answer == 255:
                cancelled = True
                break
            if answer == 1 and outstanding:
                outstanding -= 1
                last_progress = time.monotonic()
            if time.monotonic() - last_progress > 8:
                error = 'Audio timeout'
                break
            if outstanding >= window:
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
    """Existing WebAudio and Podcast hooks. No input or repeated feature query."""
    if not enabled(conn) or not isinstance(source, (str, bytes)):
        return False
    if not os.fsdecode(source).lower().startswith(('http://', 'https://')):
        return False
    if not conn.connected:
        return True
    try:
        model, hz, count, cancelled, error = stream(
            conn, lambda rate: decode(source, rate, offset))
    except (OSError, ValueError):
        # Never resend the same track as $83 in the middle of a binary record.
        LOG.warning('OmegaTerm SID connection interrupted')
        conn.connected = False
        return True
    LOG.info('OmegaTerm SID %s %d Hz, %d samples, cancel=%s', model, hz, count, cancelled)
    if error:
        conn.SendTML('<BR><YELLOW>' + error + '.<BR><PAUSE n=2>')
    return True
