"""CameraProfile for Nikon Z fc C 1.81 — every symbol verified by Capstone disassembly against Z_fc_0181.bin."""
import binascii
import functools
import hashlib
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Anchor:
    name: str
    address: int            # runtime code address
    stock: bytes            # unmodified stock bytes at `address`


REQUIRED = dict(
    natives=(
        'memset', 'memcpy', 'set_path', 'open', 'read', 'close', 'fd_close', 'fd_write',
        'pool_alloc', 'pool_free',
        'ipi_lock', 'ipi_unlock', 'ipi_call', 'ipi_wait_done',
        'accel_read',
        'cache_clean', 'cache_clean_invalidate',
        'image_pool_inactive', 'image_pool_alloc', 'image_pool_free', 'image_pool_avail', 'image_pool_inner',
        'vg_rect', 'vg_image', 'vg_geti', 'vg_seti', 'ptp_respond', 'file_delete', 'file_rename',
        'setting_read',
    ),
    data=(
        'loader_cell',
        'ui_service_phase',
        'smp_registry', 'cpu_count', 'ipi_slot', 'ipi_handler',
        'imu_success', 'imu_failure',
        'language_key', 'language_hans', 'language_hant',
        'fs_success', 'fs_create',
        'image_pool_count', 'image_pool_owner_tag', 'image_pool_dram',
        'jpeg_encode_calls',
        'ms_clock', 'view_kind', 'overlay_busy',
        'draw_target', 'osd_target', 'vg_blend', 'vg_blend_src',
    ),
    anchors=('imu_tick', 'pool_is_empty', 'pool_teardown', 'jpeg_encode'),
)


@dataclass(frozen=True)
class CameraProfile:
    key: str
    model: str
    firmware: str
    container_sha256: str
    stock_sha256: str
    stock_size: int
    base: int
    scatter: tuple
    scatter_table: int
    code: tuple
    alias: int
    ram: tuple
    card_dir: str
    resident_name: str
    natives: dict = field(default_factory=dict)
    data: dict = field(default_factory=dict)
    anchors: tuple = ()
    exports: dict = field(default_factory=dict)

    def runtime(self, offset):
        address = self.base + offset
        source, destination, length, _ = self.scatter
        return destination + address - source if source <= address < source + length else address

    def offset(self, address):
        if not self.code[0] <= address < self.base + self.stock_size:
            raise ValueError(f'{address:#x} is not in the {self.model} EG module')
        return address - self.base

    def anchor(self, name):
        for anchor in self.anchors:
            if anchor.name == name:
                return anchor
        raise KeyError(f'{self.model} profile has no anchor {name!r}')

    def export(self, name):
        if name not in self.exports:
            raise KeyError(f'{self.model} {self.firmware} exports no {name!r}')
        value = self.exports[name]
        return (value.address, value.stock) if isinstance(value, Anchor) else (value, b'')

    def missing(self):
        have = dict(natives=self.natives, data=self.data, anchors={a.name for a in self.anchors})
        return [f'{group}.{name}' for group, names in REQUIRED.items() for name in names if name not in have[group]]

    def verify(self, stock):
        problems = [f'missing {name}' for name in self.missing()]
        if len(stock) != self.stock_size or hashlib.sha256(stock).hexdigest() != self.stock_sha256:
            return problems + [f'not the stock {self.model} {self.firmware} EG module']
        if binascii.crc_hqx(stock, 0):
            problems.append('the module CRC-16 does not check')
        at = self.offset(self.scatter_table)
        if tuple(int.from_bytes(stock[at + 4 * i:at + 4 * i + 4], 'little') for i in range(4)) != self.scatter:
            problems.append('the initialized-data mapping differs')
        for anchor in self.anchors:
            at = self.offset(anchor.address)
            if stock[at:at + len(anchor.stock)] != anchor.stock:
                problems.append(f'{anchor.name} at {anchor.address:#x} does not hold its stock bytes')
        for name, value in self.exports.items():
            if isinstance(value, Anchor):
                at = self.offset(value.address)
                if not 0 < len(value.stock) <= 16 or stock[at:at + len(value.stock)] != value.stock:
                    problems.append(f'export {name} at {value.address:#x} does not hold its stock bytes')
            elif not 0 <= value < 1 << 32:
                problems.append(f'export {name} is not a 32-bit value')
        for name, address in self.natives.items():
            if not self.code[0] <= address & ~1 < self.code[1]:
                problems.append(f'native {name} at {address:#x} is outside the code range')
        return problems


