"""AF-C tracking: built-in subject-free auto-area AF-C tracker for Nikon Z fc C 1.81."""
from ...assembly import assemble, constant, invoke
from ..modules.files import ABI, API_BYTES, CONTEXT_BYTES
from ..research import trkui_hook
from ..modules import imu_hook
from ..modules.cache import sync_shared_code
from .af_tracker_payload import CODE, SHA256, SIZE

TRK_CELL = imu_hook.TRK_CELL
BUSY = 2
FAILED = 0xFFFF
POOL_ALLOC = 0x1020DA74
POOL_FREE = 0x1020DA86
MEMCPY = 0x101989BC          # ARM
BZERO = 0x1019890C           # Thumb bzero
GET_PROPERTY = 0x1045D965
AFTRK_KEY = 0x4146544B       # "AFTK"
BUILTIN_MAX = 16384
CHOICE_OFF = 0
WORK_BYTES = 28384


def layout(code_size):
    ctx = (code_size + 7) & ~7
    api = ctx + CONTEXT_BYTES
    slot = api + 32
    work = slot + 32
    assert work - ctx == 128, 'af_tracker.c WORK_OFF'
    return dict(ctx=ctx, api=api, slot=slot, work=work, total=work + WORK_BYTES)


def add(plan, choice, gyro_autostart=None, install_imu=True):
    code = bytes(CODE)
    if len(code) != SIZE or not code or len(code) > BUILTIN_MAX or len(code) % 4:
        raise ValueError('AF-C tracker payload is truncated or too large')
    trkui_hook.add(plan)
    lay = layout(len(code))
    c = constant
    blob = plan.alloc(code)
    noop = plan.alloc(bytes(8))
    plan.put(noop, assemble('movs r0,#1; bx lr;', noop, 8))
    sethandler = plan.alloc(bytes(32))
    plan.put(sethandler, assemble(f'''
        {c('r1', TRK_CELL)} ldr r1,[r1];
        {c('r2', lay['slot'])} str r0,[r1,r2]; movs r0,#1; bx lr;
    ''', sethandler, 32))
    getter = plan.alloc(bytes(32))
    plan.put(getter, assemble(f'''
        {c('r12', AFTRK_KEY)} cmp r0,r12; beq mine;
        ldr.w pc,={GET_PROPERTY | 1};
        mine: ldr.w pc,={choice | 1};
    ''', getter, 32))
    getter |= 1
    sync = plan.alloc(bytes(256))
    raw = sync_shared_code(sync, BUILTIN_MAX)
    if len(raw) > 256:
        raise ValueError('Shared cache routine exceeds its slot')
    plan.put(sync, raw)
    loader = plan.alloc(bytes(416))
    plan.put(loader, assemble(f'''
        push {{r3-r7,lr}};
        {c('r4', TRK_CELL)} movs r0,#{BUSY}; str r0,[r4];
        {c('r0', AFTRK_KEY)} {invoke(getter)} cmp r0,#{CHOICE_OFF}; beq idle;
        {c('r0', lay['total'])} movs r1,#0; {invoke(POOL_ALLOC)}
        cmp r0,#0; beq fail; mov r5,r0; tst r5,#7; bne fail_free;
        mov r0,r5; {c('r1', blob)} {c('r2', len(code))} {invoke(MEMCPY, thumb=False)}
        {c('r0', lay['ctx'])} add r0,r5,r0; {c('r1', lay['total'] - lay['ctx'])} {invoke(BZERO)}
        {c('r6', lay['api'])} add r6,r5,r6;
        movs r0,#{ABI}; str r0,[r6]; movs r0,#{API_BYTES}; str r0,[r6,#4];
        {c('r0', getter)} str r0,[r6,#8];
        {c('r0', noop | 1)} str r0,[r6,#12]; {c('r0', sethandler | 1)} str r0,[r6,#16];
        dmb ish; str r5,[r4];
        mov r0,r5; {c('r1', len(code))} {invoke(sync)}
        cmp r0,#1; bne fail_free;
        {c('r7', lay['ctx'])} add r7,r5,r7;
        mov r0,r6; mov r1,r7; orr r3,r5,#1; blx r3;
        cmp r0,#1; bne fail_free;
        {c('r0', lay['slot'])} ldr r3,[r5,r0]; tst r3,#1; beq fail_free;
        mov r0,r6; mov r1,r7; blx r3;
        ldr r0,[r4]; {c('r1', imu_hook.TRK_RUNNING)} cmp r0,r1; blo fail;
        cmp r0,r5; beq fail;
        pop {{r3-r7,pc}};
        fail_free: {c('r0', FAILED)} str r0,[r4]; dmb ish;
        mov r0,r5; {invoke(POOL_FREE)}
        pop {{r3-r7,pc}};
        fail: {c('r0', FAILED)} str r0,[r4];
        pop {{r3-r7,pc}};
        idle: movs r0,#0; str r0,[r4];
        pop {{r3-r7,pc}};
    ''', loader, 416))
    if install_imu:
        imu_hook.add(plan, autostart=gyro_autostart, tracker=loader, clip_trigger=bool(gyro_autostart))
    else:
        plan.imu_tracker = loader
    plan.features['af_tracker'] = dict(
        payload_sha256=SHA256, payload_bytes=SIZE, source='modules/af_tracker/af_tracker.c',
        cell=hex(TRK_CELL), code=hex(blob), loader=hex(loader), property_shim=hex(getter),
        key=hex(AFTRK_KEY), layout={k: hex(v) for k, v in lay.items()},
        camera_verified=False)
    return loader
