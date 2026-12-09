"""Dormant e-VR result hooks on Nikon Z fc C 1.81 VrMx paths 1 and 2 (Capstone-verified)."""
from ...assembly import assemble, jump

SITE = 0x100B93EC
RETURN = 0x100B93F4
# ldr r1,[r4,#0x34]; movw r0,#0x100; lsls r1,r1,#8
STOCK = bytes.fromhex('616b 40f20010 0902')
SITE2 = 0x100B936C
RETURN2 = 0x100B9374
LOGGER = 0x100BD09E
# ldr r1,[r5]; mov r0,sp; bl 0x100BD09E
STOCK2 = bytes.fromhex('2968 6846 03f095fe')
HOOK_CELL = 0xC1836618      # +0x20 of unused page-0 record 0xC18365F8
CONTEXT_HOLDER = 0xC29FA4D8  # Z fc per-channel e-VR context holder (meta at ctx+0x144)


def cell_load(idle='stock'):
    return (f'movw r12,#{HOOK_CELL & 0xFFFF}; movt r12,#{HOOK_CELL >> 16}; '
            f'ldr.w r12,[r12]; cmp.w r12,#0; beq {idle};')


def source(request=False):
    idle = ''
    if request:
        from ..gyro.builtin import AUTO_CELL, REQUESTED
        idle = f'''
        idle: movw r2,#{AUTO_CELL & 0xFFFF}; movt r2,#{AUTO_CELL >> 16};
        ldr r3,[r2]; cbnz r3, stock; movs r3,#{REQUESTED}; str r3,[r2]; b stock;'''
    return f'''
        {cell_load('idle' if request else 'stock')}
        ldr r2,[r5,#4]; ldr.w r2,[r2,#0x144];
        mov r0,r4; add r1,sp,#0x84; movs r3,#1; blx r12;
        {'b stock;' if request else ''}{idle}
        stock: ldr r1,[r4,#0x34]; movw r0,#0x100; lsls r1,r1,#8;
        ldr.w pc, ={RETURN | 1};
    '''


def source2():
    return f'''
        {cell_load()}
        mov r1,sp; mov r0,r5;
        ldr r2,[r5]; cmp r2,#3; bhs no_meta;
        movw r3,#{CONTEXT_HOLDER & 0xFFFF}; movt r3,#{CONTEXT_HOLDER >> 16};
        ldr.w r2,[r3,r2,lsl #2]; cbz r2, no_meta;
        ldr.w r2,[r2,#0x144]; b call;
        no_meta: movs r2,#0;
        call: movs r3,#2; blx r12;
        stock: ldr r1,[r5]; mov r0,sp;
        ldr.w r12, ={LOGGER | 1}; blx r12;
        ldr.w pc, ={RETURN2 | 1};
    '''


def _check(raw, targets, what):
    for target in targets:
        if (target | 1).to_bytes(4, 'little') not in raw:
            raise ValueError(f'{what} lost a stock call or return target')


def add(plan, request=False):
    if plan.image.read(SITE, len(STOCK)) != STOCK:
        raise ValueError('Unexpected stock bytes at the Z fc e-VR hook site')
    if plan.image.read(SITE2, len(STOCK2)) != STOCK2:
        raise ValueError('Unexpected stock bytes at the Z fc e-VR path-2 hook site')
    if plan.image.words(HOOK_CELL, 1) != (0,):
        raise ValueError('e-VR hook cell is not zero in stock data')
    for literal_site, pc_offset in ((0x100B93B2, 0x3A0), (0x100B935A, 0x3F8)):
        if plan.image.words(((literal_site + 4) & ~3) + pc_offset, 1) != (CONTEXT_HOLDER,):
            raise ValueError('Unexpected Z fc e-VR context holder literal')
    size = 96 if request else 64
    code = plan.alloc(bytes(size))
    raw = assemble(source(request), code, size)
    _check(raw, (RETURN,), 'e-VR hook')
    plan.put(code, raw)
    plan.edit(SITE, jump(SITE, code, 8), 'evr-result-hook', expected=STOCK)
    code2 = plan.alloc(bytes(96))
    raw2 = assemble(source2(), code2, 96)
    _check(raw2, (LOGGER, RETURN2), 'e-VR path-2 hook')
    plan.put(code2, raw2)
    plan.edit(SITE2, jump(SITE2, code2, 8), 'evr-result-hook-path2', expected=STOCK2)
    plan.features['evr_hook'] = dict(
        sites=[hex(SITE), hex(SITE2)], code=[hex(code), hex(code2)], cell=hex(HOOK_CELL),
        context_holder=hex(CONTEXT_HOLDER),
        callback='frame(input r0, result r1, frame_meta r2 or 0, path r3: 1 corners, 2 translation) in VrMx',
        dormant='Stock instructions run while the cell is zero (boot value)')
    return code