@functools.lru_cache(maxsize=None)
def zfc_c181():
    from . import zfc_181
    return CameraProfile(
        key='zfc-c1.81',
        model='Nikon Z fc',
        firmware='C 1.81',
        container_sha256=zfc_181.CONTAINER_SHA256,
        stock_sha256=zfc_181.STOCK_SHA256,
        stock_size=zfc_181.STOCK_SIZE,
        base=zfc_181.BASE,
        scatter=zfc_181.SCATTER,
        scatter_table=zfc_181.SCATTER_TABLE,
        # Verified at Zfc 0x10119C50 & 0x10215628: 0xCC400000..0xCCB00000 (7 MiB writable DRAM copy of 0x10000000..0x106FFFFF)
        code=(0x10020000, 0x10700000),
        alias=0xCC400000 - 0x10000000,
        ram=(0xC1800000, 0xC7A00000),
        card_dir='ZFC',
        resident_name='EG198581.BIN',
        natives=dict(
            memset=0x1019890C,
            memcpy=0x10198A48,                      # ARM mode
            set_path=0x103370AE,
            open=0x103370B2,
            read=0x10337224,
            close=0x1033713E,
            fd_close=0x102C63FE,
            fd_write=0x102C647A,
            pool_alloc=0x1020DA74,
            pool_free=0x1020DA86,
            ipi_lock=0x10051978,                    # ARM mode
            ipi_unlock=0x100519A0,                  # ARM mode
            ipi_call=0x100519B0,                    # ARM mode
            ipi_wait_done=0x10051A54,               # ARM mode
            accel_read=0x1021911C,
            cache_clean=0x1020442C,
            cache_clean_invalidate=0x1020449C,
            image_pool_inactive=0x100CC1CE,
            image_pool_alloc=0x100CC1EE,
            image_pool_free=0x100CC264,
            image_pool_avail=0x100CC318,
            image_pool_inner=0x100CC56C,
            vg_rect=0x1046E370,
            vg_image=0x1046EBD0,
            vg_geti=0x10509914,
            vg_seti=0x1050989E,
            ptp_respond=0x10452EA0,
            file_delete=0x10337270,
            file_rename=0x10337306,
            setting_read=0x1045D964,
        ),
        data=dict(
            # Unused 44-byte page-0 menu record at 0xC18365F8..0xC1836623 (Setup container at 0xC1836624)
            page0_record=0xC18365F8,
            loader_cell=0xC1836604,                 # +0x0C of page-0 record
            ui_service_phase=0xC18233E4,
            smp_registry=0xC2A2EC10,
            cpu_count=0xC18EBAFC,
            ipi_slot=0xC2A126D8,
            ipi_handler=0x100527A8,
            # imu_tick at 0x10219842 (halfword-aligned) displaces 10 bytes through 0x1021984B (incl. `ldr r0, [r4, #4]`)
            imu_success=0x1021984C,
            imu_failure=0x102197B6,
            imu_root=0xC1807DDC,                    # byte[0]: 0 = 0x1D accel-only, 1 = 0x68 ICM-42605 6-axis gyro+accel
            language_key=0x1400,
            language_hans=26,
            language_hant=27,
            fs_success=0x04370080,
            fs_create=0x301,
            image_pool_count=0x50,
            image_pool_owner_tag=0,
            image_pool_dram=(0x8A600000, 0xBF300000),
            jpeg_encode_calls=(0x100A621A, 0x100A6388, 0x100A65C4, 0x100A6732, 0x100A68CE),
            ms_clock=0xC18EBB60,
            view_kind=0xC182CF20,
            overlay_busy=(0xC2016B20, 0xC2016B14),  # base 0xC2016A78 + 0xA8, + 0x9C
            draw_target=0xC180877C,
            osd_target=2,
            vg_blend=0x1104,
            vg_blend_src=0x2000,
        ),
        anchors=(
            # 0x10219842: bl 0x1021911c; cmp r0, #1; bne 0x102197b6; ldr r0, [r4, #4] (10 B for halfword-aligned jump)
            Anchor('imu_tick', 0x10219842, bytes.fromhex('fff76bfc0128b5d16068')),
            Anchor('pool_is_empty', 0x100CC3D2, bytes.fromhex('70b5054600f0c9f82846')),
            Anchor('pool_teardown', 0x100CC3EC, bytes.fromhex('70b50124064600f0bbf8')),
            Anchor('jpeg_encode', 0x10096F7E, bytes.fromhex('2de9f041012605460021')),
        ),
        exports=_zfc_c181_exports(),
    )


