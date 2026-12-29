"""Frame the 160x152 multicolour picture in the 24 unused lines at either end."""
from functools import lru_cache

# Five-pixel glyphs in the multicolour grid. Only used in the margins.
LETTERS = {
    'A': (14,17,17,31,17,17,17), 'C': (14,17,16,16,16,17,14),
    'E': (31,16,16,30,16,16,31), 'H': (17,17,17,31,17,17,17),
    'I': (14,4,4,4,4,4,14), 'N': (17,25,25,21,19,19,17),
    'O': (14,17,17,17,17,17,14), 'P': (30,17,17,30,16,16,16),
    'S': (15,16,16,14,1,1,30), 'T': (31,4,4,4,4,4,4),
    'U': (17,17,17,17,17,17,14), 'W': (17,17,17,21,21,21,10),
    ' ': (0,)*7,
}


@lru_cache(maxsize=2)
def margin(title):
    # 01 = black, 10 = gold or cyan, 11 = secondary rule colour.
    buf = bytearray([85])*960
    def point(x, y, colour):
        i = 320*(y//8) + 8*(x//4) + (y%8)
        shift = 6 - 2*(x%4)
        buf[i] = (buf[i] & ~(3<<shift)) | (colour<<shift)

    def label(text, left, top, scale=1, ink=2):
        for j, ch in enumerate(text):
            for row, bits in enumerate(LETTERS[ch]):
                for k in range(5):
                    if bits & (16>>k):
                        for line in range(scale):
                            point(left+j*6+k, top+row*scale+line, ink)

    if title:
        label('THE PAWN', 56, 5, 2)
        for x in range(3, 43):
            for pos in (x, 159-x):
                point(pos, 11, 3)
                point(pos, 12, 3)
        for x in (47,112):
            for y in range(8):
                size = min(y,7-y)*2//3
                for xx in range(x-size, x+size+1):
                    point(xx, 8+y, 2)
    else:
        label('SPACE', 36, 8)
        label('CONTINUE', 78, 8, ink=3)
        for i in range(4):
            point(70+i, 8+i, 2)
            point(70+i, 14-i, 2)
    return bytes(buf), bytes([7 if title else 3])*120, bytes([9 if title else 1])*120


def framed(data):
    top, bottom = margin(True), margin(False)
    raw = (data[2:8002], data[8002:9002], data[9002:10002])
    return [top[k] + plane[len(top[k]):-len(bottom[k])] + bottom[k]
            for k, plane in enumerate(raw)]
