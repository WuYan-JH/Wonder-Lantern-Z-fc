"""Dormant IMU-task hook for Nikon Z fc C 1.81 (Capstone-verified).

Stock IMU task loop around 0x1021983E..0x1021984C:
    0x1021983E: ldr r0, [r4, #4]
    0x10219840: adds r0, #0x20
    0x10219842: bl 0x1021911C           ; <-- SITE (2 mod 4, 10-byte window, matches card loader!)
    0x10219846: cmp r0, #1
    0x10219848: bne 0x102197B6          ; FAILURE
    0x1021984A: ldr r0, [r4, #4]        ; displaced 2-byte instruction, replayed on success
    0x1021984C: ldr.w r2, [r0, #0xac]   ; SUCCESS

Using 0x10219842 (10 bytes, zero inbound mid-window branches) matches the resident card
loader's IMU hook site byte-for-byte so card builds perform a clean atomic takeover at
0x10219842 while replaying `ldr r0, [r4, #4]` on the success path before jumping to 0x1021984C.
"""
from ...assembly import assemble, jump

SITE = 0x10219842
SUCCESS = 0x1021984C
FAILURE = 0x102197B6
ACCEL_READ = 0x1021911C
# bl 0x1021911C; cmp r0,#1; bne 0x102197B6; ldr r0,[r4,#4] (10 bytes, matches card_loader.IMU_SITE)
STOCK = bytes.fromhex('fff76bfc 0128 b5d1 6068')
IMU_CELL = 0xC183661C         # +0x24 of page-0 record 0xC18365F8

TRK_CELL = 0xC18365FC         # +0x04 of page-0 record 0xC18365F8: built-in AF-C tracker
TRK_RUNNING = 0x10000         # below: states (0 idle, 2 busy, 0xFFFF failed); above: tick pointer
AFC_AREA_MODE = 0xC237CEF8    # u16: auto-area (6) | AF-C (2) / AF-F (4, movie) << 8
HALF = 0xC237FD80


def _autostart_idle(autostart, clip_trigger, done_label):
    if not autostart:
        return ''
    from ..gyro.builtin import AUTO_CELL, REQUESTED
    if not clip_trigger:
        return f'''
        cmp r4, #1; bne {done_label};
        movw r3, #{AUTO_CELL & 0xFFFF}; movt r3, #{AUTO_CELL >> 16}; ldr r3, [r3];
        cmp r3, #{REQUESTED}; bne {done_label};
        ldr.w r12, ={autostart | 1}; blx r12;'''
    from ..gyro.imu_embedding import MOVFS_HOLDER, MAX_FILES
    return f'''
        cmp r4, #1; bne {done_label};
        movw r3, #{AUTO_CELL & 0xFFFF}; movt r3, #{AUTO_CELL >> 16}; ldr r2, [r3];
        cmp r2, #{REQUESTED}; beq gyro_start;
        cmp r2, #0; bne {done_label};
        movw r2, #{MOVFS_HOLDER & 0xFFFF}; movt r2, #{MOVFS_HOLDER >> 16}; ldr r2, [r2];
        cmp r2, #0; beq {done_label};
        ldr r2, [r2]; cmp r2, #0; beq {done_label}; cmp r2, #{MAX_FILES}; bhi {done_label};
        movs r2, #{REQUESTED}; str r2, [r3];
        gyro_start: ldr.w r12, ={autostart | 1}; blx r12;'''


def source(autostart=None, tracker=None, extra=None, clip_trigger=False):
    if tracker:
        return tracker_source(autostart, tracker, extra, clip_trigger=clip_trigger)
    auto = f'idle:{_autostart_idle(autostart, clip_trigger, "stock")}' if autostart else ''
    return f'''
        push {{r4, r5}};
        ldr.w r12, ={ACCEL_READ | 1}; blx r12;
        mov r4, r0;
        movw r3, #{IMU_CELL & 0xFFFF}; movt r3, #{IMU_CELL >> 16}; ldr r3, [r3];
        cbz r3, {'idle' if autostart else 'stock'};
        blx r3;
        {'b stock;' if autostart else ''}{auto}
        stock: {call_extra(extra)}mov r0, r4;
        pop {{r4, r5}};
        cmp r0, #1; bne failed;
        ldr r0, [r4, #4];
        ldr.w pc, ={SUCCESS | 1};
        failed: ldr.w pc, ={FAILURE | 1};
    '''


