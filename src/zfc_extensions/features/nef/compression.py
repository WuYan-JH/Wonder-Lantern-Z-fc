"""Force fixed NEF compression mode (uncompressed or lossy compressed) on Nikon Z fc C 1.81.

Verified on Z fc C 1.81 (struct offsets +0x224 / +0x252, vs +0x22C / +0x25A on Z30):
  1. 0x101E510C  c178      ldrb   r1, [r0, #3]      -> movs r1, #mode
  2. 0x101421B4  95f82402  ldrb.w r0, [r5, #0x224]  -> movw r0, #mode
  3. 0x10142202  95f82472  ldrb.w r7, [r5, #0x224]  -> movw r7, #mode
  4. 0x101523CE  90f85212  ldrb.w r1, [r0, #0x252]  -> movw r1, #mode
  5. 0x10152736  95f85202  ldrb.w r0, [r5, #0x252]  -> movw r0, #mode
  6. 0x1015E672  90f85212  ldrb.w r1, [r0, #0x252]  -> movw r1, #mode
"""
import struct

MODE_UNCOMPRESSED = 0
MODE_LOSSLESS = 1
MODE_COMPRESSED = 2

PRESET_MODES = {
    'nef-uncompressed': MODE_UNCOMPRESSED,
    'nef-compressed': MODE_COMPRESSED,
}


def load_immediate(register, value):
    if not 0 <= register <= 7 or not 0 <= value <= 255:
        raise ValueError('Unsupported immediate load')
    return struct.pack('<HH', 0xF240, (register << 8) | value)


def small_immediate(register, value):
    if not 0 <= register <= 7 or not 0 <= value <= 255:
        raise ValueError('Unsupported immediate load')
    return struct.pack('<H', 0x2000 | (register << 8) | value)


SITES = (
    (0x101E510C, bytes.fromhex('c178'), small_immediate, 1,
     'source: image parameter record byte 3 into live setting'),
    (0x101421B4, bytes.fromhex('95f82402'), load_immediate, 0,
     'capture config builder: mode byte into pipeline config'),
    (0x10142202, bytes.fromhex('95f82472'), load_immediate, 7,
     'capture config builder: mode byte into file size table index'),
    (0x101523CE, bytes.fromhex('90f85212'), load_immediate, 1,
     'live setting to file parameters, shot path'),
    (0x10152736, bytes.fromhex('95f85202'), load_immediate, 0,
     'live setting to pipeline request packet'),
    (0x1015E672, bytes.fromhex('90f85212'), load_immediate, 1,
     'live setting to file parameters, alternate path'),
)


def add(plan, preset):
    if preset not in PRESET_MODES:
        raise ValueError(f'Unknown NEF compression preset: {preset}')
    mode = PRESET_MODES[preset]
    for address, expected, encode, register, name in SITES:
        plan.edit(address, encode(register, mode), f'Force Z fc NEF compression mode {mode}: {name}', expected)
    plan.features['nef_compression'] = {
        'preset': preset,
        'mode': mode,
        'mode_names': {'0': 'uncompressed', '1': 'lossless compressed', '2': 'compressed'},
        'sites': [hex(address) for address, _, _, _, _ in SITES],
        'camera_verified': False,
    }
