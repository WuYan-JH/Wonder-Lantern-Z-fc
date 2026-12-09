"""Stock Nikon Z fc C 1.81 CJK UI fonts: character coverage and glyph outlines."""
import json
import struct
from dataclasses import dataclass, field
from functools import lru_cache
from importlib.resources import files

FONT_TABLE_LITERAL = 0x1044B0B8
FONT_TABLE = 0x109F8474
FONT_COUNT = 24
FONT_SIZES_LITERAL = 0x1044B0BC
FONT_SIZES = 0x109F84D4
HANT_FONT, HANS_FONT = 0, 2
CJK_FONTS = (HANT_FONT, HANS_FONT)
UNIFIED_CJK_FONTS = (0, 1, 2, 3)
STOCK_PRESERVED_CHARS = (' ', '\xa0', '\ue78d', '\ue78e', '\ue78f', '\ue790', '\ue791', '\ue793')
_EMPTY_GSUB = bytes.fromhex('00010000000a000c000e000000000000')
EXTRA_GLYPHS = 'zfc_181_extra_glyphs.json'
_HEADER = 0x40
_MAX_HEADER = 0x80
HAS_OUTLINE = 0x0002
COMPOSITE = 0x0008
ADVANCE_SHIFT = 7
VERTICAL_SHIFT = 5
EXTRA_INT16 = 0x0200
NO_VERTICAL = 0x0400


def font_address(image, font):
    if image.words(FONT_TABLE_LITERAL, 1)[0] != FONT_TABLE:
        raise ValueError('Unexpected stock Z fc font table reference')
    address, = image.words(FONT_TABLE + font * 4, 1)
    header = image.read(address, _MAX_HEADER)
    if header[:4] != b'hif\x01' or header[6] != 6:
        raise ValueError(f'Font {font} is not a mapped hif font')
    return address, header


def character_map(image, font):
    address, header = font_address(image, font)
    sections, length = struct.unpack_from('<HI', header, _HEADER)
    descriptors = 5 * (sections - 1)
    if not 2 <= sections <= 8 or length != descriptors + 6:
        raise ValueError(f'Unexpected font {font} section descriptors')
    cursor = _HEADER + 6 + descriptors
    count, = struct.unpack_from('<H', header, cursor)
    entries = list(struct.iter_unpack('<3H', image.read(address + cursor + 2, count * 6)))
    previous = -1
    for first, _glyph, run in entries:
        if first <= previous:
            raise ValueError(f'Font {font} character map is not sorted')
        previous = first + max(run, 1) - 1
    return entries


def font_ranges(image, font):
    return [(first, run) for first, _glyph, run in character_map(image, font) if run]


def default_advances(image, font):
    """Advance widths selected by glyph flag values 0..2."""
    return struct.unpack_from('<3h', font_address(image, font)[1], 0x18)


def glyph_addresses(image, font):
    """{glyph id: record address} from the font's glyph index."""
    address, header = font_address(image, font)
    index, data = struct.unpack_from('<II', header, 0x2C)
    cursor = address + index
    ranges, = struct.unpack('<H', image.read(cursor, 2))
    cursor += 2
    glyphs = {}
    for _ in range(ranges):
        first, base, count = struct.unpack('<HIH', image.read(cursor, 8))
        offsets = struct.unpack(f'<{count}H', image.read(cursor + 8, count * 2))
        cursor += 8 + count * 2
        for i, offset in enumerate(offsets):
            if offset or i == 0:
                glyphs[first + i] = address + data + base + offset
    return glyphs


@dataclass
class Glyph:
    flags: int
    contours: list = field(default_factory=list)
    advance: int = None
    vertical: int = None
    size: tuple = None
    x_min: int = None
    y_max: int = None
    bearings: tuple = None
    extra: int = None


