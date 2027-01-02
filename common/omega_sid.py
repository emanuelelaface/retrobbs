"""Mahoney audio for OmegaTerm: the whole $D418 register of the SID as a DAC.
Standard library + FFmpeg."""
from __future__ import annotations

from array import array
import logging
import os
import queue
import select
import shutil
import subprocess
import threading
import sys
import time
from typing import NamedTuple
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

# The web terminal has no SID to go through.
TABLES['linear'] = bytes(range(256))

PAL, NTSC = 985248, 1022727     # CPU clocks


class Profile(NamedTuple):
    """A way to play of OmegaTerm. See docs/turbo56k.md in its repository."""
    hz: int             # nominal, as in conn.omega_sid_hz
    command: int
    mode: int           # parameter of the command
    answers: dict       # answer of the terminal: chip and sample rate
    record: int         # samples in a record
    window: int         # most records on their way, or waiting in the terminal
    credit: int         # records released by each answer
    end: int            # the last byte of the last record
    shape: tuple        # noise shaping, see Encoder
    treble: float       # makes up for the treble a C64 loses, see decode


def _answers(pal, ntsc, old=128):
    return {answer | flag: (chip, round(clock / cycles))
            for clock, (answer, cycles) in ((PAL, pal), (NTSC, ntsc))
            for flag, chip in ((0, '8580'), (old, '6581'))}


# $87 follows an interrupt. In $89 the CPU counts the cycles, so the rhythm is
# exact. $88 was a faster $87: only the versions before $89 have it, and a C64
# plays some of its samples late.
PROFILES = (
    Profile(31000, 0x89, 0, {**_answers((0x60, 32), (0x61, 32)), 0x62: ('linear', 32000)},
            512, 24, 4, 0xf0, (-0.5, 0.5), 0.14),
    Profile(22000, 0x88, 2, _answers((45, 45), (46, 46)), 768, 8, 1, 0xff, (0, 0), 0.11),
    Profile(16000, 0x87, 1, _answers((62, 62), (64, 64)), 768, 5, 1, 0xff, (0, 0), 0.09),
)
EMPTY = 119             # answer of $89 when it has nothing left to play
READ_AHEAD = 4          # seconds of sound ready to be sent
LOG = logging.getLogger(__name__)


def profile(conn):
    hz = getattr(conn, 'omega_sid_hz', 0)
    return next((p for p in PROFILES if p.hz == hz), None)


def enabled(conn):
    return profile(conn) is not None


def label(conn):
    return f'Mahoney {getattr(conn, "omega_sid_hz", 0) // 1000} kHz'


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

    def query(command):
        try:
            return conn.QueryFeature(command)
        except (OSError, EOFError, IndexError, ValueError):
            return None

    if len(name) < 3 or name[-1] != b'UCI':
        result = 'client without UCI identifier'
    elif getattr(conn, 'T56KVer', 0) < 0.8:
        result = 'Turbo56K version below 0.8'
    elif not shutil.which('ffmpeg'):
        result = 'FFmpeg not found in the server PATH'
    else:
        # All of them have $87. The others are better, unless the server has
        # a limit.
        limit = os.environ.get('OMEGA_SID_MAX_HZ', '').strip()
        limit = int(limit) if limit.isdigit() else PROFILES[0].hz
        response = query(0x87)
        if response == 1:
            result = 'CMD87=01'
            for p in PROFILES:
                if p.command == 0x87 or p.hz <= limit and query(p.command) == 1:
                    conn.omega_sid_hz = p.hz
                    if p.command != 0x87:
                        result += f', CMD{p.command:02X}=01'
                    break
        elif isinstance(response, int):
            result = f'CMD87={response:02X}'
        else:
            result = 'no reply to CMD87'
    # Do not log stream addresses, credentials or user input.
    selected = label(conn) if enabled(conn) else 'standard PCM'
    print(f'[SID05] {os.path.basename(sys.argv[0])} | {result} | {selected}', flush=True)
    return enabled(conn)


