"""Gyro e-VR: in-body gyroscope stabilization and optional Gyroflow metadata track for Nikon Z fc C 1.81."""
from ...assembly import assemble, jump
from . import builtin as evr_builtin, frames, imu_embedding as gf
from ..modules import evr_hook, imu_hook
from .payload import CODE, FRAME_HOOK, SHA256, SIZE


def layout():
    return evr_builtin.layout(len(CODE))


def add(plan, install_imu=True):
    if len(CODE) != SIZE:
        raise ValueError('gyro e-VR payload is truncated')
    if not 0 < FRAME_HOOK < len(CODE) or FRAME_HOOK & 1:
        raise ValueError('imu_frame_hook offset is outside the gyro e-VR payload')
    gf.check_stock(plan.image)
    evr_hook.add(plan, request=True)
    started = evr_builtin.add(plan, CODE, choice=getattr(plan, 'gyro_choice', None))
    if install_imu:
        imu_hook.add(plan, autostart=started['autostart'], clip_trigger=True)
    else:
        plan.gyro_autostart = started['autostart']
    frame = plan.alloc(bytes(gf.SIZES['frame']))
    raw = assemble(gf.frame_source(FRAME_HOOK, started['layout']['slot']), frame, gf.SIZES['frame'])
    for target in (gf.FRAME_ROUTINE, gf.FRAME_RESUME):
        if (target | 1).to_bytes(4, 'little') not in raw:
            raise ValueError('gyro-evr frame hook lost the stock call or its return')
    plan.put(frame, raw)
    plan.edit(gf.FRAME_SITE, jump(gf.FRAME_SITE, frame, len(gf.FRAME_STOCK)), 'frame-hook', expected=gf.FRAME_STOCK)
    frames.add(plan, SIZE)
    plan.features['gyro_evr'] = dict(
        payload_sha256=SHA256, payload_bytes=SIZE,
        source='modules/gyro_evr/gyro_evr.c (-DEVR_PRODUCT)',
        imu_guard='IMU_ROOT (0xC1807DDC)[0] == 1 (TDK ICM-42605 required; accel-only Z fc units safely no-op)',
        camera_verified=False)
    plan.features['imu_embedding'] = dict(
        payload_sha256=SHA256, payload_bytes=SIZE,
        source='modules/gyro_evr/gyroflow_embed.inc (shared gyro-evr backend)',
        always_on=False, menu='Gyro e-VR -> Gyroflow data',
        clip_detection=dict(holder=hex(gf.MOVFS_HOLDER), open_files='S[0]', newest_id='S[1]',
                            context=f'S + id*{gf.CTX_STRIDE:#x} + {gf.CTX_BASE:#x}', path=f'ctx + {gf.CTX_PATH:#x}',
                            hooked=False),
        frame_hook=dict(site=hex(gf.FRAME_SITE), code=hex(frame | 1), module_entry=hex(FRAME_HOOK),
                        meta=f'[r4 + {gf.FRAME_META:#x}]', stock_call=hex(gf.FRAME_ROUTINE | 1),
                        resume=hex(gf.FRAME_RESUME | 1)),
        camera_verified=False)
    return started
