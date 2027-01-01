"""NASA Astronomy Picture of the Day in MUCSUFLI / Koala for Omega64. GPL-3.0.

Works like the local gallery in mucsufli.py and shares its converter, transfers
and keys. The pictures come from https://science.nasa.gov/apod, which needs no
API key, and stay in the BBS temp folder until their day leaves the list.

Try the connection from the BBS folder: python3 -m plugins.apodhires
"""
from html import escape, unescape
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import tempfile
from textwrap import wrap
from threading import Lock
import time
from typing import NamedTuple
from zlib import crc32

from PIL import Image
import requests

from plugins.c64gfx import EndSession, Terminal, fit, plain
from plugins.mucsufli import VIEWS, Slide, packet, supports_koala, supports_muc

API = 'https://science.nasa.gov/wp-json/wp/v2/apod-basic'
NASA = re.compile(r'https://(?:[a-z0-9-]+\.)+nasa\.gov/', re.I)
HEADERS = {'User-Agent': 'Omega64-BBS/1.0 (RetroBBS APOD viewer)'}
DAYS = 24       # newest days on offer, six pages of four (NASA lists 25 at most)
SIDE = 1024     # NASA's own pages ask its resizer for the same size
HEADING = '<CYAN><RVSON> NASA APOD <RVSOFF><WHITE> Picture of the Day'
LOG = logging.getLogger('omegabbs.apodhires')
# Letters that do not decompose into a plain one plus an accent.
LATIN = str.maketrans({'ł': 'l', 'Ł': 'L', 'đ': 'd', 'Đ': 'D', 'ı': 'i', 'æ': 'ae',
                       'Æ': 'AE', '‘': "'", '“': '"', '”': '"'})


def setup():
    return 'APODHIRES', []


def _line(value):
    """NASA sends HTML. Keep one printable line of text."""
    value = re.sub(r'<(?:br|/?p)\b[^>]*>', ' ', str(value or ''), flags=re.I)
    value = unescape(re.sub(r'<[^>]*>', '', value)).translate(LATIN)
    return re.sub(r' (?=[,;:.)])|(?<=\() ', '', plain(value))


def _get(url, limit):
    """Read one bounded reply. Pictures and lists only ever come from NASA."""
    end = time.monotonic() + 45
    with requests.get(url, headers=HEADERS, timeout=(8, 20), stream=True) as reply:
        reply.raise_for_status()
        if not NASA.match(reply.url):
            raise ValueError('Unexpected redirect')
        data = bytearray()
        for part in reply.iter_content(65536):
            data += part
            if len(data) > limit or time.monotonic() > end:
                raise ValueError('Download too large or too slow')
    return bytes(data)


class Entry(NamedTuple):
    date: str
    title: str
    credit: str
    video: bool
    url: str

    @classmethod
    def parse(cls, row):
        """None if the day has no picture. YouTube days only carry a generic icon."""
        date, url = str(row.get('date')), str(row.get('hdurl') or '')
        if not (re.fullmatch(r'\d{4}-\d\d-\d\d', date) and NASA.match(url)) or 'news-thumbnail' in url:
            return None
        credit = re.sub(r'^[\w &]*\bcredit\b[^:]*:\s*', '',
                        _line(row.get('credit') or row.get('copyright')), flags=re.I)
        return cls(date, _line(row.get('title')) or 'Untitled', credit,
                   row.get('media_type', 'image') != 'image', url)

    @property
    def label(self):
        return self.date + ('  video still' if self.video else '')

    @property
    def sources(self):
        """The copy from NASA's resizer first, then the file as uploaded."""
        small = self.url.split('?', 1)[0].replace('/content/dam/', '/dynamicimage/assets/', 1)
        if '/dynamicimage/assets/' not in small:
            return (self.url,)
        return (f'{small}?w={SIDE}&h={SIDE}&fit=clip',
                small.replace('/dynamicimage/assets/', '/content/dam/', 1))

    @property
    def filename(self):
        # NASA sometimes replaces the picture of a day. A new address is a new file.
        return f'{self.date}-{crc32(self.sources[-1].encode()):08x}.img'