def decode(source, rate, offset=0):
    """Yield signed 16-bit mono PCM, already prepared for some 6 bits:
    the volume follows the music, or the quiet parts would drown in noise, and
    the treble is raised by what the steps of the DAC and the output filter of
    the C64 take away."""
    treble = next((p.treble for p in PROFILES for chip, r in p.answers.values()
                   if r == rate and chip != 'linear'), 0)
    cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error']
    source = os.fsdecode(source)
    if urlsplit(source).scheme.lower() not in ('http', 'https'):
        raise ValueError('Expected an HTTP(S) stream')
    cmd += ['-protocol_whitelist', 'http,https,tcp,tls,crypto,httpproxy',
            '-rw_timeout', '5000000']
    if offset and float(offset) > 0:
        cmd += ['-ss', str(float(offset))]
    cmd += ['-i', source, '-vn', '-sn', '-dn', '-af', ','.join((
        'aformat=channel_layouts=mono',
        'highpass=f=35',
        # No look-ahead, or a radio station would have less sound in store
        'acompressor=threshold=0.032:ratio=4:attack=150:release=2000:makeup=8:knee=4:detection=rms',
        f'aresample={rate}',
        f'biquad=b0={-treble}:b1={1+2*treble}:b2={-treble}:a0=1:a1=0:a2=0',
        'alimiter=limit=0.9:attack=4:release=60:level=0'))]
    cmd += ['-ac', '1', '-ar', str(rate), '-f', 's16le', 'pipe:1']
    p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    try:
        while True:
            block = p.stdout.read(1024)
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


