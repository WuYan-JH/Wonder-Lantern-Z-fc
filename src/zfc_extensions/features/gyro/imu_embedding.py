"""IMU metadata for Gyroflow (imu-embedding) on Nikon Z fc C 1.81 (Capstone-verified)."""
from ...assembly import assemble, constant, jump
from . import builtin as evr_builtin
from ..modules import imu_hook

MOVFS_HOLDER = 0xC1810F14      # -> S: [0] open files, [1] newest id; ctx(id) = S + id*0x88 + 0x3F0
CTX_STRIDE, CTX_BASE, CTX_PATH = 0x88, 0x3F0, 0x64
MAX_FILES = 10
RECORDER = 0xC1F6A2FC          # movie recorder context
HOLDER_LITERALS = (0x102C7EB4, 0x102C82E0, 0x102C871C, 0x102C8DD0, 0x102C8F40)
RECORDER_LITERAL = 0x102ABC20
CTX_FN = 0x102C8E9E
CTX_FN_BYTES = bytes.fromhex('284909688a68824206db00eb001001ebc00000f57c707047')
OPEN_CALL = 0x102C8506
OPEN_CALL_BYTES = bytes.fromhex('584620f047fd')
OPEN_NEXT = 0x102C7ED8
OPEN_NEXT_BYTES = bytes.fromhex('404621f05ef8')
SIZES = dict(imu=176, frame=96)
FRAME_SITE = 0x1015D414
FRAME_STOCK = bytes.fromhex('20460ff3edfa04e0')
FRAME_ROUTINE = 0x1046C9F4     # stock thunk (b.w 0x10289D94)
FRAME_RESUME = 0x1015D426
FRAME_META = 0x144


def _payload():
    from .imu_embedding_payload import CODE, SHA256, SIZE, FRAME_HOOK
    if len(CODE) != SIZE:
        raise ValueError('imu-embedding payload is truncated')
    return CODE, SHA256, SIZE, FRAME_HOOK


def layout():
    return evr_builtin.layout(_payload()[2])


def check_stock(image):
    for literal in HOLDER_LITERALS:
        if image.words(literal, 1) != (MOVFS_HOLDER,):
            raise ValueError('Unexpected Z fc movie writer state literal')
    if image.words(RECORDER_LITERAL, 1) != (RECORDER,):
        raise ValueError('Unexpected Z fc movie recorder context literal')
    if image.read(CTX_FN, len(CTX_FN_BYTES)) != CTX_FN_BYTES:
        raise ValueError('Unexpected Z fc movie writer context lookup')
    if (image.read(OPEN_CALL, len(OPEN_CALL_BYTES)) != OPEN_CALL_BYTES or
            image.read(OPEN_NEXT, len(OPEN_NEXT_BYTES)) != OPEN_NEXT_BYTES):
        raise ValueError('Unexpected Z fc movie file open call')
    if image.words(MOVFS_HOLDER, 1) != (0,):
        raise ValueError('Movie writer state pointer is not zero in stock data')
    if image.read(FRAME_SITE, len(FRAME_STOCK)) != FRAME_STOCK:
        raise ValueError('Unexpected bytes at the Z fc frame hook site')


def frame_source(hook_offset, slot_offset):
    c = constant
    return f'''
        mov r0,r4;
        ldr.w r12,={FRAME_ROUTINE | 1}; blx r12;
        {c('r0', evr_builtin.AUTO_CELL)} ldr r0,[r0];
        lsrs r1,r0,#28; cmp r1,#0xC; bne done;
        tst r0,#7; bne done;
        {c('r1', slot_offset)} ldr r1,[r0,r1]; tst r1,#1; beq done;
        {c('r1', hook_offset | 1)} add r1,r0;
        ldr.w r0,[r4,#{FRAME_META}];
        blx r1;
        done: ldr.w pc,={FRAME_RESUME | 1};
    '''