class Feed:
    """One list for all the BBS lines, refreshed hourly. Keep it if NASA is down."""
    def __init__(self):
        self.lock = Lock()
        self.entries = []
        self.due = 0

    def get(self, folder):
        with self.lock:
            if self.entries and time.monotonic() < self.due:
                return self.entries
            try:
                rows = json.loads(_get(f'{API}?per_page={DAYS}', 8 << 20))
                if not isinstance(rows, list):
                    raise ValueError('Unexpected APOD list')
                entries = [e for row in rows if isinstance(row, dict) and (e := Entry.parse(row))]
                if not entries:
                    raise ValueError('No pictures in the APOD list')
            except (OSError, ValueError) as exc:
                LOG.warning('APOD list unavailable: %s', exc)
                if not self.entries:
                    raise
                self.due = time.monotonic() + 300
                return self.entries
            self.entries = sorted(entries, key=lambda e: e.date, reverse=True)
            self.due = time.monotonic() + 3600
            for old in Path(folder).glob('*.img'):
                if old.name < self.entries[-1].date:
                    try:
                        old.unlink()
                    except OSError:
                        pass
            return self.entries


FEED = Feed()


def _checked(data):
    """Refuse web pages and cut downloads. The converter only reads JPEG and PNG."""
    from plugins._mucencode import MAX_PIXELS
    try:
        with Image.open(BytesIO(data), formats=('JPEG', 'PNG', 'GIF', 'WEBP')) as im:
            if im.width * im.height > MAX_PIXELS:
                raise ValueError('Picture exceeds 40 megapixels')
            kind = im.format
            if kind == 'JPEG':
                im.draft('RGB', (SIDE, SIDE))
            im.load()
            if kind in ('JPEG', 'PNG'):
                return data
            out = BytesIO()
            im.convert('RGBA').save(out, 'PNG')
            return out.getvalue()
    except (Image.DecompressionBombError, SyntaxError) as exc:
        raise ValueError('Invalid picture') from exc


