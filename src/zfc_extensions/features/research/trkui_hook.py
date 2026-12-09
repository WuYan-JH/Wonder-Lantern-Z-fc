"""Dormant switch on Nikon Z fc C 1.81 AF tracking frame list builder (Capstone-verified)."""
from ...assembly import assemble, jump

SITE = 0x1019040C
# ldrb.w r0,[r6,#0x24]; cbz r0,#0x10190418; cmp r0,#1; beq #0x10190512 (10 bytes, 4-byte aligned)
STOCK = bytes.fromhex('96f82400 10b1 0128 7dd0')
NEXT, PLAIN, BOX, FRAMES = 0x10190416, 0x10190418, 0x10190512, 0x1019046C
RECTS = 0xC237DD5C                  # fp (0xC237D9D4) + 0x388
MAX_FRAMES = 42
UI_CELL = 0xC1836600                # +0x08 of page-0 record 0xC18365F8
SITE2 = 0x1019152C
# ldrb.w r0,[r4,#0x364]; cbnz r0,#0x10191568; ldrb.w r0,[r4,#0x365]; cbnz r0,#0x10191568
STOCK2 = bytes.fromhex('94f86403 d0b9 94f86503 b8b9')
COPY, SKIP = 0x10191538, 0x10191568


def source():
    return f'''
        movw r12, #{UI_CELL & 0xFFFF}; movt r12, #{UI_CELL >> 16}; ldr.w r12, [r12];
        cmp.w r12, #0;
        bne frames;
        ldrb.w r0, [r6, #0x24];
        cmp r0, #0;
        beq plain;
        cmp r0, #1;
        beq box;
        ldr.w pc, ={NEXT | 1};
        plain: ldr.w pc, ={PLAIN | 1};
        box: ldr.w pc, ={BOX | 1};
        frames: mov r0, r6;
        movw r1, #{RECTS & 0xFFFF}; movt r1, #{RECTS >> 16};
        blx r12;
        cmp r0, #{MAX_FRAMES};
        bls count;
        movs r0, #{MAX_FRAMES};
        count: str.w r0, [r4, #0x28c];
        done: ldr.w pc, ={FRAMES | 1};
    '''


def source2():
    return f'''
        movw r12, #{UI_CELL & 0xFFFF}; movt r12, #{UI_CELL >> 16}; ldr.w r12, [r12];
        cmp.w r12, #0;
        bne skip;
        ldrb.w r0, [r4, #0x364];
        cmp r0, #0;
        bne skip;
        ldrb.w r0, [r4, #0x365];
        cmp r0, #0;
        bne skip;
        ldr.w pc, ={COPY | 1};
        skip: ldr.w pc, ={SKIP | 1};
    '''


def add(plan):
    for other in ('afzone_hook', 'lensdrv_hook', 'af_tracker'):
        if other in plan.features:
            raise ValueError(f'trkui_hook shares its cell with {other}')
    if plan.image.read(SITE, len(STOCK)) != STOCK:
        raise ValueError('Unexpected stock bytes at the Z fc frame list tracking test')
    if plan.image.words(UI_CELL, 1) != (0,):
        raise ValueError('Tracking-frame switch cell is not zero in stock data')
    code = plan.alloc(bytes(128))
    raw = assemble(source(), code, 128)
    for target in (NEXT, PLAIN, BOX, FRAMES):
        if (target | 1).to_bytes(4, 'little') not in raw:
            raise ValueError('Tracking-frame switch lost a return target')
    plan.put(code, raw)
    plan.edit(SITE, jump(SITE, code, len(STOCK)), 'trkui-frame-switch', expected=STOCK)
    if plan.image.read(SITE2, len(STOCK2)) != STOCK2:
        raise ValueError('Unexpected stock bytes at the Z fc AF display data copy')
    code2 = plan.alloc(bytes(64))
    raw2 = assemble(source2(), code2, 64)
    for target in (COPY, SKIP):
        if (target | 1).to_bytes(4, 'little') not in raw2:
            raise ValueError('Tracking-frame switch lost a return target')
    plan.put(code2, raw2)
    plan.edit(SITE2, jump(SITE2, code2, len(STOCK2)), 'trkui-display-copy-switch', expected=STOCK2)
    plan.features['trkui_hook'] = dict(
        site=hex(SITE), code=hex(code), site2=hex(SITE2), code2=hex(code2), cell=hex(UI_CELL),
        rects=hex(RECTS),
        effect='while the cell holds n = cb(AF message, rects) the screen draws those n auto-area frames (kind 7)',
        dormant='Stock frames while the cell is zero')
    return code
