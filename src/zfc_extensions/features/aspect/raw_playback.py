"""Per-file custom NEF preview dimensions during playback on Nikon Z fc C 1.81."""
import struct

from ...assembly import constant as c, invoke as n, jump

QUERY_SERVICE = 0x103A2510
DIMENSION_SITES = {
    'standard': (0x1033FB00, 0x1033FB34, (0x1033FEB9, 0x103464BF, 0x103464F7)),
    'extended': (0x1033FB80, 0x1033FBBC, (0x1033FE3B, 0x10346415, 0x10346455)),
}
FULL_SITE = 0x103472E0
FULL_EXPECTED = bytes.fromhex('0b46114610b504461846')
FULL_CALLERS = (0x1033FF0D, 0x10346563)
PACK_SITE = 0x10347870
PACK_CONTINUE = 0x1034787B
PACK_CALLERS = (0x103463BB, 0x10346591, 0x1034642F,
                0x1034646F, 0x103464D9, 0x10346545, 0x1034657D)


def install(plan, functions, codes, sizes, profiles):
    names = {'raw_preview_query': 512, 'raw_preview_pack': 384,
             'raw_preview_standard': 256, 'raw_preview_extended': 256,
             'raw_preview_full': 256,
             'raw_preview_standard_original': 96, 'raw_preview_extended_original': 96,
             'raw_preview_full_original': 64}
    for key, size in names.items():
        sizes[key] = size
        functions[key] = plan.alloc(bytes(size))
    shapes = {tuple(wh) for p in profiles for wh in p['jpeg_wh']}
    shapes.update((p['jpeg_wh'][0][0] + 32, p['jpeg_wh'][0][1] + 16) for p in profiles)
    shapes.update(tuple(p['raw_plane_wh']) for p in profiles)
    shapes = sorted(shapes)
    shape_table = plan.alloc(b''.join(struct.pack('<2H', *wh) for wh in shapes))

    def callers(values, register='lr'):
        return ''.join(c('r5', value) + f'cmp {register},r5;beq allowed;' for value in values)

    codes['raw_preview_query'] = f'''push {{r4-r8,lr}};sub sp,#8;
        mov r4,r0;mov r6,r1;cmp r6,#4;beq kind;cmp r6,#5;beq kind;cmp r6,#6;bne bad;
        kind:ldrb r7,[r4,#4];cmp r7,#1;beq format;cmp r7,#2;bne bad;
        format:ldr r0,[r4,#12];cmp r0,#0;beq bad;
        ldrh.w r1,[r0,#0x398];ldrh.w r2,[r0,#0x39a];
        {c('r3', shape_table)}movs r8,#{len(shapes)};
        next_shape:ldrh r0,[r3];cmp r0,r1;bne next;
        ldrh r0,[r3,#2];cmp r0,r2;beq query;
        next:adds r3,#4;subs r8,#1;bne next_shape;b bad;
        query:movs r0,#0;str r0,[sp];mov r0,r6;mov r1,r7;
        ldr r2,[r4];mov r3,sp;{n(QUERY_SERVICE)}cmp r0,#0;bne bad;
        ldrh r0,[sp];ldrh r1,[sp,#2];cmp r0,#0;beq bad;cmp r1,#0;beq bad;
        cmp r6,#4;bne not_small;{c('r2', 640)}cmp r0,r2;bhi bad;
        {c('r2', 480)}cmp r1,r2;bhi bad;b result;
        not_small:cmp r6,#5;bne full;{c('r2', 1920)}cmp r0,r2;bhi bad;
        {c('r2', 1080)}cmp r1,r2;bhi bad;b result;
        full:{c('r2', 5568)}cmp r0,r2;bhi bad;
        {c('r2', 3712)}cmp r1,r2;bhi bad;
        result:orr r0,r0,r1,lsl #16;b done;
        bad:movs r0,#0;done:add sp,#8;pop {{r4-r8,pc}};'''

    for name, (site, zero, returns) in DIMENSION_SITES.items():
        key = 'raw_preview_' + name
        codes[key] = f'''push {{r0-r3,r5-r7,lr}};
            {callers(returns)}b fallback;
            allowed:mov r0,r4;ldr r1,[sp,#8];cmp r1,#0;
            ite eq;moveq r1,#5;movne r1,#4;
            {n(functions['raw_preview_query'])}cmp r0,#0;beq fallback;
            ldr r1,[sp];strh r0,[r1];lsrs r0,#16;strh r0,[r1,#2];
            pop {{r0-r3,r5-r7,pc}};
            fallback:pop {{r0-r3,r5-r7,lr}};
            {c('r12', functions[key + '_original'] | 1)}bx r12;'''
        regs = 'r4,r5,lr' if name == 'standard' else 'r4,lr'
        codes[key + '_original'] = f'''push {{{regs}}};cmp r2,#0;beq zero;
            cmp r1,#5;movw r2,#640;{c('r12', (site + 10) | 1)}bx r12;
            zero:{c('r12', zero | 1)}bx r12;'''
        expected = '30b5bab1052940f28022' if name == 'standard' else '10b5dab1052940f28022'
        plan.edit(site, jump(site, functions[key], 10),
                  'Per-file custom NEF preview dimensions: ' + name, bytes.fromhex(expected))

    codes['raw_preview_full'] = f'''push {{r0-r3,r5-r7,lr}};
        {callers(FULL_CALLERS)}b fallback;
        allowed:mov r0,r4;movs r1,#6;
        {n(functions['raw_preview_query'])}cmp r0,#0;beq fallback;
        ldr r1,[sp];strh r0,[r1];lsrs r0,#16;strh r0,[r1,#2];
        pop {{r0-r3,r5-r7,pc}};
        fallback:pop {{r0-r3,r5-r7,lr}};
        {c('r12', functions['raw_preview_full_original'] | 1)}bx r12;'''
    codes['raw_preview_full_original'] = f'''mov r3,r1;mov r1,r2;push {{r4,lr}};mov r4,r0;mov r0,r3;
        {c('r12', (FULL_SITE + 10) | 1)}bx r12;'''
    plan.edit(FULL_SITE, jump(FULL_SITE, functions['raw_preview_full'], 10),
              'Per-file custom NEF full-size preview dimensions (kind=6)', FULL_EXPECTED)

    codes['raw_preview_pack'] = f'''push {{r0-r3,r5-r7,lr}};
        {callers(PACK_CALLERS)}b original;
        allowed:cmp r2,#1;bne original;mov r0,r4;
        {n(functions['raw_preview_query'])}cmp r0,#0;beq original;
        uxth r1,r0;str r1,[sp,#12];lsrs r0,#16;str r0,[sp,#32];
        original:pop {{r0-r3,r5-r7,lr}};
        push {{r4-r6,lr}};add.w r12,sp,#16;ldm.w r12,{{r4-r6}};
        {c('r12', PACK_CONTINUE)}bx r12;'''
    plan.edit(PACK_SITE, jump(PACK_SITE, functions['raw_preview_pack'], 10),
              'Per-file custom NEF decoded preview descriptor', bytes.fromhex('70b50df1100c9ce87000'))
    return dict(version=2, query_service=hex(QUERY_SERVICE),
                file_types=[1, 2], file_shapes=[list(wh) for wh in shapes],
                dimension_callers=[hex(v) for _, _, values in DIMENSION_SITES.values() for v in values]
                + [hex(v) for v in FULL_CALLERS],
                descriptor_callers=[hex(v) for v in PACK_CALLERS],
                uses_current_shooting_profile=False, writes_photo=False,
                camera_verified=False)
