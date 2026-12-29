"""C64GFX gallery for RetroBBS/Omega64. https://c64gfx.com/api

Metadata is CC0. Images are fetched for viewing on demand and remain the
artists' work. Only catalogue metadata is persisted, never artwork or queries.
"""
from __future__ import annotations

import calendar
from collections import defaultdict, OrderedDict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from functools import lru_cache
import gzip
from html import escape, unescape
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import random
import re
import tempfile
from threading import Lock
import time
from typing import NamedTuple
import unicodedata
from urllib.parse import urljoin, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

SITE = 'https://c64gfx.com/'
API = SITE + 'api/'
CDN = 'd2certfx9n6wgt.cloudfront.net'
DAY = 86400
LOG = logging.getLogger('omegabbs.c64gfx')
MENU = (
    ('n', 'Newest'), ('h', 'Hot'), ('p', 'Popular'), ('g', 'Great'),
    ('a', 'Recently Added'), ('l', 'Recently Liked'), ('r', 'Random'),
    ('c', 'Categories'), ('k', 'Keywords'), ('o', 'On This Day'),
    ('d', 'Daily Picks'), ('b', 'Browse Artists'), ('s', 'Search'),
)
RANKINGS = {'h': 'hot', 'p': 'popular', 'g': 'great', 'l': 'recentlyliked'}


def setup():
    return 'C64GFX', []


class Unavailable(Exception):
    """The remote source cannot currently supply this selection."""


def plain(value):
    """One printable cell per character on the BBS's 8-bit terminals."""
    value = str(value).translate(str.maketrans({'–': '-', '—': '-', '’': "'",
                                                'ø': 'o', 'Ø': 'O', 'ß': 'ss'}))
    value = unicodedata.normalize('NFKD', value).encode('ascii', 'ignore').decode()
    return ' '.join(re.sub(r'[^ -~]', ' ', value).split())


def norm(value):
    return ' '.join(re.findall('[a-z0-9]+', plain(value).lower()))


def number(value):
    try:
        return int(value or 0)
    except (ValueError, TypeError):
        return 0


def _allowed(url):
    p = urlsplit(url)
    return (p.scheme == 'https' and
            (p.netloc == 'c64gfx.com' or
             (p.netloc == CDN and p.path.startswith('/artwork/'))))