class Encoder:
    """From samples to register settings. The 90 levels or so are not evenly
    spaced: take the nearest one, and correct the next two samples by the error.
    The noise does not get smaller, but it moves to where it is heard less."""
    STEP = 32           # samples are looked up in steps of 1/8 of a table entry

    def __init__(self, chip, shape=(0, 0), limit=256):
        runs = []       # [setting, first input, last input]
        for i, value in enumerate(TABLES[chip]):
            if runs and runs[-1][0] == value:
                runs[-1][2] = i
            else:
                runs.append([value, i, i])
        levels = [(first + last) / 2 for _, first, last in runs]
        # The inputs beyond both ends of the DAC are also in the first and last
        # run. The border with the next one tells where they really are.
        levels[0] = 2 * runs[1][1] - 1 - levels[1]
        levels[-1] = 2 * runs[-1][1] - 1 - levels[-2]
        settings = [((level - 128) * 256, run[0]) for level, run in zip(levels, runs)]
        # With the volume at zero, as before and after playing, the output of an
        # 8580 is not at the level of the silence, but above it by a quarter.
        off = [level for level, setting in settings if setting & 15 == 0]
        self.off = sum(off) / len(off) if chip != 'linear' else 0
        self.table = self._nearest(settings)
        self.limited = self._nearest([s for s in settings if s[1] < limit])
        self.silence = self.table[0][0]
        self.shape = shape
        self.error = (0.0, 0.0)

    def _nearest(self, settings):
        """Indexed by sample // STEP, from -65536 to 65535: those below zero
        are at the end, where Python finds them."""
        table, n = [], 0
        half = 65536 // self.STEP
        for i in range(-half, half):
            wanted = (i + 0.5) * self.STEP
            while n + 1 < len(settings) and wanted * 2 > settings[n][0] + settings[n + 1][0]:
                n += 1
            table.append((settings[n][1], settings[n][0]))
        return table[half:] + table[:half]

    def encode(self, samples, limited=False):
        table = self.limited if limited else self.table
        a, b = self.shape
        last, before = self.error
        out = bytearray()
        for sample in samples:
            wanted = sample + a * last + b * before
            setting, level = table[int(wanted) // self.STEP]
            before, last = last, level - wanted
            out.append(setting)
        self.error = last, before
        return out


class Source:
    """Records ready to be sent, as (data, samples, last one). They are prepared
    in their own thread: a slow station cannot prevent processing STOP."""
    def __init__(self, factory, rate, chip, p):
        self.profile = p
        self.encoder = Encoder(chip, p.shape, p.end)
        # No click at the start and at the end: slide from the level of a volume
        # at zero into the silence, and back. Only for $89, where the answer
        # tells a C64 from the web terminal.
        self.off = self.encoder.off if p.command == 0x89 else 0
        self.slide = [self.off * (1 - i * 25 / rate) for i in range(rate // 25)]
        self.silence = bytes([self.encoder.silence]) * (p.record - 1) + bytes([p.end])
        self.items = queue.Queue(maxsize=READ_AHEAD * rate // p.record)
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._read, args=(factory, rate), daemon=True)
        self.thread.start()

    def record(self, pcm, last=False):
        """pcm has no more than a record of 16-bit samples"""
        p, encoder = self.profile, self.encoder
        samples = array('h', bytes(pcm))
        if sys.byteorder == 'big':
            samples.byteswap()
        samples = samples.tolist()
        for i, level in enumerate(self.slide[:len(samples)]):
            samples[i] += level
        del self.slide[:len(samples)]
        if last:
            samples += [0] * (p.record - len(samples))
            samples = [s + self.off * i / p.record for i, s in enumerate(samples)]
        # Nothing but the end may look like the end.
        data = encoder.encode(samples[:p.record - 1])
        data += encoder.encode(samples[p.record - 1:], limited=True)
        if last:
            data[-1] = p.end
        if p.command == 0x89:       # both halves together, see sid_hifi.asm
            half = p.record // 2
            data[0::2], data[1::2] = data[:half], data[half:]
        return bytes(data)

    def _put(self, item):
        while not self.stop.is_set():
            try:
                self.items.put(item, timeout=0.1)
                return
            except queue.Full:
                pass

    def _read(self, factory, rate):
        stream = None
        size = self.profile.record * 2
        pcm = bytearray()
        try:
            stream = iter(factory(rate))
            for block in stream:
                if self.stop.is_set():
                    break
                pcm += block
                while len(pcm) > size:      # the last one is closed below
                    self._put((self.record(pcm[:size]), self.profile.record, False))
                    del pcm[:size]
            samples = len(pcm) // 2
            self._put((self.record(pcm[:samples * 2], last=True), samples, True))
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


def _play(conn, p, factory):
    """Returns the chip, the sample rate, the samples sent, whether a key has
    stopped it, and the error if any. None if this is not for this terminal: it
    refuses, or the sound has broken up since the beginning."""
    counts = p.command == 0x89      # its answers say how much it has to play
    _send(conn, bytes((255, p.command, p.mode)))
    answer = _wait_for(conn, (*p.answers, 0) if counts else p.answers)
    if answer not in p.answers:
        _send(conn, b'\xfe')
        return None
    chip, rate = p.answers[answer]
    source = Source(factory, rate, chip, p)
    outstanding = sent = silences = late = 0
    level, lowest = EMPTY, 255
    final, cancelled, slow, error = None, False, False, None
    starving = False                # nothing to send, and little on its way
    begin = last_progress = time.monotonic()
    try:
        while final is None:
            # At most a window of complete records can be in flight, including
            # those already buffered in the TCP stack. No wall-clock pacing.
            answer = _receive(conn, 0.1 if outstanding >= p.window else 0)
            now = time.monotonic()
            if answer == 255:
                cancelled = True
                break
            if answer and (counts or answer == 1) and outstanding:
                outstanding = max(0, outstanding - p.credit)
                last_progress = now
                if counts and sent > p.window * p.record:
                    if answer == EMPTY != level:
                        silences += 1
                        late += starving
                    lowest = min(lowest, answer)
                level, starving = answer, False
                if silences - late > 2 and now - begin < 20:
                    slow = True
                    break
            if now - last_progress > 8:
                error = 'Audio timeout'
                break
            if outstanding >= p.window:
                continue
            try:
                item = source.items.get(timeout=0.035)
            except queue.Empty:
                starving = starving or outstanding < p.window // 2
                continue
            data = []
            while True:
                if isinstance(item, Exception):
                    error = 'Audio decoder error'
                    final = source.silence
                    break
                record, samples, last = item
                sent += samples
                if last:
                    final = record
                    if not sent:
                        error = 'Empty audio stream'
                    break
                data.append(record)
                outstanding += 1
                if outstanding >= p.window:
                    break
                try:
                    item = source.items.get_nowait()
                except queue.Empty:
                    break
            if data:
                _send(conn, b''.join(data))
                last_progress = time.monotonic()

        # The terminal plays what it has up to the last record, or drains it
        # after a key.
        _send(conn, (final or source.silence) + b'\xfe')
        while _wait_for(conn, (0, 255), timeout=9):
            cancelled = True
    finally:
        source.close()
    if counts:
        ready = '-' if lowest == 255 else lowest - EMPTY
        print(f'[SID05] {chip} {rate} Hz | {sent / rate:.0f} s | {silences} silences, '
              f'{late} for lack of data | never less than {ready} of 10 ready', flush=True)
    if slow and not cancelled:
        return None
    return chip, rate, sent, cancelled, error


def stream(conn, factory):
    """Use the negotiated profile; resample to the actual PAL/NTSC clock."""
    result = _play(conn, profile(conn), factory)
    if result is None:          # every OmegaTerm has this one
        conn.omega_sid_hz = 16000
        result = _play(conn, profile(conn), factory)
    return result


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