def decode_glyph(raw, offset=0):
    def take(fmt):
        nonlocal offset
        values = struct.unpack_from(fmt, raw, offset)
        offset += struct.calcsize(fmt)
        return values if len(values) > 1 else values[0]
    flags = take('<H')
    if flags & COMPOSITE:
        raise ValueError('Composite glyph records are not supported')
    glyph = Glyph(flags)
    contours = take('<H') if flags & HAS_OUTLINE else 0
    if (flags >> ADVANCE_SHIFT) & 3 == 3:
        glyph.advance = take('<h')
    if (flags >> VERTICAL_SHIFT) & 3 == 3:
        glyph.vertical = take('<h')
    width, height, glyph.x_min, glyph.y_max = take('<HHhh')
    glyph.size = (width, height)
    if not flags & NO_VERTICAL:
        glyph.bearings = take('<hh')
    if flags & EXTRA_INT16:
        glyph.extra = take('<h')
    if not contours:
        return glyph, offset
    points = take('<H')
    ends = [take('<H' if points > 0xFF else '<B') for _ in range(contours - 1)] + [points - 1]
    on_curve = [raw[offset + i // 8] >> (i % 8) & 1 for i in range(points)]
    offset += (points + 7) // 8
    count = take('<H')
    descriptors = raw[offset:offset + count]
    offset += count
    x = y = 0
    flat, remaining, descriptor = [], 0, iter(descriptors)
    for bit in on_curve:
        if not remaining:
            kind = next(descriptor)
            remaining = (kind & 0x3F) + 1
        x += take('<b' if kind & 0x80 else '<h')
        y += take('<b' if kind & 0x40 else '<h')
        flat.append((x, y, bit))
        remaining -= 1
    if remaining or next(descriptor, None) is not None:
        raise ValueError('Glyph descriptors do not match its point count')
    starts = [0] + [end + 1 for end in ends[:-1]]
    glyph.contours = [flat[start:end + 1] for start, end in zip(starts, ends)]
    return glyph, offset


def encode_glyph(glyph):
    flags = glyph.flags
    out = bytearray(struct.pack('<H', flags))
    if flags & HAS_OUTLINE:
        out += struct.pack('<H', len(glyph.contours))
    if (flags >> ADVANCE_SHIFT) & 3 == 3:
        out += struct.pack('<h', glyph.advance)
    if (flags >> VERTICAL_SHIFT) & 3 == 3:
        out += struct.pack('<h', glyph.vertical)
    out += struct.pack('<HHhh', *glyph.size, glyph.x_min, glyph.y_max)
    if not flags & NO_VERTICAL:
        out += struct.pack('<hh', *glyph.bearings)
    if flags & EXTRA_INT16:
        out += struct.pack('<h', glyph.extra)
    if not glyph.contours:
        return bytes(out)
    flat = [point for contour in glyph.contours for point in contour]
    out += struct.pack('<H', len(flat))
    end = -1
    for contour in glyph.contours[:-1]:
        end += len(contour)
        out += struct.pack('<H' if len(flat) > 0xFF else '<B', end)
    bits = bytearray((len(flat) + 7) // 8)
    for i, (_x, _y, on) in enumerate(flat):
        bits[i // 8] |= bool(on) << (i % 8)
    out += bits
    deltas, x, y = [], 0, 0
    for px, py, _on in flat:
        deltas.append((px - x, py - y))
        x, y = px, py
    kinds = [(0x80 if -128 <= dx <= 127 else 0) | (0x40 if -128 <= dy <= 127 else 0) for dx, dy in deltas]
    descriptors, i = bytearray(), 0
    while i < len(kinds):
        j = i
        while j < len(kinds) and kinds[j] == kinds[i] and j - i < 64:
            j += 1
        descriptors.append(kinds[i] | (j - i - 1))
        i = j
    out += struct.pack('<H', len(descriptors)) + descriptors
    for (dx, dy), kind in zip(deltas, kinds):
        out += struct.pack('<b' if kind & 0x80 else '<h', dx) + struct.pack('<b' if kind & 0x40 else '<h', dy)
    return bytes(out)


def font_blob(image, font):
    address, _header = font_address(image, font)
    if image.words(FONT_SIZES_LITERAL, 1)[0] != FONT_SIZES:
        raise ValueError('Unexpected stock Z fc font size table reference')
    size, = image.words(FONT_SIZES + font * 4, 1)
    return image.read(address, size)


def _runs(mapping):
    entries = []
    for cp in sorted(mapping):
        if entries and entries[-1][0] + entries[-1][2] == cp and entries[-1][1] + entries[-1][2] == mapping[cp]:
            first, glyph, run = entries[-1]
            entries[-1] = (first, glyph, run + 1)
        else:
            entries.append((cp, mapping[cp], 1))
    return entries


def _extract_stock_records(blob, code_points):
    index, data = struct.unpack_from('<II', blob, 0x2C)
    sections, _length = struct.unpack_from('<HI', blob, _HEADER)
    primary = _HEADER + 6 + 5 * (sections - 1)
    count, = struct.unpack_from('<H', blob, primary)
    cmap = list(struct.iter_unpack('<3H', blob[primary + 2:primary + 2 + 6 * count]))
    cp_to_gid = {cp: g + cp - first for first, g, run in cmap for cp in range(first, first + run)}
    ranges, = struct.unpack_from('<H', blob, index)
    cursor, gid_to_off = index + 2, {}
    for _ in range(ranges):
        first, base, span = struct.unpack_from('<HIH', blob, cursor)
        offsets = struct.unpack_from(f'<{span}H', blob, cursor + 8)
        cursor += 8 + 2 * span
        for i, off in enumerate(offsets):
            if off or i == 0:
                gid_to_off[first + i] = data + base + off
    def raw_record(gid):
        start = gid_to_off[gid]
        _glyph, end = decode_glyph(blob, start)
        return blob[start:end]
    kept = {}
    for cp in code_points:
        if cp in cp_to_gid and cp_to_gid[cp] in gid_to_off:
            kept[cp] = raw_record(cp_to_gid[cp])
    return raw_record(0), kept


def build_font(template_blob, glyphs, *, keep_stock_chars=STOCK_PRESERVED_CHARS):
    template_blob = bytes(template_blob)
    if template_blob[:4] != b'hif\x01' or template_blob[6] != 6:
        raise ValueError('Template is not a mapped hif font')
    keep_cps = [ord(c) if isinstance(c, str) else c for c in keep_stock_chars]
    notdef_raw, stock_kept = _extract_stock_records(template_blob, keep_cps)

    combined = dict(stock_kept)
    for cp, val in glyphs.items():
        if cp not in stock_kept:
            combined[cp] = val if isinstance(val, (bytes, bytearray)) else encode_glyph(val)

    records = bytearray(notdef_raw)
    groups = [[0, 0, [0]]]
    mapping = {}
    for gid, cp in enumerate(sorted(combined), start=1):
        rec = combined[cp]
        if len(records) - groups[-1][1] > 0xFFFF:
            groups.append([gid, len(records), []])
        groups[-1][2].append(len(records) - groups[-1][1])
        records += rec
        mapping[cp] = gid

    if len(combined) + 1 > 0xFFFF or len(groups) > 0xFFFF:
        raise ValueError('Too many glyphs for format-6 hif font')

    entries = [(0, 0, 0)] + _runs({cp: g for cp, g in mapping.items() if cp})
    if len(entries) > 0xFFFF:
        raise ValueError('Too many character map entries')

    cmap = struct.pack('<H', len(entries)) + b''.join(struct.pack('<3H', *e) for e in entries)
    sec_dir_len = 6 + 5
    tag128_off = sec_dir_len + len(cmap)
    sec_dir = struct.pack('<HIBI', 2, sec_dir_len, 128, tag128_off)
    tag128_body = b'\x00\x00'

    index_off = _HEADER + len(sec_dir) + len(cmap) + len(tag128_body)
    index_body = struct.pack('<H', len(groups)) + b''.join(
        struct.pack('<HIH', first, start, len(offsets)) + struct.pack(f'<{len(offsets)}H', *offsets)
        for first, start, offsets in groups
    )
    features_off = index_off + len(index_body)
    data_off = features_off + len(_EMPTY_GSUB)

    header = bytearray(template_blob[:_HEADER])
    struct.pack_into('<II', header, 0x2C, index_off, data_off)
    struct.pack_into('<I', header, 0x3C, features_off)
    return bytes(header) + sec_dir + cmap + tag128_body + index_body + _EMPTY_GSUB + bytes(records)


@lru_cache(maxsize=None)
def coverage(font, extended=True):
    data = json.loads(files(__package__).joinpath('zfc_181_fonts.json').read_text(encoding='utf-8'))
    stock = frozenset(cp for first, run in data['fonts'][str(font)] for cp in range(first, first + run))
    return stock | frozenset(map(ord, extra_glyphs(font))) if extended else stock


@lru_cache(maxsize=None)
def extra_glyphs(font):
    data = json.loads(files(__package__).joinpath(EXTRA_GLYPHS).read_text(encoding='utf-8'))
    fonts = data['fonts']
    if 'unified' in fonts and (font == 'unified' or font in UNIFIED_CJK_FONTS):
        return fonts['unified']
    return fonts.get(str(font), {})


def missing_glyphs(text, font, extended=True):
    covered = coverage(font, extended)
    return ''.join(dict.fromkeys(ch for ch in text if ord(ch) not in covered))