def _zfc_c181_exports():
    return {
        'mem.ram_lo': 0xC1800000,
        'mem.ram_hi': 0xC7A00000,
        'libc.memcpy_arm': 0x101989BC,
        # Z fc extended M-mode 900s flag getter (property key 0x10C1 on Z fc, vs 0x11A3 on Z30!)
        'prop.read_flag': Anchor('prop.read_flag', 0x100F2D50, bytes.fromhex('38b50c4600212160')),
        'prop.extended_m_key': 0x10C1,
        # MTP GetObjectPropList builder
        'mtp.prop_list_object': Anchor('mtp.prop_list_object', 0x1059C608, bytes.fromhex('2de9f05f92468346')),
        'mtp.handle_to_file': 0x10335336 | 1,
        'mtp.record_acquire': 0x10459E20 | 1,
        'mtp.record_release': 0x10459B00 | 1,
        'mtp.count_only': 0xC29B7750 + 0x7C,
        # Wi-Fi country table literal (holds 0x115B82CC)
        'wifi.country_table_ref': Anchor('wifi.country_table_ref', 0x101F3184, bytes.fromhex('cc825b11')),
        'wifi.country_table': 0x115B82CC,
        # Video orientation mux hooks
        'video.orientation': 0x10218AD6 | 1,
        'video.mux_configure': Anchor('video.mux_configure', 0x102ECAE2, bytes.fromhex('2de9f041f8b1f1b10a68')),
        'video.mux_configure_error': 0x102ECB28 | 1,
        'video.matrix_copy': Anchor('video.matrix_copy', 0x102EBF02, bytes.fromhex('aff6f8110ba8acf69eed')),
        'video.stock_matrix': 0x102EB50C,
        # Focal length display widget
        # 0x10329B2A (halfword-aligned): movs r0,#0x3b; bl 0x10325168; cmp r0,#0; beq 0x10329b7a (10 B)
        'lv.focal_gate_call': Anchor('lv.focal_gate_call', 0x10329B2A, bytes.fromhex('3b20fbf71cfb002822d0')),
        'lv.focal_resume': 0x10329B34 | 1,
        'lv.focal_zero': 0x10329B7A | 1,
        'lv.widget_gate': 0x10325168 | 1,
        'lv.widget_table': 0x107439D0,
        'lv.focal_value': 0xC2016C84 + 0x370,
        # Firmware version banner & OSD ready banner
        'fw.version_setter': Anchor('fw.version_setter', 0x104D0262, bytes.fromhex('f8b50d001446074628d0')),
        'fw.version_resume': 0x104D026C | 1,
        'fw.version_null': 0x104D02BE | 1,
        'osd.image_draw': Anchor('osd.image_draw', 0x103BC570, bytes.fromhex('b2f02efb17b000bd')),
    }


PROFILES = {'zfc-c1.81': zfc_c181}
DEFAULT = 'zfc-c1.81'


def get(key=DEFAULT):
    if key not in PROFILES:
        raise ValueError(f'Unknown camera profile {key!r} (known: {", ".join(PROFILES)})')
    return PROFILES[key]()
