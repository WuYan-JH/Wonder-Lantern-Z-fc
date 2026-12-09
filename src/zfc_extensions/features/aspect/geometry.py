"""Photo aspect geometry calculation and per-profile shadow table builder for Nikon Z fc C 1.81.

All Z fc C 1.81 geometry table addresses (+0x1145D0 relative to Z30 C 1.20) are
verified byte-for-byte against unpacked/zfc_eg.bin.
"""
import struct

from ...plan import Plan

PROFILES = {'4-3': (4, 3), '5-4': (5, 4), '2-1': (2, 1),
            '235-100': (235, 100), '239-100': (239, 100), '65-24': (65, 24)}
DX = ((5568, 3712), (4176, 2784), (2784, 1856))

# Verified Z fc C 1.81 ROM geometry table addresses (exact match at +0x1145D0 vs Z30)
AREA_OFFSET_2 = 0x116B9324     # Z30 0x115A4D54
OUTPUT_SIZES_2 = 0x116B9384    # Z30 0x115A4DB4
INTERNAL_LARGE_A = 0x116B9348  # Z30 0x115A4D78
INTERNAL_LARGE_B = 0x116B93C0  # Z30 0x115A4DF0
CROP_DX = 0x116B93F0           # Z30 0x115A4E20
CROP_169 = 0x116B9408          # Z30 0x115A4E38
EDGES_DX = 0x116B9468          # Z30 0x115A4E98
EDGES_169 = 0x116B9480         # Z30 0x115A4EB0
TRIM_NORMAL_2 = 0x11686400     # Z30 0x11571E30
TRIM_ALT_2 = 0x116863C4        # Z30 0x11571DF4


def nearest8(numerator, denominator, maximum):
    low = numerator // (denominator * 8) * 8
    high = low + 8
    return high if high <= maximum and high * denominator - numerator < numerator - low * denominator else low


def dimensions(p, q):
    if p <= 0 or q <= 0:
        raise ValueError('Positive ratio required')
    result = []
    for width, height in DX:
        if width * q >= height * p:
            width = nearest8(height * p, q, width)
        else:
            height = nearest8(width * q, p, height)
        if not width or not height:
            raise ValueError('Ratio is too extreme')
        result.append((width, height))
    return result


def preview_dimensions(width, height, box):
    max_w, max_h = box

    def nearest4(numerator, denominator, maximum):
        low = numerator // (denominator * 4) * 4
        high = low + 4
        return high if high <= maximum and high * denominator - numerator < numerator - low * denominator else low

    if max_w * height <= max_h * width:
        return max_w, nearest4(max_w * height, width, max_h)
    return nearest4(max_h * width, height, max_w), max_h


STOCK_RAW_PLANES = {
    'dx': dict(large=(5600, 3728), reduced=(4200, 2796), origin=(0, 0)),
    '16:9': dict(large=(5600, 3144), reduced=(4200, 2358), origin=(0, 292)),
}


def raw_plane(profile):
    p, q = PROFILES[profile]
    return STOCK_RAW_PLANES['dx' if p * 2 < q * 3 else '16:9']


def build_trial(stock, profile, stock_raw_plane=True):
    p, q = PROFILES[profile]
    sizes = dimensions(p, q)
    width, height = sizes[0]
    medium_w, medium_h = sizes[1]
    x, y = (5568 - width) // 2, (3712 - height) // 2
    plan = Plan(stock)
    edits = []

    def pair(address, value, label):
        before = plan.image.read(address, 4)
        after = struct.pack('<2H', *value)
        if before != after:
            plan.edit(address, after, 'Aspect research: ' + label, before)
            edits.append({'address': hex(address), 'before': list(struct.unpack('<2H', before)),
                          'after': list(value), 'purpose': label})

    narrow = p * 2 < q * 3
    source_crop = CROP_DX if narrow else CROP_169
    source_edges = EDGES_DX if narrow else EDGES_169
    source_sizes = DX if narrow else ((5568, 3128), (4176, 2344), (2784, 1560))
    plane = raw_plane(profile)
    if stock_raw_plane:
        origin = plane['origin']
        large, reduced = plane['large'], plane['reduced']
    else:
        origin = (x, y)
        large = (width + 32, height + 16)
        reduced = (medium_w + 24, medium_h + (12 if narrow else 14))

    pair(AREA_OFFSET_2, origin, 'internal area offset')
    for i, wh in enumerate(sizes):
        pair(OUTPUT_SIZES_2 + i * 4, wh, f'output size {i}')
    for table in (INTERNAL_LARGE_A, INTERNAL_LARGE_B):
        pair(table, large, 'internal large dimensions')
        pair(table + 8, reduced, 'internal reduced dimensions')

    dx, dy = x - origin[0], y - origin[1]
    descriptor_edges = []
    for i in range(6):
        original = struct.unpack('<2H', plan.image.read(source_crop + i * 4, 4))
        index = 0 if i < 3 else 1
        delta = tuple(a - b for a, b in zip(sizes[index], source_sizes[index]))
        pair(CROP_169 + i * 4, tuple(a + b for a, b in zip(original, delta)), f'crop variant {i}')
        edge_x, edge_y = struct.unpack('<2H', plan.image.read(source_edges + i * 4, 4))
        pair(EDGES_169 + i * 4, (edge_x, edge_y + dy), f'crop edge variant {i}')
        descriptor_edges.append((edge_x + dx, edge_y + dy))

    for i in range(3):
        pair(TRIM_NORMAL_2 + i * 4, (x, 0), f'normal horizontal trim {i}')
        alternate = TRIM_ALT_2 + i * 4
        native_y = struct.unpack('<2H', plan.image.read(alternate, 4))[1]
        pair(alternate, (x, native_y), f'alternate horizontal trim {i}')

    candidate, report = plan.finish()
    report.update(
        profile=profile, ratio=[p, q], target_jpeg_wh=sizes,
        target_large_in_dx_xywh=[x, y, width, height], geometry_edits=edits,
        raw_plane_wh=list(large), raw_origin_xy=list(origin),
        stock_raw_plane=stock_raw_plane,
        descriptor_edges=[list(v) for v in descriptor_edges],
    )
    return candidate, report
