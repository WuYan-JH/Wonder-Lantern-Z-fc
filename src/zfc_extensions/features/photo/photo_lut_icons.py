"""Build two-digit Nikon i-menu masks with the existing LUT digit glyphs."""
import struct
import zlib
from functools import lru_cache


@lru_cache(maxsize=10)
def _rows(png):
    # The ten source masks are 88x32 grayscale with one IDAT each.
    if struct.unpack_from('>IIBBBBB', png, 16) != (88, 32, 8, 0, 0, 0, 0):
        raise ValueError('Unexpected Photo LUT digit mask format')
    at = png.index(b'IDAT')
    size, = struct.unpack_from('>I', png, at - 4)
    raw = zlib.decompress(png[at + 4:at + 4 + size])
    if len(raw) != 89 * 32:
        raise ValueError('Incomplete Photo LUT digit mask')
    rows = []
    prev = bytes(88)
    for y in range(32):
        kind = raw[y * 89]
        row = bytearray(88)
        for x in range(88):
            a, b, c = row[x - 1] if x else 0, prev[x], prev[x - 1] if x else 0
            p = a + b - c
            paeth = min((a, b, c), key=lambda v: abs(p - v))
            offset = (0, a, b, (a + b) // 2, paeth)[kind]
            row[x] = (raw[y * 89 + 1 + x] + offset) & 255
        rows.append(bytes(row))
        prev = row
    return tuple(rows)


def _chunk(tag, data):
    return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))


@lru_cache(maxsize=100)
def numbered_mask(number, icon_file):
    """Existing 0..16 retain their original masks. Zero is the last digit of 10."""
    if not 17 <= number <= 99:
        raise ValueError('Expected a two-digit LUT index above 16')
    tens, units = divmod(number, 10)
    left = _rows(icon_file(f'plut_{tens}'))
    right = _rows(icon_file(f'plut_{units or 10}'))
    x = 42 if not units else 33
    end = 42 if tens == 1 else 48
    raw = b''.join(b'\0' + a[:end] + b[x:x + 15] + bytes(88 - end - 15)
                   for a, b in zip(left, right))
    return (b'\x89PNG\r\n\x1a\n' + _chunk(b'IHDR', struct.pack('>IIBBBBB', 88, 32, 8, 0, 0, 0, 0))
            + _chunk(b'IDAT', zlib.compress(raw, 9)) + _chunk(b'IEND', b''))
