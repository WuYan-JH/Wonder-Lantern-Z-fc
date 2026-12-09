"""Type A virtual horizon (EXPEED 7 style) for Nikon Z fc C 1.81 (Capstone-verified)."""
from ...assembly import assemble, constant as c, invoke as n, jump

MS_CLOCK = 0xC18EBB60
LINES_SITE = 0x104BFAD2
# cmp r4,#6; beq 0x104BFAF0; mov r3,r4; mov r2,r6; mov r1,r8; mov r0,sb; str r7,[sp]
LINES_EXPECTED = bytes.fromhex('062c0cd023463246414648460097')
LINES_WINDOW = 12
LINES_DONE = 0x104BFAF0
ROLL_LINES, PITCH_LINES = 0x104BF650, 0x104BF4FA
UI_SERVICE_PHASE = 0xC18233E4
LOAD_AFTER_MS = 3000
RETRY_UNTIL_MS = 8000
LAST_TRY = 12


def add(plan):
    get, choice = getattr(plan, 'level_get', None), getattr(plan, 'level_choice', None)
    if not get or not choice:
        raise ValueError('level-type-a needs its menu page (the menu framework)')
    if not getattr(plan, 'focus_lock_entries', None):
        raise ValueError('level-type-a draws through focus-lock: add focus-lock')
    restore = getattr(plan, 'level_restore')
    if getattr(plan, 'card', False):
        tick = plan.alloc(bytes(32))
        plan.put(tick, assemble(f'''
            push {{r4, lr}};
            {n(choice)}
            movs r0, #1;
            pop {{r4, pc}};
        ''', tick, 32))
        plan.on_load(tick)
    else:
        tick = plan.alloc(bytes(112))
        plan.put(tick, assemble(f'''
            push {{r4, r5, r6, lr}};
            {c('r0', MS_CLOCK)} ldr r6, [r0]; {c('r1', LOAD_AFTER_MS)} cmp r6, r1; blo done;
            {c('r0', UI_SERVICE_PHASE)} ldrb r0, [r0]; cbz r0, done;
            {n(get)} cbnz r0, have;
            {n(choice)} b done;
            have: mov r5, r0;
            {c('r1', RETRY_UNTIL_MS)} cmp r6, r1; bhs done;
            ldr r0, [r5]; cbnz r0, done;
            lsrs r6, r6, #10; ldr r0, [r5, #{LAST_TRY}]; cmp r0, r6; beq done; str r6, [r5, #{LAST_TRY}];
            {n(restore)}
            done: pop {{r4, r5, r6, pc}};
        ''', tick, 112))
        plan.imu_extras = list(getattr(plan, 'imu_extras', ())) + [tick]
    if plan.image.read(LINES_SITE, len(LINES_EXPECTED)) != LINES_EXPECTED:
        raise ValueError('Unexpected stock bytes at the Z fc level painter')
    lines = plan.alloc(bytes(96))
    plan.put(lines, assemble(f'''
        ldr.w r3, ={get | 1}; blx r3; cbz r0, stock; ldr r0, [r0]; cmp r0, #1; beq done;
        stock: cmp r4, #6; beq done;
        mov r3, r4; mov r2, r6; mov r1, r8; mov r0, sb; str r7, [sp];
        ldr.w ip, ={ROLL_LINES | 1}; blx ip;
        mov r3, r4; mov r2, r6; mov r1, r8; mov r0, sb;
        ldr.w ip, ={PITCH_LINES | 1}; blx ip;
        done: ldr.w pc, ={LINES_DONE | 1};
    ''', lines, 96))
    plan.edit(LINES_SITE, jump(LINES_SITE, lines, LINES_WINDOW), 'Type A level: no stock level lines',
              LINES_EXPECTED[:LINES_WINDOW])
    plan.features['level_type_a'] = dict(
        tick=hex(tick), lines_site=hex(LINES_SITE), lines_stub=hex(lines),
        draw='modules/focus_lock/focus_lock.c fl_level (focus-lock image-draw stub)',
        stock_level='image entry 0x1046EBD0, 228 x 228 at (246, 126)..(474, 354)',
        accelerometer='[0xC1807DDC + 4] + 0x22, s16 x/y/z LE; calibrated attitude 0xC1D41F9C',
        settings_file='ZFC/WL.CFG (tag LVL1)', default='Stock', camera_verified=False)
    return tick