class _Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl):
            raise Unavailable('Unexpected redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Web:
    def __init__(self, contact=''):
        self.agent = 'Omega64-BBS/1.0 (RetroBBS C64GFX viewer)'
        if contact:
            self.agent += ' ' + plain(contact)[:120]

    def read(self, url, limit=8 << 20):
        if not _allowed(url):
            raise Unavailable('Unexpected catalogue URL')
        req = Request(url, headers={'User-Agent': self.agent, 'Accept-Encoding': 'gzip'})
        # A separate opener per call also keeps concurrent shard reads independent.
        with build_opener(_Redirects()).open(req, timeout=14) as response:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise Unavailable('Download too large')
            if response.headers.get('Content-Encoding', '').lower() == 'gzip':
                with gzip.GzipFile(fileobj=BytesIO(data)) as stream:
                    data = stream.read(limit + 1)
            if not data or len(data) > limit:
                raise Unavailable('Invalid download size')
            return data

    def json(self, url):
        return json.loads(self.read(url).decode('utf-8-sig'))


@lru_cache(maxsize=4)
def client(contact):
    # Web has no user/session state. Share short-lived public list caches.
    return Web(contact)


class Artwork(NamedTuple):
    id: int
    title: str
    artists: tuple
    released: tuple
    tags: tuple
    mode: str
    added: str
    likes: int
    image: str
    origin: tuple

    @classmethod
    def parse(cls, row):
        rid = number(row.get('id'))
        url = str(row.get('image') or '')
        if not rid or not _allowed(url):
            raise Unavailable('Invalid release record')
        title = row.get('displayTitle') or row.get('title') or '#' + str(rid)
        origin = row.get('origin') or {}
        xy = (number(origin['x']), number(origin['y'])) if 'x' in origin and 'y' in origin else ()
        return cls(rid, str(title),
                   tuple(str(n) for n in row.get('artists') or () if n),
                   tuple(number(row.get(k)) for k in ('year', 'month', 'day')),
                   tuple(str(t) for t in row.get('tags') or () if t),
                   str(row.get('format') or '').upper(), str(row.get('dateAdded') or ''),
                   number(row.get('likes')), url, xy)

    @property
    def by(self):
        return ', '.join(self.artists) or 'Unknown artist'


class Catalogue:
    """Immutable selections shared across connections. Sessions keep their own cursors."""
    def __init__(self, data):
        self.stamp = data['generated']
        self.by_id = {}
        for record in data['items']:
            i, t, a, d, tags, mode, added, likes, url, xy = record
            art = Artwork(i, t, tuple(a), tuple(d), tuple(tags), mode, added, likes, url, tuple(xy))
            self.by_id[i] = art
        if not self.by_id or len(self.by_id) != data['count']:
            raise Unavailable('Incomplete catalogue')
        self.newest = sorted(self.by_id.values(), key=lambda a: (a.released, a.id), reverse=True)
        self.artists = defaultdict(list)
        self.tags = defaultdict(list)
        self.days = defaultdict(list)
        self.searchable = []
        for art in self.newest:
            for artist in dict.fromkeys(art.artists):
                self.artists[artist].append(art)
            for tag in dict.fromkeys(art.tags):
                self.tags[tag].append(art)
            if art.released[1] and art.released[2]:
                self.days[art.released[1:]].append(art)
            terms = (art.title, *art.artists, *art.tags, art.mode, str(art.id),
                     str(art.released[0] or ''))
            self.searchable.append(norm(' '.join(terms)))
        # Retain catalogue aliases in the artist index when the official artist
        # document maps an alias to a name credited on the releases.
        for alias, artist in data.get('aliases', ()):
            if alias and alias not in self.artists and artist in self.artists:
                self.artists[alias] = self.artists[artist]
        self.keywords = {slug: (title, count) for slug, title, count in data['keywords']}

    def search(self, text):
        words = norm(text).split()
        if not words:
            return []
        return [a for a, haystack in zip(self.newest, self.searchable)
                if all(word in haystack for word in words)]


def _fetch_catalogue(web, index):
    # The index, not a hard-coded shard count, defines the complete catalogue.
    names = index['shards']
    if not isinstance(names, list) or not 1 <= len(names) <= 512:
        raise Unavailable('Missing shard list')
    def one(name):
        url = urljoin(API, name)
        if not url.startswith(API) or not url.endswith('.json'):
            raise Unavailable('Invalid shard URL')
        records = web.json(url)
        if not isinstance(records, list):
            raise Unavailable('Invalid release list')
        return [Artwork.parse(row) for row in records]

    with ThreadPoolExecutor(max_workers=min(4, len(names))) as pool:
        items = [art for batch in pool.map(one, names) for art in batch]
    count = number(index['releases']) or len(items)
    if len(items) != count or len(set(a.id for a in items)) != count:
        raise Unavailable('Incomplete update')
    words = web.json(API + 'keywords.json')
    keywords = [(k, str(v['t']), number(v.get('n'))) for k, v in words.items()
                if re.fullmatch('[a-zA-Z0-9_-]+', k) and isinstance(v, dict) and v.get('t')]
    aliases = []
    try:
        people = web.json(API + 'artists.json')
        for person in people.values():
            if 'a' in person and str(person['a']) in people:
                aliases.append((person['n'], people[str(person['a'])]['n']))
    except Exception as exc:
        LOG.warning('Artist aliases unavailable: %s', exc)
    return {'generated': index['generated'], 'count': count, 'items': items,
            'keywords': keywords, 'aliases': aliases}


def _save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temp = out.name
            with gzip.GzipFile(fileobj=out, mode='wb', compresslevel=3) as z:
                z.write(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode())
        os.replace(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)


class Store:
    """Daily refresh, single writer, previous good snapshot on network failure."""
    def __init__(self):
        self.lock = Lock()
        self.current = None
        self.due = 0
        self.stale = False

    def get(self, web, root, force=False):
        with self.lock:
            now = time.time()
            path = Path(root) / 'c64gfx-catalog-v1.json.gz'
            if self.current is None and path.is_file():
                try:
                    with gzip.open(path, 'rt', encoding='utf-8') as f:
                        self.current = Catalogue(json.load(f))
                    self.due = path.stat().st_mtime + DAY
                except (OSError, EOFError, ValueError, KeyError, TypeError, Unavailable):
                    self.current = None
            if self.current is not None and not force and now < self.due:
                return self.current
            try:
                index = web.json(API + 'index.json')
                if self.current and index.get('generated') == self.current.stamp:
                    if path.is_file():
                        try:
                            path.touch()
                        except OSError:
                            pass
                else:
                    data = _fetch_catalogue(web, index)
                    new = Catalogue(data)
                    try:
                        _save(path, data)
                    except OSError as exc:
                        LOG.warning('Memory-only catalogue: %s', exc)
                    self.current = new
                self.due = now + DAY
                self.stale = False
            except Exception as exc:
                LOG.warning('C64GFX catalogue refresh failed: %s', exc)
                if not self.current:
                    raise Unavailable('Cannot load catalogue') from exc
                self.stale = True
                self.due = now + 600
            return self.current


STORE = Store()


# The static API publishes the vocabulary but not keyword memberships, and
# lacks the site's ranking order. Read only the page currently being browsed.
@lru_cache(maxsize=64)
def _gallery_page(web, path, period):
    page = web.read(SITE + path).decode('utf-8', 'replace')
    ids = re.findall(r"""\bdata-image-id\s*=\s*['"]([0-9]+)['"]""", page, re.I)
    if not ids:
        raise Unavailable('Gallery not available')
    more = bool(re.search(r"""\brel\s*=\s*['"]next['"]""", page, re.I))
    return list(dict.fromkeys(map(int, ids))), more


def gallery_page(web, path):
    return _gallery_page(web, path, int(time.time() // 900))


def keyword_works(web, cat, slug):
    if slug not in cat.keywords or not re.fullmatch('[a-zA-Z0-9_-]+', slug):
        raise Unavailable('Unknown keyword')
    ids, _ = gallery_page(web, 'keyword/' + slug)
    return [cat.by_id[i] for i in ids if i in cat.by_id]


class Entry(NamedTuple):
    label: str
    value: object
    suffix: str = ''


class Selection:
    """A stable per-visitor order. Lists and the viewer share this same object."""
    def __init__(self, items=(), fetch=None, token=None):
        self.items = list(items)
        self.fetch = fetch
        self.token = token
        self.seen = set()
        self.dates = {}

    def ensure(self, index):
        """Fetch at page boundaries only. A failed request leaves the cursor valid."""
        if index < 0:
            return False
        while index >= len(self.items) and self.token is not None:
            rows, after = self.fetch(self.token)
            if after == self.token:
                raise Unavailable('Invalid continuation')
            self.token = after
            old = len(self.items)
            for item in rows:
                key = item.id if isinstance(item, Artwork) else item.label
                if key not in self.seen:
                    self.seen.add(key)
                    self.items.append(item)
            # Do not keep fetching indefinitely on a stale or changed site.
            if len(self.items) == old:
                self.token = None
                if not self.items:
                    raise Unavailable('No matching releases')
        return index < len(self.items)


def ranking(web, cat, key):
    def fetch(page):
        ids, more = gallery_page(web, RANKINGS[key] + '-page' + str(page))
        return [cat.by_id[i] for i in ids if i in cat.by_id], page + 1 if more else None
    return Selection(fetch=fetch, token=1)


@lru_cache(maxsize=12)
def _picks(web, before, period):
    return web.json(SITE + '.netlify/functions/get-daily-picks?before=' + before + '&limit=14')


def daily(web, cat, artists=False):
    def fetch(before):
        data = _picks(web, before, int(time.time() // 900))
        if not data.get('success') or not isinstance(data.get('days'), list):
            raise Unavailable('Daily picks unavailable')
        rows = []
        for day in data['days']:
            label = plain(day.get('date', ''))
            if artists:
                name = (day.get('artist') or {}).get('name')
                if name in cat.artists:
                    rows.append(Entry(label + ' ' + name, name, str(len(cat.artists[name]))))
            else:
                art = cat.by_id.get(number((day.get('image') or {}).get('id')))
                if art:
                    rows.append(art)
                    selection.dates.setdefault(art.id, label)
        after = data.get('nextBefore')
        if not after or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', after) or after >= before:
            after = None
        return rows, after
    selection = Selection(fetch=fetch, token='9999-12-31')
    return selection


def search(web, cat, text):
    # General searches stay on the BBS. Only an exact, public keyword slug
    # can cause a network request. Do not send the user's search string.
    hits = cat.search(text)
    phrase = norm(text)
    for slug, (name, _) in cat.keywords.items():
        if phrase and (norm(name) == phrase or slug == phrase.replace(' ', '')):
            try:
                official = keyword_works(web, cat, slug)
            except Exception:
                if not hits:
                    raise Unavailable('Keyword unavailable')
                break
            known = {a.id for a in official}
            return official + [a for a in hits if a.id not in known]
    return hits


# RGB values in C64 colour-number order (C64GFX PEPTOette_a palette).
PALETTE = bytes.fromhex('000000 ffffff 753d3d 7bb4b4 7d4488 5c985c 343383 cbcc7c '
                        '7c552f 523e00 a76f6f 4e4e4e 767676 9fdb9f 6d6cbc a3a3a3')


def picture(data, art, full=False):
    """Keep 1:1 pixels in the screen area. Full view includes the overscan."""
    from PIL import Image, ImageChops, ImageOps
    with Image.open(BytesIO(data), formats=['PNG']) as src:
        if src.width * src.height > 4_000_000:
            raise Unavailable('Image too large')
        rgb = src.convert('RGB')
    border = rgb.getpixel((0, 0))
    if not full and rgb.size == (384, 272):
        if art.origin:
            x, y = art.origin
        else:
            # Unannotated captures can be shifted by one scanline. An exact
            # 320- or 200-pixel extent reliably identifies that screen edge.
            bounds = ImageChops.difference(rgb, Image.new('RGB', rgb.size, border)).getbbox()
            x = bounds[0] if bounds and bounds[2] - bounds[0] == 320 else 32
            y = bounds[1] if bounds and bounds[3] - bounds[1] == 200 else 35
        if not (0 <= x <= 64 and 0 <= y <= 72):
            x, y = 32, 35
        rgb = rgb.crop((x, y, x + 320, y + 200))
    elif rgb.size != (320, 200):
        rgb = ImageOps.pad(rgb, (320, 200), method=0, color=border)
    return rgb, border


def c64_bitmap(rgb, border, source_mode):
    """Pack VIC-II cells directly, avoiding resampling and a second dither pass.

    Compare the actual error of a 2-colour hires cell and a 4-colour
    double-width cell. Pictures which fit either mode are preserved exactly.
    """
    import numpy as np
    from PIL import Image
    pal = Image.new('P', (1, 1))
    pal.putpalette(PALETTE * 16)
    pixels = np.asarray(rgb.quantize(palette=pal, dither=0)) % 16
    cells = pixels.reshape(25, 8, 40, 8).transpose(0, 2, 1, 3).reshape(1000, 64)
    hist = np.bincount((cells + 16 * np.arange(1000)[:, None]).ravel(),
                       minlength=16000).reshape(1000, 16)
    colors = np.frombuffer(PALETTE, dtype=np.uint8).reshape(16, 3).astype(np.int32)
    border_index = int(np.argmin(((colors - border) ** 2).sum(axis=1)))
    dist = ((colors[:, None, :] - colors[None, :, :]) ** 2).sum(axis=2)
    hires = hist.argsort(axis=1)[:, -2:]
    error = dist[cells[:, :, None], hires[:, None, :]]
    hi_loss = error.min(axis=2).sum()
    # The common colour must be present in every 4-colour cell if a
    # lossless multicolour encoding exists. Other cells need no shared ink.
    dense = hist[(hist > 0).sum(axis=1) >= 4]
    bg = int(((dense > 0).sum(axis=0) if len(dense) else hist.sum(axis=0)).argmax())
    hist[:, bg] = -1
    multi = np.column_stack((np.full(1000, bg), hist.argsort(axis=1)[:, -3:]))
    mc_error = dist[cells[:, :, None], multi[:, None, :]].reshape(1000, 32, 2, 4).sum(axis=2)
    mc_loss = mc_error.min(axis=2).sum()
    use_mc = mc_loss < hi_loss or (mc_loss == hi_loss and source_mode.startswith('MC'))
    if use_mc:
        codes = mc_error.argmin(axis=2).reshape(1000, 8, 4)
        bitmap = (codes @ np.array([64, 16, 4, 1])).astype('uint8').tobytes()
        screen = ((multi[:, 1] << 4) | multi[:, 2]).astype('uint8').tobytes()
        color = multi[:, 3].astype('uint8').tobytes()
    else:
        bitmap = np.packbits(error.argmin(axis=2).astype('uint8'), axis=1).tobytes()
        screen = ((hires[:, 1] << 4) | hires[:, 0]).astype('uint8').tobytes()
        color = b''
    return [bitmap, screen, color], [border_index, bg], use_mc


class Pictures:
    """Bounded per-connection RAM cache. No gallery downloads in the background."""
    def __init__(self, conn, web):
        self.conn = conn
        self.web = web
        self.cache = OrderedDict()
        self.enabled = bool(conn.encoder.gfxmodes)
        if self.enabled and conn.T56KVer > 0:
            self.enabled = conn.QueryFeature(0x81) < 0x80

    def show(self, art, full=False):
        if not self.enabled:
            raise Unavailable('Graphics terminal required')
        from common.imgcvt import gfxmodes
        url = art.image
        if full and 'full-border' in art.tags:
            url = url.rsplit('/', 1)[0] + '/full/' + url.rsplit('/', 1)[1]
        data = self.cache.get(url) or self.web.read(url, 2 << 20)
        rgb, border = picture(data, art, full)
        self.cache[url] = data
        self.cache.move_to_end(url)
        if len(self.cache) > 5:
            self.cache.popitem(last=False)
        if self.conn.encoder.name in ('PET64', 'PET64SR'):
            blocks, globals_, multi = c64_bitmap(rgb, border, art.mode)
            mode = gfxmodes.C64MULTI if multi else gfxmodes.C64HI
            stream = self.conn.encoder.get_bitmap_stream(
                blocks, globals_, bytes([globals_[0]]), mode, 25, True)
            if not stream:
                raise Unavailable('Unsupported terminal')
            self.conn.Sendallbin(stream)
        else:
            from common.filetools import SendBitmap
            if SendBitmap(self.conn, rgb) is False:
                raise Unavailable('Unsupported terminal')


def text(value):
    """External data is text, never an executable RetroBBS tag."""
    return escape(plain(value), quote=False)


def fit(value, width):
    value = plain(value)
    if len(value) > width:
        return value[:width - 2] + '..'
    return value.ljust(width)


def pair(left, right, width):
    right = plain(right)[:width // 2]
    return fit(left, width - len(right) - 1) + ' ' + right


class EndSession(Exception):
    pass


class Terminal:
    """Cache individual rows so a cursor move does not repaint a PETSCII screen."""
    def __init__(self, conn):
        self.conn = conn
        enc = conn.encoder
        columns, self.h = enc.txt_geo
        self.w = columns - 1  # avoid wrapping at the lower right
        self.direct = bool(enc.tml_mono.get('AT'))
        self.window = ''
        self.blink = bool(enc.tml_mono.get('CURSOR'))
        if conn.T56KVer > 0:
            self.direct = self.direct or conn.QueryFeature(0xb0) < 0x80
            self.blink = self.blink or conn.QueryFeature(0xb2) < 0x80
            if conn.QueryFeature(0xb5) < 0x80:
                self.window = f'<WINDOW top=0 bottom={self.h - 1}>'
        self.home = 'HOME' in enc.tml_mono
        self.keys = {enc.ctrlkeys[k]: v for k, v in (
            ('CRSRU', 'UP'), ('CRSRD', 'DOWN'), ('CRSRL', 'LEFT'), ('CRSRR', 'RIGHT')
        ) if enc.ctrlkeys.get(k)}
        self.keys.update({enc.nl: 'ENTER', '\r': 'ENTER', enc.bs: 'DEL', enc.back: 'BACK'})
        self.last = None

    def key(self):
        raw = ''
        while self.conn.connected:
            data = self.conn.Receive(1)
            if not data:
                self.conn.connected = False
                break
            raw += data.decode('latin1')
            if raw in self.keys:
                return self.keys[raw]
            if any(k.startswith(raw) for k in self.keys):
                continue
            if raw == '\x1b':
                return 'BACK'
            if len(raw) == 1:
                decoded = self.conn.encoder.decode(raw)
                if len(decoded) == 1 and ' ' <= decoded <= '~':
                    return decoded.lower()
            raw = ''
        raise EndSession

    def reset(self, leaving=False):
        if not self.conn.connected:
            raise EndSession
        cursor = ('<CURSOR>' if leaving else '<CURSOR enable=False>') if self.blink else ''
        self.conn.SendTML('<SETOUTPUT><TEXT border=0 background=0>'
                          f'<SPLIT row=0 mode={self.conn.mode}>'
                          f'{self.window}<RVSOFF><LOWER><WHITE><CLR>{cursor}')
        self.last = {}

    def at(self, y):
        if self.direct:
            return f'<AT x=0 y={y}>'
        return '<HOME>' + (f'<CRSRD n={y}>' if y else '')

    def draw(self, rows):
        if not self.conn.connected:
            raise EndSession
        commands = []
        if not self.direct and not self.home:
            self.reset()
            commands.append('<BR>'.join(rows.get(y, '') for y in range(self.h)))
        else:
            if self.last is None:
                self.reset()
            elif self.last and self.last.get(0) != rows.get(0):
                commands.append('<RVSOFF><CLR>')
                self.last = {}
            for y in sorted(set(rows) | set(self.last)):
                if 0 <= y < self.h and rows.get(y) != self.last.get(y):
                    before = self.width(self.last.get(y, ''))
                    line = rows.get(y, '')
                    commands.extend([self.at(y), line, ' ' * max(0, before - self.width(line))])
        self.last = rows
        if commands:
            self.conn.SendTML(''.join(commands))

    @staticmethod
    def width(tml):
        return len(unescape(re.sub('<[^>]*>', '', tml.replace('<BACK>', '_'))))

    def heading(self, title):
        return ('<CYAN><RVSON> C64GFX <RVSOFF><WHITE> ' +
                escape(fit(title, self.w - 9).rstrip(), quote=False))

    def line(self, message, color='WHITE'):
        return f'<{color}>' + escape(fit(message, self.w).rstrip(), quote=False)

    def footer(self, hint):
        return '<CYAN><BACK> Back <WHITE>' + text(hint[:self.w - 7])

    def notice(self, message, wait=False):
        rows = {0: self.heading('c64gfx.com'),
                self.h // 2: self.line(message, 'YELLOW')}
        if wait:
            rows[self.h - 1] = self.footer('or RETURN')
        self.draw(rows)
        if wait:
            self.key()

    def prompt(self, title, hint, initial=''):
        value = initial
        limit = min(36, self.w - 3)
        fast = (self.home or self.direct) and all(
            k in self.conn.encoder.tml_multi for k in ('CRSRL', 'CRSRR'))
        cursor = '<CYAN><RVSON> <RVSOFF>'
        rows = {0: self.heading(title), 3: self.line(hint, 'CYAN'),
                self.h - 2: self.line('DEL erase   RETURN find', 'YELLOW'),
                self.h - 1: self.footer('Cancel')}

        def display():
            self.draw({**rows, 5: '<YELLOW>&gt; <WHITE>' + escape(value, quote=False) + cursor})

        display()
        if fast:
            self.conn.SendTML(self.at(5) + f'<CRSRR n={len(value)+3}>')
        while True:
            key = self.key()
            if key in ('BACK', 'ENTER'):
                self.last = None
                return value.strip() if key == 'ENTER' and value.strip() else None
            if key == 'DEL' and value:
                value = value[:-1]
                echo = '<CRSRL> <CRSRL n=2>' + cursor
            elif len(key) == 1 and len(value) < limit and (value or key != ' '):
                value += key
                echo = '<CRSRL><WHITE>' + escape(key, quote=False) + cursor
            else:
                continue
            if fast:
                # Only change the last character and the cursor on slow links.
                self.conn.SendTML(echo)
            else:
                display()


class Browser:
    def __init__(self, conn):
        self.conn = conn
        self.ui = Terminal(conn)
        self.web = client(conn.bbs.PlugOptions.get('c64gfx_contact', ''))
        self.pictures = Pictures(conn, self.web)
        self.cat = None
        self.size = max(1, self.ui.h - 8)

    def home(self, pos):
        ui = self.ui
        rows = {0: ui.heading('Pixel art gallery')}
        # The standard 40x25 display holds all thirteen shortcuts at once.
        if ui.h >= 22:
            for y, title in ((2, 'GALLERIES'), (11, 'EXPLORE'), (17, 'FIND')):
                rows[y] = '<CYAN>' + title + ' <LTBLUE>' + '-' * (ui.w - len(title) - 1)
            slots = list(range(3, 10)) + list(range(12, 16)) + [18, 19]
            first = 0
        else:
            slots = list(range(2, ui.h - 2))
            first = pos // len(slots) * len(slots)
        for i, y in enumerate(slots, first):
            if i >= len(MENU):
                break
            key, label = MENU[i]
            if i == pos:
                rows[y] = '<YELLOW><RVSON> ' + key.upper() + '  ' + label.ljust(ui.w - 4) + '<RVSOFF>'
            else:
                rows[y] = '<LTBLUE> ' + key.upper() + '  <WHITE>' + label
        if ui.h >= 24 and STORE.stale:
            rows[21] = ui.line('Using saved catalogue', 'YELLOW')
        rows[ui.h - 2] = ui.line('Up/Dn move  RETURN open  or key', 'CYAN')
        rows[ui.h - 1] = ui.footer('Main Menu')
        ui.draw(rows)

    def run(self):
        ui = self.ui
        if ui.w < 20 or ui.h < 12:
            self.conn.SendTML('<CLR>Screen too small<BR><BACK> Back')
            ui.key()
            return
        pos = 0
        shortcuts = [k for k, _ in MENU]
        while self.conn.connected:
            self.home(pos)
            key = ui.key()
            if key in ('BACK', 'DEL'):
                return
            if key in ('UP', 'LEFT', '-'):
                pos = (pos - 1) % len(MENU)
                continue
            if key in ('DOWN', 'RIGHT', '+'):
                pos = (pos + 1) % len(MENU)
                continue
            if key in shortcuts:
                pos = shortcuts.index(key)
            elif key != 'ENTER':
                continue
            try:
                if self.cat is None or time.time() >= STORE.due:
                    ui.notice('Loading catalogue, please wait...')
                    self.cat = STORE.get(self.web, self.conn.bbs.Paths.get('temp', 'tmp/'))
                self.open(*MENU[pos])
            except EndSession:
                raise
            except Exception as exc:
                LOG.warning('C64GFX selection unavailable: %s', exc)
                ui.notice('Service unavailable. Try again.', True)

    def open(self, key, title):
        cat = self.cat
        if key in RANKINGS:
            self.listing(title, ranking(self.web, cat, key))
        elif key == 'n':
            self.listing(title, Selection(cat.newest))
        elif key == 'a':
            recent = sorted((a for a in cat.newest if a.added),
                            key=lambda a: (a.added, a.id), reverse=True)
            self.listing(title, Selection(recent))
        elif key == 'r':
            shuffled = list(cat.newest)
            random.shuffle(shuffled)
            self.listing(title, Selection(shuffled))
        elif key in ('c', 'b', 'k'):
            if key == 'k':
                entries = [Entry(name, slug, str(n)) for slug, (name, n) in cat.keywords.items()]
            else:
                groups = cat.artists if key == 'b' else cat.tags
                entries = [Entry(name, name, str(len(works))) for name, works in groups.items()]
            entries.sort(key=lambda e: plain(e.label).casefold())

            def choose(row):
                if key == 'k':
                    self.ui.notice('Loading keyword...')
                    works = keyword_works(self.web, cat, row.value)
                else:
                    works = groups[row.value]
                self.listing(row.label, Selection(works))
            self.listing(title, Selection(entries), choose, find=True)
        elif key == 's':
            query = ''
            while True:
                query = self.ui.prompt(title, 'Title, artist, keyword, year or ID', query)
                if not query:
                    break
                self.ui.notice('Searching...')
                self.listing(query, Selection(search(self.web, cat, query)))
        elif key == 'o':
            today = date.today()
            months = [Entry('Today - ' + today.strftime('%d %b'), 0)]
            months.extend(Entry(calendar.month_name[m], m) for m in range(1, 13))

            def by_day(month, day):
                label = f'{day:02d} {calendar.month_name[month]}'
                self.listing(label, Selection(cat.days.get((month, day), [])))

            def by_month(row):
                if row.value == 0:
                    by_day(today.month, today.day)
                else:
                    days = [Entry(f'{d:02d} {row.label}', d,
                                  str(len(cat.days.get((row.value, d), []))))
                            for d in range(1, calendar.monthrange(2000, row.value)[1] + 1)]
                    self.listing(row.label, Selection(days), lambda e: by_day(row.value, e.value))
            self.listing(title, Selection(months), by_month)
        elif key == 'd':
            def picks(row):
                if row.value:
                    self.listing(row.label, daily(self.web, cat, True),
                                 lambda artist: self.listing(artist.value,
                                                             Selection(cat.artists[artist.value])))
                else:
                    self.listing(row.label, daily(self.web, cat))
            self.listing(title, Selection([Entry('Image of the day', False),
                                           Entry('Artist of the day', True)]), picks)

    def page(self, title, selection, pos, find):
        ui = self.ui
        items = selection.items
        first = pos // self.size * self.size
        rows = {0: ui.heading(title)}
        total = str(len(items)) + ('+' if selection.token is not None else '')
        art_list = isinstance(items[pos], Artwork)
        rows[1] = '<LTBLUE>' + escape(pair('Title' if art_list else 'Select',
                                           f'{pos+1}/{total}', ui.w), quote=False)
        for offset, row in enumerate(items[first:first + self.size]):
            if art_list:
                side = selection.dates.get(row.id) or str(row.released[0] or '')
                line = pair(row.title, side, ui.w - 2)
            else:
                line = pair(row.label, row.suffix, ui.w - 2)
            line = escape(line.rstrip(), quote=False)
            if first + offset == pos:
                line = '<YELLOW><RVSON>&gt; ' + line + '<RVSOFF>'
            else:
                line = '<WHITE>  ' + line
            rows[2 + offset] = line
        idx = ui.h - 6
        rows[idx] = '<LTBLUE>' + '-' * ui.w
        if art_list:
            art = items[pos]
            rows[idx + 1] = ui.line(art.title, 'YELLOW')
            rows[idx + 2] = ui.line('By ' + art.by, 'CYAN')
            rows[idx + 3] = ui.line('View: L/R prev/next  I info  F fit', 'GREEN')
        else:
            rows[idx + 1] = ui.line(items[pos].label, 'YELLOW')
            if find:
                rows[idx + 2] = ui.line('F find by name', 'GREEN')
        rows[ui.h - 2] = ui.line('Up/Dn move  L/R page  RETURN open', 'CYAN')
        rows[ui.h - 1] = ui.footer('Previous menu')
        ui.draw(rows)

    def listing(self, title, selection, choose=None, find=False):
        ui = self.ui
        pos = 0
        if not selection.items:
            if selection.token is not None:
                ui.notice('Loading gallery...')
            if not selection.ensure(0):
                ui.notice('No results', True)
                return
        while self.conn.connected:
            self.page(title, selection, pos, find)
            key = ui.key()
            if key in ('BACK', 'DEL'):
                return
            try:
                if key == 'ENTER':
                    if choose:
                        choose(selection.items[pos])
                    else:
                        pos = self.viewer(selection, pos)
                elif key == 'f' and find:
                    term = ui.prompt('Find', 'Part of a name')
                    if term:
                        subset = [r for r in selection.items if norm(term) in norm(r.label)]
                        self.listing(term, Selection(subset), choose)
                elif key in ('UP', 'k'):
                    pos = max(0, pos - 1)
                elif key in ('LEFT', '-'):
                    pos = max(0, pos - self.size)
                elif key in ('RIGHT', '+', 'DOWN', 'j', ' '):
                    step = 1 if key in ('DOWN', 'j') else self.size
                    target = pos + step
                    if target >= len(selection.items) and selection.token is not None:
                        ui.notice('Loading more...')
                    selection.ensure(target)
                    pos = min(target, len(selection.items) - 1)
            except EndSession:
                raise
            except Exception as exc:
                LOG.warning('C64GFX list: %s', exc)
                ui.notice('Cannot load selection. Try again.', True)

    def info(self, art, index):
        import textwrap
        ui = self.ui
        rows = {0: ui.heading('Artwork info')}
        y = 2
        year, month, day = art.released
        released = '-'.join(f'{v:02d}' for v in (year, month, day) if v) or '?'
        for line, color in [(art.title, 'YELLOW'), ('By ' + art.by, 'CYAN'),
                            (f'{released}   {art.mode}   Likes {art.likes}', 'WHITE'),
                            (', '.join(art.tags), 'GREEN'), (f'C64GFX #{art.id}', 'LTBLUE')]:
            for chunk in textwrap.wrap(plain(line), ui.w):
                if y < ui.h - 4:
                    rows[y] = ui.line(chunk, color)
                    y += 1
            if ui.h >= 22:
                y += 1
        rows[ui.h - 3] = ui.line('L/R prev/next   F fit / crop', 'GREEN')
        rows[ui.h - 2] = ui.line(f'RETURN resume image {index+1}', 'YELLOW')
        rows[ui.h - 1] = ui.footer('Image')
        ui.draw(rows)

    def viewer(self, selection, pos):
        ui = self.ui
        if not self.pictures.enabled:
            ui.notice('Graphics terminal required', True)
            return pos
        full = False
        while self.conn.connected:
            art = selection.items[pos]
            ui.reset()
            ui.draw({0: ui.heading('Loading image...'),
                     2: ui.line(art.title, 'YELLOW'), 3: ui.line('By ' + art.by, 'CYAN'),
                     ui.h - 2: ui.line('L/R prev/next  I info  F fit', 'GREEN'),
                     ui.h - 1: ui.footer('Results')})
            try:
                self.pictures.show(art, full)
                ui.last = None
            except Exception as exc:
                LOG.warning('C64GFX image %s: %s', art.id, exc)
                ui.reset()
                ui.draw({0: ui.heading('Image unavailable'), 2: ui.line(art.title, 'YELLOW'),
                         4: ui.line('RETURN retry   L/R prev/next', 'CYAN'),
                         ui.h - 1: ui.footer('Results')})
            while self.conn.connected:
                key = ui.key()
                if key in ('BACK', 'DEL'):
                    return pos
                if key == 'i':
                    self.info(art, pos)
                    key = ui.key()
                    if key in ('BACK', 'DEL', 'i', 'ENTER'):
                        break
                if key == 'f':
                    full = not full
                    break
                if key in ('r', 'ENTER'):
                    break
                if key in ('LEFT', 'UP', '-'):
                    if pos > 0:
                        pos -= 1
                        break
                elif key in ('RIGHT', 'DOWN', '+', ' '):
                    try:
                        if selection.ensure(pos + 1):
                            pos += 1
                            break
                    except Exception as exc:
                        LOG.warning('C64GFX next page: %s', exc)
                        ui.notice('Cannot load next page', True)
                        break
        return pos


def plugFunction(conn):
    browser = Browser(conn)
    try:
        browser.run()
    except EndSession:
        pass
    finally:
        if conn.connected:
            browser.ui.reset(leaving=True)


if __name__ == '__main__':
    import argparse
    import configparser
    parser = argparse.ArgumentParser(description='Populate the Omega64 C64GFX catalogue cache')
    parser.add_argument('-c', '--config', default='omega.ini')
    args = parser.parse_args()
    config = configparser.ConfigParser(interpolation=configparser.ExtendedInterpolation())
    if not config.read(args.config):
        parser.error('Cannot open ' + args.config)
    web = Web(config.get('PLUGINS', 'c64gfx_contact', fallback=''))
    catalog = STORE.get(web, config.get('PATHS', 'temp', fallback='tmp/'), force=True)
    print(f'{len(catalog.newest)} works, {len(catalog.artists)} artists, '
          f'{len(catalog.keywords)} keywords. Snapshot {catalog.stamp}')
    if STORE.stale:
        raise SystemExit('Offline: using previous catalogue')
