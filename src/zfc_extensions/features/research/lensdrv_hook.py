"""Lens drive command builder site constants for Nikon Z fc C 1.81 (Capstone-verified)."""
from ...assembly import assemble, jump

SITES = {0x48: 0x100F79B0, 0x49: 0x100F7A1A}
DRIVE_CELL = 0xC1836600
BUFFER = 0x100FB858


def stock(cmd, site):
    bl = site + 8
    off = BUFFER - (bl + 4)
    s = (off >> 24) & 1; i1 = (off >> 23) & 1; i2 = (off >> 22) & 1
    j1 = (1 - i1) ^ s; j2 = (1 - i2) ^ s
    hi = 0xF000 | (s << 10) | ((off >> 12) & 0x3FF); lo = 0xD000 | (j1 << 13) | (j2 << 11) | ((off >> 1) & 0x7FF)
    return bytes.fromhex('2de9f041 0446') + bytes((cmd, 0x20)) + hi.to_bytes(2, 'little') + lo.to_bytes(2, 'little')


def source(cmd, back):
    return f'''
        push {{r0, r1, r2, r3, r12, lr}};
        movw r3, #{DRIVE_CELL & 0xFFFF}; movt r3, #{DRIVE_CELL >> 16}; ldr r3, [r3];
        cbz r3, skip;
        movs r1, #{cmd};
        blx r3;
        skip: pop {{r0, r1, r2, r3, r12, lr}};
        push.w {{r4, r5, r6, r7, r8, lr}};
        mov r4, r0;
        movs r0, #{cmd};
        ldr.w r12, ={BUFFER | 1}; blx r12;
        ldr.w pc, ={back | 1};
    '''


def add(plan):
    if plan.image.words(DRIVE_CELL, 1) != (0,):
        raise ValueError('Lens drive hook cell is not zero in stock data')
    codes = {}
    for cmd, site in SITES.items():
        if plan.image.read(site, 12) != stock(cmd, site):
            raise ValueError(f'Unexpected stock bytes at the Z fc lens command {cmd:#x} builder')
        code = plan.alloc(bytes(64))
        raw = assemble(source(cmd, site + 12), code, 64)
        plan.put(code, raw)
        plan.edit(site, jump(site, code, 12), f'lensdrv-hook-{cmd:#x}', expected=stock(cmd, site))
        codes[hex(cmd)] = hex(code)
    plan.features['lensdrv_hook'] = dict(
        sites={hex(c): hex(s) for c, s in SITES.items()}, code=codes, cell=hex(DRIVE_CELL),
        callback='cb(params, cmd) before the lens drive command buffer is filled, in the lens command task',
        dormant='The stock builders run unchanged while the cell is zero')
    return codes