def _save(path, data):
    """Replace in one step. Other lines never see a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temp = out.name
            out.write(data)
        os.replace(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


def picture(entry, folder):
    """Local copy of one picture, downloaded the first time that anyone opens it."""
    from plugins._mucencode import MAX_BYTES
    path = Path(folder) / entry.filename
    if path.is_file():
        return path
    for url in entry.sources:
        try:
            data = _checked(_get(url, MAX_BYTES))
        except (OSError, ValueError) as exc:
            problem = f'{url}: {exc}'
            LOG.info('Not usable, %s', problem)
        else:
            _save(path, data)
            return path
    raise ValueError(problem)


def _row(value, color='WHITE'):
    # Terminal.line() squeezes repeated spaces, which these columns need.
    return f'<{color}>' + escape(value, quote=False)


def guide(ui, entries, index, advanced, can_koa, extended, view, error=False):
    ui.reset()
    start = index // 4 * 4
    mode = 'MUCSUFLI / ' + VIEWS[view] if extended else 'Koala / Multicolor'
    rows = {
        0: HEADING,
        2: _row(f'Picture {index+1}/{len(entries)}   {mode}'),
        15: _row('1-4          View a picture', 'CYAN'),
        16: _row('RETURN/SPACE View / next'),
        17: _row('Left/right   Newer / older'),
        18: _row('Up/down      Change page here'),
        19: _row('I            Show this guide'),
        23: _row('Q, DEL or back arrow to exit', 'GREEN'),
    }
    for i, entry in enumerate(entries[start:start+4]):
        mark, color = ('>', 'YELLOW') if start + i == index else (' ', 'WHITE')
        rows[4+2*i] = _row(f'{mark} {i+1}  {entry.label}', color)
        rows[5+2*i] = _row('     ' + fit(entry.title, ui.w - 5).rstrip(), color)
    if advanced:
        if can_koa:
            rows[20] = _row('M            MUCSUFLI / Koala')
        rows[21] = _row('V            PAL / A+B / A / B')
    else:
        rows[20] = _row('Standard C64 bitmap selected.', 'LTBLUE')
    if error:
        rows[13] = _row('Not available. Try another picture.', 'YELLOW')
    elif entries[index].credit:
        rows[13] = _row(fit('Credit: ' + entries[index].credit, ui.w).rstrip(), 'LTBLUE')
    ui.draw(rows)


def card(ui, entry):
    """Date, title and full credit while the picture is on its way."""
    ui.reset()
    rows, y = {0: HEADING, 2: _row(entry.label, 'CYAN')}, 4
    credit = 'Credit: ' + entry.credit if entry.credit else ''
    for value, color, limit in ((entry.title, 'YELLOW', 3), (credit, 'WHITE', 8)):
        for part in wrap(value, ui.w)[:limit]:
            rows[y] = _row(part, color)
            y += 1
        y += 1
    rows[y] = _row('Receiving picture...', 'GREEN')
    ui.draw(rows)


def _notice(ui, message):
    ui.reset()
    ui.draw({0: HEADING, 2: _row(message, 'YELLOW'), 4: _row('Press a key to return.', 'GREEN')})
    ui.key()


def plugFunction(conn):
    ui = Terminal(conn)
    folder = Path(conn.bbs.Paths.get('temp', 'tmp/')) / 'apod'
    try:
        can_koa, advanced = supports_koala(conn), supports_muc(conn)
        if not (advanced or can_koa):
            return _notice(ui, 'PET64 graphics required.')
        ui.reset()
        ui.draw({0: HEADING, 2: _row('Connecting to NASA...', 'YELLOW')})
        try:
            entries = FEED.get(folder)
        except (OSError, ValueError):
            return _notice(ui, 'NASA is not answering. Try later.')
        prefer_muc, index, view = advanced, 0, 0
        help_open, picture_open = True, False
        guide(ui, entries, index, advanced, can_koa, advanced, view)
        while conn.connected:
            key = ui.key()
            extended = advanced and (prefer_muc or not can_koa)
            if key in ('BACK', 'DEL', 'q'):
                if not picture_open:
                    return
                key = 'i'  # from a picture, back to the guide first
            if key == 'i' or (help_open and key in ('UP', 'DOWN')):
                if key != 'i':
                    step = 1 if key == 'DOWN' else -1
                    index = ((index // 4 + step) % ((len(entries) + 3) // 4)) * 4
                guide(ui, entries, index, advanced, can_koa, extended, view)
                help_open, picture_open = True, False
                continue
            changed = True
            if key in ('1', '2', '3', '4'):
                target = index // 4 * 4 + int(key) - 1
                if target >= len(entries):
                    continue
                index = target
            elif key in ('LEFT', 'UP', '-'):
                index = (index - 1) % len(entries)
            elif key in ('RIGHT', 'DOWN', '+', 'ENTER', ' '):
                if not (help_open and key in ('ENTER', ' ')):
                    index = (index + 1) % len(entries)
            elif key == 'm' and advanced and can_koa:
                prefer_muc = not prefer_muc
                changed = help_open
            elif key == 'v' and advanced:
                prefer_muc = True
                view = (view + 1) % len(VIEWS)
                changed = help_open
            else:
                continue
            extended = advanced and (prefer_muc or not can_koa)
            if changed:
                card(ui, entries[index])
            try:
                slide = Slide(picture(entries[index], folder), None, None)
                buf = packet(1, extended, view, [slide])
            except (OSError, ValueError, ImportError) as exc:
                LOG.warning('Cannot show APOD %s: %s', entries[index].date, exc)
                guide(ui, entries, index, advanced, can_koa, extended, view, error=True)
                help_open = picture_open = False  # SPACE skips a missing picture
                continue
            conn.Sendallbin(buf)
            help_open, picture_open = False, True
    except EndSession:
        pass
    finally:
        if conn.connected:
            ui.reset(leaving=True)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(message)s')
    try:
        newest = FEED.get('tmp/apod')
        for item in newest:
            print(item.date, item.title, '-', item.credit)
        local = picture(newest[0], 'tmp/apod')
        size = len(packet(1, True, 0, [Slide(local, None, None)]))
    except (OSError, ValueError) as error:
        raise SystemExit(f'FAILED: {error}')
    print(f'{local}: {size} bytes ready for the terminal')
