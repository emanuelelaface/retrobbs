"""JPEG/PNG to OmegaTerm MUCSUFLI v1 or C64 Koala. GPL-3.0.

Each field uses 35 independent high-resolution colour pairs per scanline.
Expanded multicolour sprites sit behind bitmap zeroes. Their groups of four
pixels start two pixels later in field B, even across cell boundaries.
The format has five of them. The first is left empty: OmegaTerm on the C64 then
uses it to hide the grey columns of this video mode, and the border is black.
"""
from itertools import combinations
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

WIDTH, HEIGHT = 280, 184
MAX_BYTES = 32 * 1024 * 1024
MAX_PIXELS = 40_000_000
_FILTER = getattr(Image, 'Resampling', Image)
LANCZOS, BOX, BILINEAR = _FILTER.LANCZOS, _FILTER.BOX, _FILTER.BILINEAR
# VIC-II palette used by OmegaTerm Desktop's MUCSUFLI decoder.
RGB = np.array([list(bytes.fromhex(c)) for c in (
    '000000 ffffff 753d3d 7bb4b4 7d4488 5c985c 343383 cbcc7c '
    '7c552f 523e00 a76f6f 4e4e4e 767676 9fdb9f 6d6cbc a3a3a3'
).split()], dtype=np.float32)
LUMA = np.array([.299, .587, .114], dtype=np.float32)
ORDER = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9],
                  [15, 7, 13, 5]], dtype=np.float32) - 7.5


def _source(path, size):
    """Fit the entire picture in the window. Preserve orientation and alpha."""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError('File exceeds 32 MiB')
    with Image.open(path, formats=('JPEG', 'PNG')) as im:
        if im.width * im.height > MAX_PIXELS:
            raise ValueError('Image exceeds 40 megapixels')
        if im.format == 'JPEG':
            im.draft('RGB', (max(size) * 2,) * 2)
        # Downsample before rotation or alpha compositing to bound working RAM.
        im.thumbnail((max(size) * 2,) * 2, LANCZOS)
        img = ImageOps.exif_transpose(im)
        if 'A' in img.getbands() or 'transparency' in img.info:
            rgba = img.convert('RGBA')
            img = Image.new('RGB', rgba.size)
            img.paste(rgba, mask=rgba.getchannel('A'))
        elif img.mode.startswith('I') and im.format == 'PNG':
            img = img.point(lambda i: i * (1 / 257)).convert('RGB')
        else:
            img = img.convert('RGB')
        return ImageOps.pad(img, size, method=LANCZOS, color='black')


def _target(image, strength):
    # A small ordered luminance dither, identical in both fields.
    pix = np.asarray(image, dtype=np.float32)
    y, x = np.indices(pix.shape[:2])
    return np.clip(pix + strength * ORDER[y % 4, x % 4, None], 0, 255)


def _cost(pixels, palette):
    """Squared colour error, with extra weight on luminance. Work in strips."""
    out = np.empty((len(pixels), len(palette)), dtype=np.float32)
    for start in range(0, len(pixels), 2048):
        chunk = pixels[start:start+2048]
        r, g, b = [chunk[:, k, None] - palette[None, :, k] for k in range(3)]
        y = .299*r + .587*g + .114*b
        out[start:start+len(chunk)] = .30*r*r + .52*g*g + .18*b*b + y*y
    return out


# 136 distinct blends, including the 16 solid colours. The alternating display
# should not use bright/dark flashes just to obtain a better mean colour.
A, B = np.triu_indices(16)
MIX = np.sqrt((RGB[A]**2 + RGB[B]**2) / 2)
DY = np.abs((RGB[A] - RGB[B]) @ LUMA)
FLICKER = (.040*DY**2 + .0032*((RGB[A] - RGB[B])**2).sum(1)
           + 1.25*np.maximum(DY-92, 0)**2)
PAIR = np.empty((16, 16), dtype=np.uint8)
PAIR[A, B] = PAIR[B, A] = np.arange(len(A))


