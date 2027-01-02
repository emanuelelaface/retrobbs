"""Local MUCSUFLI / Koala gallery for Omega64 and RetroBBS. GPL-3.0.

Only the operator's gallery is scanned. Terminals select an entry by number,
never by pathname. The two native wire formats are unchanged.
"""
from functools import lru_cache
import logging
from pathlib import Path
import re
from threading import Lock
from typing import NamedTuple, Optional

from plugins.c64gfx import Terminal, EndSession

DATA = Path(__file__).with_name('muc4_data')
SIZE = 14 + 184 * 170
VIEWS = ('PAL blend', 'A+B', 'Field A', 'Field B')
LOG = logging.getLogger('omegabbs.mucsufli')
PHOTO_TYPES = ('.png', '.jpg', '.jpeg')
_CONVERT = Lock()


def setup():
    return 'MUCSUFLI', []


def supports_muc(conn):
    # The stock PRG and Desktop share the same ID. Check both capabilities.
    if conn.encoder.name != 'PET64' or conn.T56KVer < 0.8:
        return False
    if conn.QueryFeature(0x93) != 4 or conn.QueryFeature(0xA4) != 1:
        return False
    info = conn.QueryClient(5) or {}
    return bool((info.get('GFXModes') or 0) & 0x80)


def supports_koala(conn):
    return (conn.encoder.name == 'PET64' and conn.T56KVer > 0 and
            all(conn.QueryFeature(op) < 128 for op in (0x81, 0x82, 0x92)))


class Slide(NamedTuple):
    photo: Optional[Path]
    muc: Optional[Path]
    koa: Optional[Path]

    def source(self, extended):
        return self.photo or (self.muc if extended else self.koa)

    @property
    def title(self):
        return (self.photo or self.muc or self.koa).stem


def _order(name):
    return tuple(int(t) if t.isascii() and t.isdigit() else t
                 for t in re.split(r'([0-9]+)', name.casefold()))


def gallery():
    files = {}
    for path in sorted(DATA.iterdir()):
        ext = path.suffix.casefold()
        if path.name.startswith('.') or ext not in PHOTO_TYPES + ('.muc', '.koa'):
            continue
        if not path.is_symlink() and path.is_file():
            group = files.setdefault(path.stem.casefold(), {})
            group.setdefault(ext, path)
    result = []
    for group in files.values():
        # A local photo overrides BOTH old formats of that name. Switching M
        # must never show an unrelated native image left over from an old set.
        photo = next((group[e] for e in PHOTO_TYPES if e in group), None)
        result.append(Slide(photo, group.get('.muc'), group.get('.koa')))
    return sorted(result, key=lambda slide: (slide.photo is None, _order(slide.title)))


@lru_cache(maxsize=128)
def _converted(path, extended, stamp):
    # Only small final byte strings are cached. The view is a header byte.
    from plugins._mucencode import convert
    return convert(path, extended)


