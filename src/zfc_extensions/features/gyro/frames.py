"""Gyro e-VR: AF and subject frames follow the extra crop on Nikon Z fc C 1.81 (Capstone-verified)."""
from ...assembly import assemble, constant as c, jump
from . import builtin as evr_builtin

SITE = 0x105186F0
STOCK = bytes.fromhex('2de9f04f89b09146')
RETURN = SITE + len(STOCK)
AF_DISPLAY = 0xC237CEB4
PHOTO_KEY = AF_DISPLAY + 0x3FD      # non-zero: photo, 0: movie
ZOOM_OFFSET, RECTS_OFFSET = 48, 52  # in gyro_evr.c struct context
ONE = 0x10000
HOOK_BYTES = 192


def source(ctx_offset):
    return f'''push {{r0-r7,lr}};
        {c('r4', evr_builtin.AUTO_CELL)} ldr r4,[r4];
        mov.w r5,#{ONE}; cmp r4,r5; blo done;
        {c('r5', ctx_offset)} add r4,r4,r5;
        ldr r5,[r4,#{ZOOM_OFFSET}]; cmp r5,#0; beq done;
        mov.w r6,#{ONE}; cmp r5,r6; bhs done;
        ldr r6,[r4,#{RECTS_OFFSET}]; cmp r6,#0; beq done;
        {c('r7', PHOTO_KEY)} ldrb r7,[r7]; cmp r7,#0; bne done;
        cmp r1,#1; beq slot; cmp r1,#2; beq slot; cmp r1,#4; bne done;
        slot: lsrs r7,r1,#1; add.w r6,r6,r7,lsl #3;
        ldr r7,[sp,#36]; cmp r7,#0; beq done;
        ldrsh.w r0,[r7]; ldrsh.w r2,[r7,#4]; subs r3,r2,r0; cmp r3,#8; blt done;
        add r2,r2,r0; lsls r3,r3,#16; udiv r3,r3,r5;
        subs r0,r2,r3; asrs r0,r0,#1; add r2,r0,r3;
        strh r0,[r6]; strh r2,[r6,#4];
        ldrsh.w r0,[r7,#2]; ldrsh.w r2,[r7,#6]; subs r3,r2,r0; cmp r3,#8; blt done;
        add r2,r2,r0; lsls r3,r3,#16; udiv r3,r3,r5;
        subs r0,r2,r3; asrs r0,r0,#1; add r2,r0,r3;
        strh r0,[r6,#2]; strh r2,[r6,#6];
        str r6,[sp,#36];
        done: pop {{r0-r7,lr}};
        push.w {{r4-r11,lr}}; sub sp,#0x24; mov r9,r2;
        ldr.w pc,={RETURN | 1};
    '''


def add(plan, code_size):
    if plan.image.read(SITE, len(STOCK)) != STOCK:
        raise ValueError('Unexpected stock bytes at the Z fc frame module entry')
    ctx_offset = evr_builtin.layout(code_size)['ctx']
    hook = plan.alloc(bytes(HOOK_BYTES))
    plan.put(hook, assemble(source(ctx_offset), hook, HOOK_BYTES))
    plan.edit(SITE, jump(SITE, hook, len(STOCK)), 'gyro-evr: frames follow the extra crop', expected=STOCK)
    plan.features['gyro_evr_frames'] = dict(
        site=hex(SITE), hook=hex(hook), context_zoom=f'module block + {ctx_offset:#x} + {ZOOM_OFFSET}',
        rule='movie, stabilizer zoom < 1: frame module image rect enlarged by 1 / zoom about its centre')
    return hook
