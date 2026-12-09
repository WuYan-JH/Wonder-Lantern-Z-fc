"""Built-in gyro / IMU module autostart loader for Nikon Z fc C 1.81 (Capstone-verified)."""
from ...assembly import assemble, constant, invoke
from ..modules.files import ABI, API_BYTES, CONTEXT_BYTES
from ..modules.cache import sync_shared_code

BUILTIN_MAX = 49152
AUTO_CELL = 0xC1836620       # +0x28 of page-0 record 0xC18365F8
REQUESTED = 1
BUSY = 2
FAILED = 0xFFFF
POOL_ALLOC = 0x1020DA74
MEMCPY = 0x101989BC          # ARM
BZERO = 0x1019890C           # Thumb bzero(dst, len)
GET_PROPERTY = 0x1045D965
GYRO_KEY = 0x47595230
CHOICE_OFF = 3


def layout(code_size):
    ctx = (code_size + 7) & ~7
    api = ctx + CONTEXT_BYTES
    slot = api + 32
    return dict(ctx=ctx, api=api, slot=slot, total=slot + 32)


def add(plan, code, choice=None):
    code = bytes(code)
    if not code or len(code) > BUILTIN_MAX or len(code) % 4:
        raise ValueError(f'Built-in module code must be 4-byte aligned and 1..{BUILTIN_MAX} bytes')
    if plan.image.words(AUTO_CELL, 1) != (0,):
        raise ValueError('Built-in module cell is not zero in stock data')
    lay = layout(len(code))
    blob = plan.alloc(code)
    noop = plan.alloc(bytes(8))
    plan.put(noop, assemble('movs r0,#1; bx lr;', noop, 8))
    sethandler = plan.alloc(bytes(32))
    plan.put(sethandler, assemble(f'''
        {constant('r1', AUTO_CELL)} ldr r1,[r1];
        {constant('r2', lay['slot'])} str r0,[r1,r2]; movs r0,#1; bx lr;
    ''', sethandler, 32))
    getter = GET_PROPERTY
    if choice:
        getter = plan.alloc(bytes(32))
        plan.put(getter, assemble(f'''
            {constant('r12', GYRO_KEY)} cmp r0,r12; beq mine;
            ldr.w pc,={GET_PROPERTY | 1};
            mine: ldr.w pc,={choice | 1};
        ''', getter, 32))
        getter |= 1
    sync = plan.alloc(bytes(256))
    raw = sync_shared_code(sync, BUILTIN_MAX)
    if len(raw) > 256:
        raise ValueError('Shared cache routine exceeds its slot')
    plan.put(sync, raw)
    c = constant
    auto = plan.alloc(bytes(384))
    plan.put(auto, assemble(f'''
        push {{r3-r7,lr}};
        {c('r4', AUTO_CELL)} movs r0,#{BUSY}; str r0,[r4];
        {f"{c('r0', GYRO_KEY)} {invoke(getter)} cmp r0,#{CHOICE_OFF}; beq idle;" if choice else ''}
        {c('r0', lay['total'])} movs r1,#0; {invoke(POOL_ALLOC)}
        cmp r0,#0; beq fail; mov r5,r0; tst r5,#7; bne fail;
        mov r0,r5; {c('r1', blob)} {c('r2', len(code))} {invoke(MEMCPY, thumb=False)}
        {c('r0', lay['ctx'])} add r0,r5,r0; {c('r1', lay['total'] - lay['ctx'])} {invoke(BZERO)}
        {c('r6', lay['api'])} add r6,r5,r6;
        movs r0,#{ABI}; str r0,[r6]; movs r0,#{API_BYTES}; str r0,[r6,#4];
        {c('r0', getter)} str r0,[r6,#8];
        {c('r0', noop | 1)} str r0,[r6,#12]; {c('r0', sethandler | 1)} str r0,[r6,#16];
        dmb ish; str r5,[r4];
        mov r0,r5; {c('r1', len(code))} {invoke(sync)}
        cmp r0,#1; bne fail;
        {c('r7', lay['ctx'])} add r7,r5,r7;
        mov r0,r6; mov r1,r7; orr r3,r5,#1; blx r3;
        cmp r0,#1; bne fail;
        {c('r0', lay['slot'])} ldr r3,[r5,r0]; tst r3,#1; beq fail;
        mov r0,r6; mov r1,r7; blx r3;
        {c('r0', lay['slot'])} ldr r3,[r5,r0];
        mov r0,r6; mov r1,r7; blx r3;
        pop {{r3-r7,pc}};
        fail: {c('r0', FAILED)} str r0,[r4];
        pop {{r3-r7,pc}};
        idle: movs r0,#0; str r0,[r4];
        pop {{r3-r7,pc}};
    ''', auto, 384))
    plan.features['evr_builtin'] = dict(
        cell=hex(AUTO_CELL), code=hex(blob), code_bytes=len(code), autostart=hex(auto),
        layout={k: hex(v) for k, v in lay.items()},
        trigger='e-VR path-1 hook (or open movie clip) requests; IMU task starts unless the menu says OFF',
        property_shim=hex(getter) if choice else None, gyro_key=hex(GYRO_KEY),
        escape='Boot in photo mode (or menu OFF): the module never starts')
    return dict(autostart=auto, layout=lay)
