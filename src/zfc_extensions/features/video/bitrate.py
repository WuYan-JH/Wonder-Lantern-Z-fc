"""Raise movie bitrates, lift slow-motion limit (3 -> 25 min + FAT32/exFAT), and unlock 125-min video on Z fc C 1.81.

Verified on Z fc C 1.81:
  - Bitrate mode table: 0x10717144 (30 records x 28 B, 100% identical layout to Z30);
    sole writable code literal: 0x10354508 (RAM table copy in --card mode).
  - Slow-motion limit: 0x102A0470 (180,000 ms -> 1,500,000 ms = 25 min, camera-verified).
  - Slow-motion FAT32 8-file unlock: 0x102A02B6 (12d0 -> 00bf).
  - Slow-motion exFAT single large file unlock: 0x1029F562 (59b9 -> 00bf).
  - Regular video 125-min unlock (Z fc stock is 29:59 vs Z30 native 125:00):
    * Engine limit: 0x1029E088 (0x001B6F71 -> 0x00726CF9 = 7,499,001 ms)
    * Duration table: 0x116DB894 (520 B, 84 entries 1,799,000 -> 7,500,000 ms);
      sole writable code literal: 0x102A0474 (RAM table copy in --card mode!).
"""
import struct

BITRATES_MBPS = {
    '4K 30p HIGH': (200, 168),
    '4K 25p HIGH': (200, 168),
    '4K 24p HIGH': (200, 168),
    '1080 60p HIGH': (108, 90),
    '1080 50p HIGH': (108, 90),
    '1080 30p HIGH': (72, 60),
    '1080 25p HIGH': (72, 60),
    '1080 24p HIGH': (72, 60),
}
STOCK_MBPS = {
    '4K 30p HIGH': (144, 120), '4K 30p NORM': (72, 60),
    '4K 25p HIGH': (144, 120), '4K 25p NORM': (72, 60),
    '4K 24p HIGH': (144, 120), '4K 24p NORM': (72, 60),
    '1080 60p HIGH': (56, 48), '1080 60p NORM': (28, 24),
    '1080 50p HIGH': (56, 48), '1080 50p NORM': (28, 24),
    '1080 30p HIGH': (28, 24), '1080 30p NORM': (14, 12),
    '1080 25p HIGH': (28, 24), '1080 25p NORM': (14, 12),
    '1080 24p HIGH': (28, 24), '1080 24p NORM': (14, 12),
    '1080 120p HIGH': (144, 120), '1080 120p NORM': (72, 60),
    '1080 100p HIGH': (144, 120), '1080 100p NORM': (72, 60),
    '1080 30p x4 slow HIGH': (144, 120), '1080 30p x4 slow NORM': (72, 60),
    '1080 25p x4 slow HIGH': (144, 120), '1080 25p x4 slow NORM': (72, 60),
    '1080 24p x5 slow HIGH': (144, 120), '1080 24p x5 slow NORM': (72, 60),
}
RECORDS = dict(zip(STOCK_MBPS, list(range(20)) + list(range(24, 30))))
MODE_TABLE = 0x10717144
MODE_RECORDS = 30
MODE_LITERAL = 0x10354508
RECORD = 0x1C
RATES = 0x14
CEILING_MBPS = 400

SLOW_LIMIT_MS = 1500000
NOP = bytes.fromhex('00bf')
SLOW_EDITS = (
    (0x102A0470, struct.pack('<I', SLOW_LIMIT_MS), 'Slow-motion length limit (3 -> 25 min)', struct.pack('<I', 180000)),
    (0x102A02B6, NOP, 'Slow-motion FAT32 8-file count unlock', bytes.fromhex('12d0')),
    (0x1029F562, NOP, 'Slow-motion exFAT single large file unlock', bytes.fromhex('59b9')),
)

DURATION_ENGINE_SITE = 0x1029E088
DURATION_ENGINE_STOCK = struct.pack('<I', 1798001)     # 0x001B6F71
DURATION_ENGINE_NEW = struct.pack('<I', 7499001)       # 0x00726CF9
DURATION_TABLE = 0x116DB894
DURATION_TABLE_SIZE = 520                              # 130 x u32
DURATION_LITERAL = 0x102A0474
DURATION_STOCK_MS = struct.pack('<I', 1799000)         # 0x001B7358
DURATION_NEW_MS = struct.pack('<I', 7500000)           # 0x007270E0


def rates(pair):
    return struct.pack('<2I', *(round(value * 1000000) for value in pair))


def add(plan, *, unlock_125m=True):
    changed = {}
    patches = []
    for mode, pair in BITRATES_MBPS.items():
        maximum, average = pair
        if not 0 < average <= maximum <= CEILING_MBPS:
            raise ValueError(f'Invalid bitrate for {mode}')
        if tuple(pair) == STOCK_MBPS[mode]:
            continue
        patches.append((RECORDS[mode] * RECORD + RATES, rates(pair), rates(STOCK_MBPS[mode]), mode))
        changed[mode] = {'maximum_mbps': maximum, 'average_mbps': average}

    if 'bitrate_profiles' not in plan.features:
        if getattr(plan, 'card', False):
            copy = plan.copy_table(MODE_TABLE, MODE_RECORDS * RECORD,
                                   [(off, rep, exp) for off, rep, exp, _ in patches])
            plan.edit(MODE_LITERAL, struct.pack('<I', copy),
                      'bitrate: point movie bitrate table literal at RAM copy', struct.pack('<I', MODE_TABLE))
        else:
            for off, rep, exp, mode in patches:
                plan.edit(MODE_TABLE + off, rep, f'bitrate: {mode}', exp)

    for address, replacement, name, expected in SLOW_EDITS:
        plan.edit(address, replacement, f'slowmo25: {name}', expected)

    if unlock_125m:
        plan.edit(DURATION_ENGINE_SITE, DURATION_ENGINE_NEW,
                  'video-125m: raise engine recording limit to 125 min', DURATION_ENGINE_STOCK)
        raw_dur = plan.image.read(DURATION_TABLE, DURATION_TABLE_SIZE)
        dur_patches = []
        for idx in range(DURATION_TABLE_SIZE // 4):
            off = idx * 4
            if raw_dur[off:off + 4] == DURATION_STOCK_MS:
                dur_patches.append((off, DURATION_NEW_MS, DURATION_STOCK_MS))
        if len(dur_patches) != 84:
            raise ValueError(f'Expected 84 duration entries in Z fc table, found {len(dur_patches)}')
        if getattr(plan, 'card', False):
            dur_copy = plan.copy_table(DURATION_TABLE, DURATION_TABLE_SIZE, dur_patches)
            plan.edit(DURATION_LITERAL, struct.pack('<I', dur_copy),
                      'video-125m: point video duration table literal at RAM copy',
                      struct.pack('<I', DURATION_TABLE))
        else:
            for off, rep, exp in dur_patches:
                plan.edit(DURATION_TABLE + off, rep, f'video-125m: duration entry +{off:#x}', exp)

    plan.features['bitrate_slowmo_uncap'] = {
        'mode_table': hex(MODE_TABLE),
        'mode_literal': hex(MODE_LITERAL),
        'bitrates': changed,
        'slow_motion_minutes': 25,
        'unlock_125m': bool(unlock_125m),
        'card_ram_copy': bool(getattr(plan, 'card', False)),
        'camera_verified': False,
    }