def imu_source(autostart, tracker=None, extra=None):
    c = constant
    return f'''
        push {{r4, r5}};
        ldr.w r12, ={imu_hook.ACCEL_READ | 1}; blx r12;
        mov r4, r0;
        {c('r3', imu_hook.IMU_CELL)} ldr r3, [r3];
        cmp r3, #0; beq idle;
        blx r3;
        b stock;
        idle: cmp r4, #1; bne stock;
        {c('r3', evr_builtin.AUTO_CELL)} ldr r2, [r3];
        cmp r2, #{evr_builtin.REQUESTED}; beq start;
        cmp r2, #0; bne stock;
        {c('r2', MOVFS_HOLDER)} ldr r2, [r2];
        cmp r2, #0; beq stock;
        ldr r2, [r2]; cmp r2, #0; beq stock; cmp r2, #{MAX_FILES}; bhi stock;
        movs r2, #{evr_builtin.REQUESTED}; str r2, [r3];
        start: ldr.w r12, ={autostart | 1}; blx r12;
        stock: {imu_hook.tracker_tail(tracker, extra, done='tail_done')}
        tail_done: mov r0, r4;
        pop {{r4, r5}};
        cmp r0, #1; bne failed;
        ldr r0, [r4, #4];
        ldr.w pc, ={imu_hook.SUCCESS | 1};
        failed: ldr.w pc, ={imu_hook.FAILURE | 1};
    '''


def add(plan):
    code, sha, size, hook_offset = _payload()
    check_stock(plan.image)
    if plan.image.read(imu_hook.SITE, len(imu_hook.STOCK)) != imu_hook.STOCK:
        raise ValueError('Unexpected stock bytes at the Z fc IMU hook site')
    if plan.image.words(imu_hook.IMU_CELL, 1) != (0,):
        raise ValueError('IMU hook cell is not zero in stock data')
    started = evr_builtin.add(plan, code)
    tracker, extra = getattr(plan, 'imu_tracker', None), imu_hook.extras(plan)
    stub_size = SIZES['imu'] + (96 if tracker else 0) + 16 * len(extra)
    stub = plan.alloc(bytes(stub_size))
    raw = assemble(imu_source(started['autostart'], tracker, extra), stub, stub_size)
    for target in (imu_hook.ACCEL_READ, imu_hook.SUCCESS, imu_hook.FAILURE, started['autostart']) + \
            ((tracker,) if tracker else ()) + extra:
        if (target | 1).to_bytes(4, 'little') not in raw:
            raise ValueError('imu-embedding IMU hook lost a stock call or branch target')
    plan.put(stub, raw)
    plan.edit(imu_hook.SITE, jump(imu_hook.SITE, stub, len(imu_hook.STOCK)), 'imu-task-hook', expected=imu_hook.STOCK)
    if not 0 < hook_offset < len(code) or hook_offset & 1:
        raise ValueError('imu_frame_hook offset is outside the payload')
    frame = plan.alloc(bytes(SIZES['frame']))
    raw = assemble(frame_source(hook_offset, started['layout']['slot']), frame, SIZES['frame'])
    for target in (FRAME_ROUTINE, FRAME_RESUME):
        if (target | 1).to_bytes(4, 'little') not in raw:
            raise ValueError('imu-embedding frame hook lost the stock call or its return')
    plan.put(frame, raw)
    plan.edit(FRAME_SITE, jump(FRAME_SITE, frame, len(FRAME_STOCK)), 'frame-hook', expected=FRAME_STOCK)
    plan.features['imu_hook'] = dict(
        site=hex(imu_hook.SITE), code=hex(stub), cell=hex(imu_hook.IMU_CELL),
        callback='cb(stock_accel_result r0) in the stock IMU task after its accel read',
        dormant='Stock call and branches run unchanged while the cell is zero',
        autostart='an open movie clip',
        **(dict(tracker_cell=hex(imu_hook.TRK_CELL), tracker_loader=hex(tracker)) if tracker else {}),
        **(dict(every_tick=[hex(e) for e in extra]) if extra else {}))
    plan.features['imu_embedding'] = dict(
        payload_sha256=sha, payload_bytes=size, source='modules/imu_embedding/imu_embedding.c',
        excludes='gyro-evr (one IMU, IMU-task hook and built-in module)',
        imu_guard='IMU_ROOT (0xC1807DDC)[0] == 1 (TDK ICM-42605 required; accel-only Z fc units safely no-op)',
        always_on=True, menu=None,
        clip_detection=dict(holder=hex(MOVFS_HOLDER), open_files='S[0]', newest_id='S[1]',
                            context=f'S + id*{CTX_STRIDE:#x} + {CTX_BASE:#x}', path=f'ctx + {CTX_PATH:#x}',
                            hooked=False),
        imu_hook=hex(stub | 1),
        frame_hook=dict(site=hex(FRAME_SITE), code=hex(frame | 1), module_entry=hex(hook_offset),
                        meta=f'[r4 + {FRAME_META:#x}]', stock_call=hex(FRAME_ROUTINE | 1),
                        resume=hex(FRAME_RESUME | 1)),
        camera_verified=False)
    return started