def _read(slide, extended):
    path = slide.source(extended)
    if path is None or path.is_symlink() or not path.is_file():
        raise ValueError('Missing picture')
    if slide.photo:
        # Keep peak conversion memory bounded even with concurrent callers.
        with _CONVERT:
            info = path.stat()
            stamp = (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
            return _converted(path, extended, stamp)
    size = SIZE if extended else 10003
    with path.open('rb') as f:
        data = f.read(size + 1)
    if len(data) != size:
        raise ValueError('Invalid native file size')
    return data


def transfer(data, view=0):
    """Wrap one native picture for the terminal. CERN and ESS POS use it too."""
    if len(data) != SIZE or max(data[:14]) > 15 or view not in range(len(VIEWS)):
        raise ValueError('Invalid MUCSUFLI picture or view')
    return bytes((255, 0x93, 1, view)) + SIZE.to_bytes(2, 'little') + data + b'\xfe'


def packet(number, extended, view=0, slides=None):
    """Emit one Turbo56K transfer. No address or header comes from an image."""
    if number < 1 or view not in range(len(VIEWS)):
        raise ValueError('Invalid slide or view')
    if slides is None:
        slides = gallery()
    if number > len(slides):
        raise ValueError('Invalid slide')
    data = _read(slides[number - 1], extended)
    if extended:
        return transfer(data, view)
    if len(data) != 10003 or data[:2] != b'\x00\x60' or max(data[9002:]) > 15:
        raise ValueError('Invalid Koala picture')

    def block(preset, part):
        return bytes((0x81, preset, 0x82)) + len(part).to_bytes(2, 'little') + part
    return (b'\xff' + block(0x10, data[2:8002]) + block(0, data[8002:9002])
            + block(0x20, data[9002:10002]) + bytes((0x92, 0, 0, data[-1], 0xfe)))


def _mode(slide, prefer_muc, advanced, can_koa):
    return bool(advanced and slide.source(True) and
                (prefer_muc or not can_koa or not slide.source(False)))


def guide(ui, slides, index, advanced, can_koa, prefer_muc, view, error=False):
    ui.reset()
    start = index // 4 * 4
    current = slides[index]
    extended = _mode(current, prefer_muc, advanced, can_koa)
    mode = 'MUCSUFLI / ' + VIEWS[view] if extended else 'Koala / Multicolor'
    rows = {
        0: '<CYAN><RVSON> MUCSUFLI <RVSOFF><WHITE> Photo gallery',
        2: ui.line(f'Picture {index+1}/{len(slides)}   {mode}'),
        9: ui.line('1-4          View a picture', 'CYAN'),
        10: ui.line('RETURN/SPACE View / next'),
        11: ui.line('Left/right   Previous / next'),
        13: ui.line('I            Show this guide'),
        18: ui.line('Q, DEL or back arrow to exit', 'GREEN'),
    }
    for i, slide in enumerate(slides[start:start+4]):
        mark = '>' if start + i == index else ' '
        rows[4+i] = ui.line(f'{mark} {i+1}  {slide.title}', 'YELLOW' if mark == '>' else 'WHITE')
    if len(slides) > 4:
        rows[12] = ui.line('Up/down      Change page here')
    if advanced and current.source(True):
        if can_koa and current.source(False):
            rows[14] = ui.line('M            MUCSUFLI / Koala')
        rows[15] = ui.line('V            PAL / A+B / A / B')
    else:
        rows[15] = ui.line('Standard C64 bitmap selected.', 'LTBLUE')
    if not current.photo and current.title in ('1', '2', '3', '4'):
        rows[20] = ui.line('Side 4 - Algorithm / Algotech', 'LTBLUE')
    if error:
        rows[21] = ui.line('File error. Try another picture.', 'YELLOW')
    ui.draw(rows)


def _notice(ui, message):
    ui.reset()
    ui.draw({0: ui.line('MUCSUFLI - Photo gallery', 'CYAN'),
             2: ui.line(message, 'YELLOW'), 4: ui.line('Press a key to return.', 'GREEN')})
    ui.key()


def plugFunction(conn):
    ui = Terminal(conn)
    try:
        can_koa = supports_koala(conn)
        advanced = supports_muc(conn)
        if not (advanced or can_koa):
            return _notice(ui, 'PET64 graphics required.')
        try:
            slides = [s for s in gallery() if (advanced and s.source(True))
                      or (can_koa and s.source(False))]
        except OSError:
            LOG.warning('Cannot open gallery %s', DATA, exc_info=True)
            return _notice(ui, 'Check plugins/muc4_data.')
        if not slides:
            return _notice(ui, 'No compatible images in muc4_data.')
        prefer_muc, index, view = advanced, 0, 0
        help_open, picture_open = True, False
        guide(ui, slides, index, advanced, can_koa, prefer_muc, view)
        while conn.connected:
            key = ui.key()
            if key in ('BACK', 'DEL', 'q'):
                if not picture_open:
                    return
                key = 'i'  # from a picture, back to the guide first
            if key == 'i' or (help_open and len(slides) > 4 and key in ('UP', 'DOWN')):
                if key != 'i':
                    step = 1 if key == 'DOWN' else -1
                    index = ((index // 4 + step) % ((len(slides) + 3) // 4)) * 4
                guide(ui, slides, index, advanced, can_koa, prefer_muc, view)
                help_open, picture_open = True, False
                continue
            if key in ('1', '2', '3', '4'):
                target = index // 4 * 4 + int(key) - 1
                if target >= len(slides):
                    continue
                index = target
            elif key in ('LEFT', 'UP', '-'):
                index = (index - 1) % len(slides)
            elif key in ('RIGHT', 'DOWN', '+', 'ENTER', ' '):
                if not (help_open and key in ('ENTER', ' ')):
                    index = (index + 1) % len(slides)
            elif key == 'm' and advanced and can_koa:
                if not (slides[index].source(True) and slides[index].source(False)):
                    continue
                prefer_muc = not prefer_muc
            elif key == 'v' and advanced and slides[index].source(True):
                prefer_muc = True
                view = (view + 1) % len(VIEWS)
            else:
                continue
            extended = _mode(slides[index], prefer_muc, advanced, can_koa)
            try:
                buf = packet(index + 1, extended, view, slides)
            except (OSError, ValueError, ImportError) as exc:
                LOG.warning('Cannot show %r: %s', slides[index].title, exc)
                guide(ui, slides, index, advanced, can_koa, prefer_muc, view, error=True)
                help_open = picture_open = False  # SPACE skips a damaged file
                continue
            conn.SendStream(buf)
            help_open, picture_open = False, True
    except EndSession:
        pass
    finally:
        if conn.connected:
            ui.reset(leaving=True)
