"""US/-1 Wi-Fi country requests for all valid Nikon Z fc C 1.81 profiles (unlock 5 GHz).

Verified on Z fc C 1.81:
  - 34-slot (408 B) stock country table at 0x115B82CC (outside writable DRAM -> RAM copy in --card mode)
  - Sole code literal pointing to table: 0x101F3184 (cc825b11, inside writable DRAM < 0x10700000)
"""
import struct

SLOT_COUNT = 34
RECORD_SIZE = 12
VALID_PROFILES = tuple(range(1, 11)) + tuple(range(14, 26))
RESERVED_PROFILES = tuple(i for i in range(SLOT_COUNT) if i not in VALID_PROFILES)
REQUEST = struct.pack('<4si', b'US\0\0', -1)
EXPECTED_TABLE = b''.join(
    struct.pack('<4sII', b'AA\0\0' if i in VALID_PROFILES else bytes(4),
                i if i in VALID_PROFILES else 0, i)
    for i in range(SLOT_COUNT)
)


def add(plan):
    table_base = plan.profile.exports['wifi.country_table']
    ref = plan.profile.exports['wifi.country_table_ref']
    if plan.image.read(table_base, len(EXPECTED_TABLE)) != EXPECTED_TABLE:
        raise ValueError(f'Unexpected stock Z fc Wi-Fi profile table at {table_base:#x}')
    patches = [(RECORD_SIZE * profile, REQUEST, struct.pack('<4sI', b'AA\0\0', profile))
               for profile in VALID_PROFILES]
    if getattr(plan, 'card', False):
        copy = plan.copy_table(table_base, len(EXPECTED_TABLE), patches)
        plan.edit(ref.address, struct.pack('<I', copy),
                  'wifi-5ghz: point Wi-Fi profile table literal at RAM copy', ref.stock)
    else:
        for (offset, replacement, expected), profile in zip(patches, VALID_PROFILES):
            plan.edit(table_base + offset, replacement,
                      f'wifi-5ghz: profile {profile} request US/-1', expected)
    plan.features['wifi_5ghz'] = {
        'table_base': hex(table_base),
        'table_literal': hex(ref.address),
        'profiles': list(VALID_PROFILES),
        'requested_country': 'US',
        'requested_revision': -1,
        'card_ram_copy': bool(getattr(plan, 'card', False)),
        'camera_verified': False,
    }