def extras(plan):
    return tuple(getattr(plan, 'imu_extras', ()))


def call_extra(extra):
    if not extra:
        return ''
    calls = extra if isinstance(extra, (tuple, list)) else (extra,)
    return ''.join(f'ldr.w r12, ={e | 1}; blx r12; ' for e in calls)


def tracker_tail(tracker, extra=None, done='stock'):
    if not tracker:
        return call_extra(extra)
    return f'''{call_extra(extra)}movw r3, #{TRK_CELL & 0xFFFF}; movt r3, #{TRK_CELL >> 16}; ldr r3, [r3];
        cmp r3, #{TRK_RUNNING}; blo trk_start;
        mov r0, r4; blx r3;
        b {done};
        trk_start: cbnz r3, {done};
        cmp r4, #1; bne {done};
        movw r3, #{AFC_AREA_MODE & 0xFFFF}; movt r3, #{AFC_AREA_MODE >> 16}; ldrh r3, [r3];
        movw r2, #0x0406; cmp r3, r2; beq trk_load;
        movw r2, #0x0206; cmp r3, r2; bne {done};
        movw r3, #{HALF & 0xFFFF}; movt r3, #{HALF >> 16}; ldr r3, [r3];
        cmp r3, #0; beq {done};
        trk_load: ldr.w r12, ={tracker | 1}; blx r12;
'''


def tracker_source(autostart, tracker, extra=None, clip_trigger=False):
    gyro = _autostart_idle(autostart, clip_trigger, 'trk')
    return f'''
        push {{r4, r5}};
        ldr.w r12, ={ACCEL_READ | 1}; blx r12;
        mov r4, r0;
        movw r3, #{IMU_CELL & 0xFFFF}; movt r3, #{IMU_CELL >> 16}; ldr r3, [r3];
        cbz r3, idle;
        blx r3;
        b trk;
        idle:{gyro}
        trk: {tracker_tail(tracker, extra)}
        stock: mov r0, r4;
        pop {{r4, r5}};
        cmp r0, #1; bne failed;
        ldr r0, [r4, #4];
        ldr.w pc, ={SUCCESS | 1};
        failed: ldr.w pc, ={FAILURE | 1};
    '''


def add(plan, autostart=None, tracker=None, extra=None, clip_trigger=False):
    extra = tuple(extra or ()) if isinstance(extra, (tuple, list)) else ((extra,) if extra else extras(plan))
    if plan.image.read(SITE, len(STOCK)) != STOCK:
        raise ValueError('Unexpected stock bytes at the Z fc IMU hook site')
    if plan.image.words(IMU_CELL, 1) != (0,):
        raise ValueError('IMU hook cell is not zero in stock data')
    if tracker and plan.image.words(TRK_CELL, 1) != (0,):
        raise ValueError('Tracker cell is not zero in stock data')
    size = (224 if tracker else 128 if autostart else 96) + (64 if clip_trigger and autostart else 0) + 16 * len(extra)
    code = plan.alloc(bytes(size))
    raw = assemble(source(autostart, tracker, extra, clip_trigger=clip_trigger), code, size)
    for target in (ACCEL_READ, SUCCESS, FAILURE) + ((autostart,) if autostart else ()) + ((tracker,) if tracker else ()) + extra:
        if (target | 1).to_bytes(4, 'little') not in raw:
            raise ValueError('IMU hook lost a stock call or branch target')
    plan.put(code, raw)
    plan.edit(SITE, jump(SITE, code, len(STOCK)), 'imu-task-hook', expected=STOCK)
    plan.features['imu_hook'] = dict(
        site=hex(SITE), code=hex(code), cell=hex(IMU_CELL),
        callback='cb(stock_accel_result r0) in the stock IMU task after its accel read',
        **(dict(every_tick=[hex(e) for e in extra]) if extra else {}),
        dormant='Stock call and branches run unchanged while the cell is zero',
        **(dict(tracker_cell=hex(TRK_CELL), tracker_loader=hex(tracker),
                tracker_trigger='zero cell + good read + auto-area AF-C (0xC237CEF8 = 0x0206) + half-press, '
                                'or auto-area AF-F (0x0406, movie)')
           if tracker else {}))
    return code
