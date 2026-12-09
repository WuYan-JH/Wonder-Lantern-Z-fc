"""EXPEED 7 style AF frame colours (white idle, green in-focus, red not-in-focus) on Z fc C 1.81.

Verified on Z fc C 1.81:
  - 29 x 11 u16 AF style table at 0x1072B78C (all 41 patched entries in rows 0..24 match Z30 100%)
  - Sole writable code literal pointing to table: 0x1039CF7C (RAM copy in --card mode).
"""
import struct

TABLE = 0x1072B78C
TABLE_LITERAL = 0x1039CF7C
ROWS = 29
COLUMNS = 11
TABLE_SIZE = ROWS * COLUMNS * 2

AF_S, AF_C, AF_F = 0, 5, 10
AF_A_S, AF_A_C = 15, 20
IDLE, SPECIAL, WORKING, IN_FOCUS = 0, 1, 2, 3
PLAIN_AUTO, SUBJECT, SCREEN1, TRACKING = 7, 8, 9, 10
WHITE, GREEN = 0x0103, 0x0102

EDITS = (
    (AF_S + IDLE, SUBJECT, 0x0100, WHITE), (AF_S + IDLE, TRACKING, 0x0100, WHITE),
    (AF_S + WORKING, SUBJECT, 0x0100, WHITE), (AF_S + WORKING, SCREEN1, 0x0100, WHITE),
    (AF_S + WORKING, TRACKING, 0x0100, WHITE),
    (AF_C + IDLE, SUBJECT, 0x0100, WHITE), (AF_C + IDLE, TRACKING, 0x0100, WHITE),
    (AF_C + WORKING, SUBJECT, 0x0100, GREEN), (AF_C + WORKING, SCREEN1, 0x0100, GREEN),
    (AF_C + WORKING, TRACKING, 0x0100, GREEN),
    (AF_C + IN_FOCUS, PLAIN_AUTO, 0x0101, GREEN),
    (AF_C + IN_FOCUS, SUBJECT, 0x0100, GREEN), (AF_C + IN_FOCUS, SCREEN1, 0x0100, GREEN),
    (AF_C + IN_FOCUS, TRACKING, 0x0100, GREEN),
    (AF_F + IDLE, SUBJECT, 0x0100, WHITE), (AF_F + IDLE, TRACKING, 0x0100, WHITE),
    (AF_F + WORKING, SUBJECT, 0x0100, WHITE), (AF_F + WORKING, SCREEN1, 0x0100, WHITE),
    (AF_F + WORKING, TRACKING, 0x0100, WHITE),
    (AF_F + IN_FOCUS, SUBJECT, 0x0102, WHITE), (AF_F + 4, SUBJECT, 0x0204, WHITE),
    (AF_S + SPECIAL, SUBJECT, 0x0105, WHITE), (AF_S + SPECIAL, SCREEN1, 0x0105, WHITE),
    (AF_S + SPECIAL, TRACKING, 0x0105, WHITE),
    (AF_C + SPECIAL, SUBJECT, 0x0105, WHITE), (AF_C + SPECIAL, SCREEN1, 0x0105, WHITE),
    (AF_C + SPECIAL, TRACKING, 0x0105, WHITE),
    (AF_F + SPECIAL, SUBJECT, 0x0105, WHITE), (AF_F + SPECIAL, SCREEN1, 0x0105, WHITE),
    (AF_F + SPECIAL, TRACKING, 0x0105, WHITE),
    (AF_A_S + IDLE, SUBJECT, 0x0100, WHITE), (AF_A_S + IDLE, TRACKING, 0x0100, WHITE),
    (AF_A_S + SPECIAL, SUBJECT, 0x0105, WHITE), (AF_A_S + SPECIAL, SCREEN1, 0x0105, WHITE),
    (AF_A_S + SPECIAL, TRACKING, 0x0105, WHITE),
    (AF_A_S + WORKING, SUBJECT, 0x0100, WHITE), (AF_A_S + WORKING, SCREEN1, 0x0100, WHITE),
    (AF_A_S + WORKING, TRACKING, 0x0100, WHITE),
    (AF_A_C + IDLE, SUBJECT, 0x0100, WHITE), (AF_A_C + IDLE, TRACKING, 0x0100, WHITE),
    (AF_A_C + SPECIAL, SUBJECT, 0x0105, WHITE), (AF_A_C + SPECIAL, SCREEN1, 0x0105, WHITE),
    (AF_A_C + SPECIAL, TRACKING, 0x0105, WHITE),
    (AF_A_C + WORKING, SUBJECT, 0x0100, GREEN), (AF_A_C + WORKING, SCREEN1, 0x0100, GREEN),
    (AF_A_C + WORKING, TRACKING, 0x0100, GREEN),
    (AF_A_C + IN_FOCUS, SUBJECT, 0x0100, GREEN), (AF_A_C + IN_FOCUS, SCREEN1, 0x0100, GREEN),
    (AF_A_C + IN_FOCUS, TRACKING, 0x0100, GREEN),
)


def add(plan):
    if 'af_frame_colour_control' in plan.features:
        plan.features['af_frame_colour'] = {
            'table': hex(TABLE),
            'edits': len(EDITS),
            'menu_switch': True,
            'camera_verified': False,
        }
        return
    patches = [
        ((r * COLUMNS + col) * 2, struct.pack('<H', new), struct.pack('<H', stock))
        for r, col, stock, new in EDITS
    ]
    if getattr(plan, 'card', False):
        copy = plan.copy_table(TABLE, TABLE_SIZE, patches)
        plan.edit(TABLE_LITERAL, struct.pack('<I', copy),
                  'af-frame-colour: point AF colour table literal at RAM copy',
                  struct.pack('<I', TABLE))
    else:
        for off, rep, exp in patches:
            plan.edit(TABLE + off, rep, f'af-frame-colour: entry +{off:#x}', exp)
    plan.features['af_frame_colour'] = {
        'table': hex(TABLE),
        'table_literal': hex(TABLE_LITERAL),
        'edits': len(EDITS),
        'card_ram_copy': bool(getattr(plan, 'card', False)),
        'camera_verified': False,
    }