def _seed(cost):
    """Find two representative blends per 8-pixel strip to start the search."""
    cand = np.column_stack((cost.argmin(2), cost.sum(1).argmin(1)))
    err = np.take_along_axis(cost, cand[:, None, :], axis=2)
    left, right = np.triu_indices(cand.shape[1], 1)
    # Work with just the nine candidates instead of all 9,180 blend pairs.
    loss = np.minimum(err[:, :, left], err[:, :, right]).sum(axis=1)
    pick = loss.argmin(1)
    n = np.arange(len(cost))
    i, j = left[pick], right[pick]
    idx = np.where(err[n, :, i] <= err[n, :, j],
                   cand[n, i, None], cand[n, j, None])
    # Alternate the brighter phase horizontally AND vertically, so that
    # a large patch of constant colour does not flash as a whole.
    lo, hi = A[idx], B[idx]
    checker = (np.arange(8)[None, :] + n[:, None] // 35) % 2 == 1
    flip = ((RGB[lo] - RGB[hi]) @ LUMA > 0) ^ checker
    return np.where(flip, hi, lo).astype(np.uint8)


def _inks(cost, under=None):
    """Solve all 120 bitmap pairs per cell, optionally with fixed sprites."""
    # Cost is [cell, dot, ink]. A sprite can show through a zero bit only.
    if under is None:
        free = cost
        fixed = cost.sum(1)    # used only to orient the foreground
    else:
        active = under >= 0
        spr = np.take_along_axis(cost, under.clip(0)[:, :, None], axis=2)
        fixed = (np.minimum(cost, spr) * active[:, :, None]).sum(1)
        free = cost * ~active[:, :, None]
    table = np.ascontiguousarray(free.transpose(2, 1, 0))
    best = np.full(len(cost), np.inf, np.float32)
    fg = np.zeros(len(cost), np.uint8)
    bg = fg.copy()
    for a, b in combinations(range(16), 2):
        loss = np.minimum(table[a], table[b]).sum(0)
        if under is not None:
            loss += np.minimum(fixed[:, a], fixed[:, b])
        improve = loss < best
        best[improve], fg[improve], bg[improve] = loss[improve], a, b
    row = np.arange(len(cost))
    swap = fixed[row, fg] > fixed[row, bg]
    fg[swap], bg[swap] = bg[swap], fg[swap]
    return fg, bg


def _sprites(cost, fg, bg, phase):
    """Pick two global inks and one per sprite by marginal error reduction."""
    start = 8 + 2 * phase
    window = slice(start, start + 240)
    first = np.take_along_axis(cost, fg[:, None, None], axis=2)
    second = np.take_along_axis(cost, bg[:, None, None], axis=2)
    # Retain precise per-dot foreground choices in a four-dot sprite group.
    gain = np.minimum(first, second) - np.minimum(first, cost)
    gain = gain.reshape(HEIGHT, WIDTH, 16)[:, window].reshape(HEIGHT, 5, 12, 4, 16)
    gain = gain.sum(3).clip(0)
    gain[:, 0] = 0  # keep the first sprite empty
    shared = []
    rest = gain
    for _ in range(2):
        ink = int(rest.sum((0, 1, 2)).argmax())
        shared.append(ink)
        rest = np.maximum(0, rest - rest[..., ink, None])
    local = rest.sum((0, 2)).argmax(1)
    # Two-bit sprite codes 0,1,2,3 mean transparent, shared 0, local, shared 1.
    choices = np.column_stack((np.full(5, shared[0]), local, np.full(5, shared[1])))
    gains = np.take_along_axis(gain, choices[None, :, None, :], axis=3)
    codes = np.where(gains.max(3) > .01, 1 + gains.argmax(3), 0).astype(np.uint8)
    table = np.column_stack((np.full(5, -1), choices))
    chosen = table[np.arange(5)[None, :, None], codes]
    under = np.full((HEIGHT, WIDTH), -1, dtype=np.int16)
    under[:, window] = np.repeat(chosen.reshape(HEIGHT, 60), 4, axis=1)
    sprite = (codes.reshape(HEIGHT, 15, 4) << np.array([6, 4, 2, 0], np.uint8)).sum(2)
    return bytes(shared + local.tolist()), sprite.astype(np.uint8), under.reshape(-1, 8)


def _field(errors, phase):
    """Solve one bitmap, given the error of each ink on each dot."""
    fg, bg = _inks(errors)
    palette, sprites, under = _sprites(errors, fg, bg, phase)
    fg, bg = _inks(errors, under)
    zero = np.where(under < 0, bg[:, None], under).astype(np.uint8)
    ink = np.take_along_axis(errors, fg[:, None, None], axis=2)[:, :, 0]
    paper = np.take_along_axis(errors, zero[:, :, None], axis=2)[:, :, 0]
    bitmap = ink < paper
    pixels = np.where(bitmap, fg[:, None], zero)
    attrs = ((fg << 4) | bg).reshape(HEIGHT, 35)
    return pixels, palette, attrs, np.packbits(bitmap, axis=1).reshape(HEIGHT, 35), sprites


def _diffuse(image):
    # Local error diffusion stops at every four dots. Short, alternating
    # runs reduce banding while limiting colour bleed around hard edges.
    target = _target(image, 1.1)
    target[1::2] = target[1::2, ::-1].copy()
    runs = target.reshape(-1, 4, 3)
    for k in range(3):
        values = runs[:, k]
        errors = _cost(values, MIX)
        errors += FLICKER
        residual = values - MIX[errors.argmin(1)]
        runs[:, k + 1] += .80 * residual.clip(-32, 32)
    target[1::2] = target[1::2, ::-1].copy()
    # Pure black borders and transparent pixels must stay black.
    flat = np.asarray(image)
    target[flat.max(2) == 0] = 0
    target[flat.min(2) == 255] = 255
    return target.clip(0, 255)


def _muc(image):
    target = _diffuse(image)
    cost = _cost(target.reshape(-1, 3), MIX)
    cost += FLICKER
    cost = cost.reshape(-1, 8, len(MIX))
    # Optimize each bitmap against the other field's actual per-pixel colours.
    a = _field(np.take_along_axis(cost, PAIR[_seed(cost)], axis=2), 0)
    b = _field(np.take_along_axis(cost, PAIR[a[0]], axis=2), 1)
    return _pack(a, b)


def _pack(a, b):
    rows = np.hstack((a[2], b[2], a[3], b[3], a[4], b[4]))
    # The receiver consumes lines centre-out, in the order 91,92,90,93,...
    order = np.column_stack((np.arange(91, -1, -1), np.arange(92, 184))).ravel()
    return a[1] + b[1] + rows[order].tobytes()


def paint(dots):
    """One native file from 184 rows of 280 VIC-II colour numbers.

    Both fields show the same dots, so the picture stands still. Only a strip
    of eight dots with three or more colours may need a compromise.
    """
    errors = _cost(RGB[np.asarray(dots)].reshape(-1, 3), RGB).reshape(-1, 8, 16)
    return _pack(_field(errors, 0), _field(errors, 1))


def screen(image):
    """One native file from charts and text on a computer screen.

    A photo conversion would blur and dither them. Here each dot takes one of
    the page's own colours, and thin strokes win over the areas around them.
    """
    page = np.asarray(image.convert('RGB')).astype(np.int32)
    codes, page, count = np.unique(page @ (65536, 256, 1), return_inverse=True,
                                   return_counts=True)
    colours = np.stack((codes >> 16, codes >> 8 & 255, codes & 255), 1)
    main = colours[np.argsort(-count, kind='stable')[:16]]
    nearest = ((colours[:, None] - main) ** 2).sum(2).argmin(1)
    page = nearest[page].reshape(image.height, image.width)
    share, around = [], []
    for k in range(len(main)):
        # BOX assigns each source pixel to a single dot. Lines never vanish.
        part = Image.fromarray((page == k).astype(np.float32)).resize((WIDTH, HEIGHT), BOX)
        share.append(np.asarray(part))
        around.append(np.asarray(part.resize((WIDTH//8, HEIGHT//8), BOX).resize(part.size, BILINEAR)))
    share, around = np.stack(share), np.stack(around)
    paper = around.argmax(0)[None]
    np.put_along_axis(share, paper, 0, 0)
    ink = (share * (1 - around)).argmax(0)[None]
    dots = np.where(np.take_along_axis(share, ink, 0) > .4, ink, paper)[0]
    # Greys stay grey. The plain distance would tint them green or brown.
    main = main.astype(np.float32)
    hue = [(c[:, :2] - c[:, 1:]) for c in (main, RGB)]
    error = _cost(main, RGB) + .5 * ((hue[0][:, None] - hue[1]) ** 2).sum(2)
    return paint(error.argmin(1)[dots])


def _koala(image):
    # Koala has 160 double-width dots per row, arranged in 40 x 25 cells.
    pix = _target(image.resize((160, 200), LANCZOS), 2.8)
    cells = pix.reshape(25, 8, 40, 4, 3).transpose(0, 2, 1, 3, 4)
    cost = _cost(cells.reshape(-1, 3), RGB).reshape(1000, 32, 16)
    table = np.ascontiguousarray(cost.transpose(2, 1, 0))
    best = np.full(1000, np.inf, dtype=np.float32)
    pens = np.zeros((1000, 4), dtype=np.uint8)
    for a, b, c in combinations(range(1, 16), 3):
        loss = np.minimum(np.minimum(table[0], table[a]), np.minimum(table[b], table[c])).sum(0)
        better = loss < best
        pens[better, 1:] = (a, b, c)
        best[better] = loss[better]
    options = np.take_along_axis(cost, pens[:, None, :], axis=2)
    dots = options.argmin(2).astype(np.uint8).reshape(8000, 4)
    bitmap = (dots << np.array([6, 4, 2, 0], np.uint8)).sum(1).astype(np.uint8)
    screen = (pens[:, 1] << 4) | pens[:, 2]
    return b'\x00\x60' + bitmap.tobytes() + screen.tobytes() + pens[:, 3].tobytes() + b'\0'


def convert(path, extended=True):
    """Return one complete native file. Never write into the gallery."""
    try:
        if extended:
            return _muc(_source(path, (WIDTH, HEIGHT)))
        return _koala(_source(path, (320, 200)))
    except (Image.DecompressionBombError, SyntaxError, OverflowError) as exc:
        raise ValueError('Invalid or oversized local image') from exc
