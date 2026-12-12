"""Run the actual Thumb-2 LUT catalogue/menu code without needing a Nikon download."""
import struct
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)
from zfc_extensions.features.photo import photo_lut as lut, photo_lut_catalog as cat, photo_lut_ui as ui
from zfc_extensions.features.photo import imenu_page2 as imenu
from zfc_extensions.assembly import assemble

BASE, CACHE, HDR, MENU, SCRATCH = 0x20000000, 0x20030000, 0x20040000, 0x20100000, 0x20150000
PREVIEW, SNAP, HUD, POPUP = BASE + 0x41000, BASE + 0x42000, BASE + 0x45000, BASE + 0x45100
STOP, NEXT, STACK = 0x20160000, 0x20160004, 0x20180000
REGS = (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)


def entry(name, title='Test', *, attrs=32, size=lut.YF4_FILE_BYTES, short='', magic=b'ZYF4'):
    rec = bytearray(0x220)
    rec[:len(short)] = short.encode()
    data = name.encode('utf-16le')
    rec[14:14 + len(data)] = data
    rec[0x20e] = attrs
    struct.pack_into('<Q', rec, 0x218, size)
    header = bytearray(512)
    header[:4] = magic
    header[48:48 + len(title)] = title.encode()
    return bytes(rec), name or short, size, bytes(header)


class Camera:
    def __init__(self, patch=None, report=None):
        self.u = u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        u.mem_map(0x10000000, 0x700000)
        u.mem_map(BASE, 0x200000)
        u.mem_map(0xc1800000, 0x900000)
        self.opened, self.labels, self.records = [], {}, []
        self.saved = None
        self.reads = 0
        self.hooks = {}
        if patch is None:
            # Use the same UI code generator and core table as the integrated card.
            self.core = BASE
            self.state = MENU + 44
            self.cursor = BASE + 0x10000
            self.menu = {key: BASE + 0x8000 + 4*i for i, key in enumerate((
                'get', 'ensure', 'text', 'text_ascii', 'cfg_write', 'cfg_read', 'show_error', 'page_return'))}
            plan = SimpleNamespace(card=True, alloc=self.alloc)
            page = ui.prepare(plan, self.menu, SimpleNamespace(alloc=lambda *args: 0), 0)
            for key, code in page['codes'].items():
                pos = self.menu[key]
                u.mem_write(pos, assemble(code, pos, ui.SIZES[key]))
            self.func = self.menu
            self.put(self.menu['plut_core_cell'], BASE)
            u.mem_write(BASE, lut.build_core(BASE, self.menu['get'], 44, 0, 0, 0, PREVIEW,
                       CACHE, HDR, self.alloc(b'OFF\0'), self.alloc(b'(Empty)\0'), 0, HUD,
                       self.menu['ensure'], self.func['plut_get'], True, SNAP,
                       self.alloc(cat.DIRECTORY + b'\0'), popup_state=POPUP))
        else:
            u.mem_write(BASE, patch.tail)
            self.core = int(report['photo_lut']['hook'], 16) & ~1
            self.menu, self.func, self.im = [
                {k: int(v, 16) & ~1 for k, v in report[key]['functions'].items()}
                for key in ('menu_framework', 'photo_lut_control', 'imenu_page2')]
            self.state = MENU + report['photo_lut_control']['state_offset']
            self.istate = MENU + report['imenu_page2_state']['state_offset']
            self.page = MENU + report['photo_lut_control']['page_offset']
            self.put(self.page + 40, int(report['menu_framework']['pages']['976']['metadata'], 16))
        for name in ('get', 'ensure'):
            self.service(self.menu[name], lambda *_: MENU)
        self.service(self.menu['text_ascii'], self.text)
        self.service(self.menu['text'], lambda *_: 0)
        self.service(self.menu['cfg_write'], self.write_cfg)
        self.service(self.menu['cfg_read'], self.read_cfg)
        self.service(self.menu['page_return'], lambda *_: 0)
        self.service(ui.UI_OPEN_PAGE, lambda *_: 0)
        self.service(cat.FS_ENUM, self.enumerate)
        self.service(NEXT, self.advance)
        self.service(lut.FS_OPEN, self.open)
        self.service(lut.FS_READ, self.read)
        self.service(lut.FS_SEEK, self.seek)
        self.service(lut.FS_CLOSE, lambda *_: 0)
        self.service(lut.CACHE_CLEAN_INVALIDATE, lambda *_: 0)
        self.service(lut.CACHE_CLEAN, lambda *_: 0)

    def alloc(self, data):
        pos = self.cursor
        self.cursor += (len(data) + 3) & ~3
        self.u.mem_write(pos, data)
        return pos

    def put(self, address, value):
        self.u.mem_write(address, struct.pack('<I', value))

    def word(self, address):
        return struct.unpack('<I', self.u.mem_read(address, 4))[0]

    def cstr(self, address):
        return bytes(self.u.mem_read(address, 128)).split(b'\0')[0].decode('ascii')

    def service(self, address, fn):
        if address not in self.hooks:
            self.u.hook_add(UC_HOOK_CODE, self.dispatch, begin=address, end=address)
        self.hooks[address] = fn

    def dispatch(self, u, pc, size, data):
        assert u.reg_read(UC_ARM_REG_SP) % 8 == 0
        result = self.hooks[pc](*(u.reg_read(r) for r in REGS))
        if result is not None:
            u.reg_write(UC_ARM_REG_R0, result & 0xffffffff)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def enumerate(self, path, attrs, callback, _):
        assert self.cstr(path) == 'A:\\ZFC\\LUT\\' and attrs == 0x27 and callback & 1
        self.callback = callback
        self.resume = self.u.reg_read(UC_ARM_REG_LR)
        self.iterator = iter(self.records)
        return self.advance(0)

    def advance(self, stop, *_):
        record = None if stop else next(self.iterator, None)
        if record is None:
            self.u.reg_write(UC_ARM_REG_LR, self.resume)
            return 0
        self.u.mem_write(SCRATCH, record[0])
        self.u.reg_write(UC_ARM_REG_R0, SCRATCH)
        self.u.reg_write(UC_ARM_REG_LR, NEXT | 1)
        self.u.reg_write(UC_ARM_REG_PC, self.callback)

    def open(self, path, *_):
        name = self.cstr(path)
        assert name.startswith(cat.DIRECTORY.decode())
        self.opened.append(name)
        self.current = self.files.get(name[len(cat.DIRECTORY):])
        self.pos = 0
        return 7 if self.current else -1

    def seek(self, fd, offset, whence, result):
        self.position(fd, offset, whence)
        self.put(result, self.pos)
        # C 1.81 seek returns a boolean, unlike read/close.
        return 1

    def position(self, fd, offset, whence, *_):
        assert fd == 7 and whence in (0, 2)
        self.pos = (self.current[2] if whence == 2 else 0) + offset
        return self.pos

    def use_stock_fs(self, eg):
        """Run the C 1.81 directory iterator, read and seek wrappers in the ROM.

        Bypass the RTOS queue and emulate storage underneath these functions.
        In particular the test supplies file positions, never a seek success code.
        """
        self.u.mem_write(0x10020000, eg[:0x6e0000])

        def redirect(address):
            return lambda *_: self.u.reg_write(UC_ARM_REG_PC, address | 1)

        def enumerate_dir(path, attrs, callback, _):
            request = 0xc1d65468
            self.u.mem_write(request + 0x74, struct.pack('<3I', path, attrs, callback))
            self.u.reg_write(UC_ARM_REG_PC, 0x102c6993)

        def first(path, handle, *_):
            assert self.cstr(path) == cat.DIRECTORY.decode()
            self.iterator = iter(self.records)
            self.put(handle, 42)
            return 0

        def advance(handle, dest, *_):
            assert handle == 42
            record = next(self.iterator, None)
            if record is None:
                return 0x80000030
            self.u.mem_write(dest, record[0])
            return 0

        self.service(cat.FS_ENUM, enumerate_dir)
        self.service(0x1019890c, lambda ptr, size, *_: self.u.mem_write(ptr, bytes(size)) or 0)
        self.service(0x102c5d96, lambda *_: 0)
        self.service(0x102b9fc2, first)
        self.service(0x102ba0b6, advance)
        self.service(0x102ba0d4, lambda *_: 0)
        self.service(lut.FS_SEEK, redirect(0x102846e4))
        self.service(0x10291bce, self.position)
        self.service(lut.FS_READ, redirect(0x1028465e))
        self.service(0x1029178a, self.read)

    def read(self, fd, dest, count, result):
        assert fd == 7 and self.pos == 0 and count == 512 and dest % 64 == 0
        self.reads += 1
        self.u.mem_write(dest, self.current[3])
        self.put(result, len(self.current[3]))
        self.pos += len(self.current[3])
        return 0

    def text(self, address, slot, *_):
        self.labels[slot] = self.cstr(address)
        return 0

    def write_cfg(self, magic, address, *_):
        assert magic == ui.MAGIC
        self.saved = bytes(self.u.mem_read(address, 16))
        return 1

    def read_cfg(self, magic, address, *_):
        assert magic == ui.MAGIC
        self.u.mem_write(address, self.saved)
        return 1

    def call(self, target, *args, stop=STOP):
        u = self.u
        for reg, value in zip(REGS, args):
            u.reg_write(reg, value)
        u.reg_write(UC_ARM_REG_LR, stop | 1)
        u.reg_write(UC_ARM_REG_SP, STACK)
        u.emu_start(target | 1, stop & ~1, count=5000000)
        assert u.reg_read(UC_ARM_REG_PC) == stop & ~1 and u.reg_read(UC_ARM_REG_SP) == STACK
        return u.reg_read(UC_ARM_REG_R0)

    def scan(self, entries, *, fallback=False):
        self.files = {record[1]: record for record in entries}
        self.records = [] if fallback else entries
        count = self.call(self.core + lut.ENTRY_SCAN, 1)
        address = SCRATCH + 0x400
        self.u.mem_write(address, bytes([255]) * (ui.ROWS + 1))
        length = self.call(self.func['plut_list'], address)
        assert length == count + 1 and self.u.mem_read(address + length, 1)[0] == 255
        return list(self.u.mem_read(address, length))

    def names(self, slots):
        return [self.cstr(self.call(self.core + lut.ENTRY_NAME, i)) for i in slots]


def check_card_menus(test, patch, features, eg):
    """Exercise the linked menu page, both i-menu rows and the final file path."""
    cam = Camera(patch, features)
    cam.use_stock_fs(eg)
    for native in ('CURRENT', 'STRIP_BIND', 'STRIP_SET_TYPE', 'STRIP_SET_CBS', 'STRIP_REFRESH',
                   'STRIP_REFRESH_DIM', 'STRIP_DISP_SEL', 'STRIP_TITLE_CREATE', 'STRIP_CONSUME'):
        cam.service(getattr(imenu, native), lambda *_: 0)
    cam.service(cam.im['imenu_get'], lambda *_: 0x52)
    cam.service(cam.im['imenu_strip_title'], lambda *_: 0)
    cam.service(imenu.STRIP_DISPATCH_DONE, lambda *_: cam.u.reg_write(UC_ARM_REG_PC, STOP | 1))
    bound = []
    cam.service(imenu.STRIP_SET_ITEMS_2ROW, lambda *args: bound.append(args) or 0)
    count = lut.LUT_SLOTS
    records = [entry(f'{i:02d}-look.YF4', f'Film {i}') for i in range(1, count + 1)]
    slots = cam.scan(records[::-1])
    test.assertEqual(slots, list(range(count + 1)))
    cam.call(cam.func['plut_open'])
    test.assertEqual(cam.word(cam.word(cam.page + 40) + 20), (ui.VISIBLE << 16) | (count + 1))
    cam.put(cam.page + 22, ((count // ui.VISIBLE * ui.VISIBLE) << 16) | (count % ui.VISIBLE))
    cam.call(cam.func['plut_action'], cam.page)
    test.assertEqual(cam.word(cam.state), count)
    test.assertEqual(cam.call(cam.core + lut.ENTRY_OPEN, count), 7)
    test.assertTrue(cam.opened[-1].endswith(records[-1][1]))
    cam.call(cam.im['imenu_strip_dispatch'])
    ids, top = cam.istate + imenu.STRIP_BOT_IDS, cam.istate + imenu.STRIP_LUT_TOP
    test.assertEqual(bound, [(count + 1, 1, ids, top)])
    test.assertEqual(list(cam.u.mem_read(cam.istate + imenu.STRIP_VALS, len(slots))), slots)
    images = struct.unpack(f'<{len(slots)}H', cam.u.mem_read(ids, 2 * len(slots)))
    test.assertEqual(len(set(images)), len(slots))
    for i in (0, 17, count):
        cam.call(cam.im['imenu_strip_cb0'], i)
        test.assertEqual(cam.word(cam.state), i)
    test.assertEqual(cam.labels[imenu.PLUT_TITLE_SLOT].strip(), f'{count} Film {count}')
    cam.call(cam.im['imenu_strip_cb1'], 0, 2)
    test.assertEqual(cam.word(cam.state + ui.STRENGTH), 2)
    test.assertTrue(all(cam.word(top + i * 20 + 8) == 2 for i in slots))
    test.assertEqual(cam.reads, count)


class TestCatalog(unittest.TestCase):
    def test_directory_size_and_cached_boot_preview(self):
        cam = Camera()
        cam.service(lut.FS_SEEK, lambda *_: self.fail('seek with known directory size'))
        files = [entry(f'{i:02d}.YF4') for i in range(1, 35)]
        block = struct.pack('<I', lut.MIPU_MAGIC) + bytes(i % 256 for i in range(lut.MIPU_TOTAL_BYTES - 4))
        header = bytearray(files[16][3])
        header[lut.MIPU_BLOCK_OFFSET:lut.MIPU_BLOCK_OFFSET + len(block)] = block
        files[16] = (*files[16][:3], bytes(header))
        self.assertEqual(cam.scan(files[::-1]), list(range(35)))
        cam.call(cam.func['plut_select'], 17)
        cam.put(CACHE, 0)
        cam.opened.clear()
        cam.reads = 0
        cam.u.mem_write(PREVIEW, bytes(len(block)))
        boot = BASE + 0x48000
        src = lut._boot_preview_asm(cam.menu['ensure'], cam.func['plut_get'],
                                    cam.core + lut.ENTRY_SCAN, CACHE, PREVIEW, SNAP)
        cam.u.mem_write(boot, assemble(src, boot, lut.BOOT_BYTES))
        self.assertEqual(cam.call(boot), 1)
        self.assertEqual((len(cam.opened), cam.reads), (34, 34))
        self.assertEqual(cam.u.mem_read(PREVIEW, len(block)), block)
        self.assertEqual(cam.call(cam.core + lut.ENTRY_SCAN, 0), 34)
        self.assertEqual((len(cam.opened), cam.reads), (34, 34))

    def test_card_callbacks_during_boot(self):
        cam = Camera()
        cam.service(cat.FS_ENUM, lambda *_: self.fail('scan outside loader'))
        cam.service(lut.FS_OPEN, lambda *_: self.fail('file open outside loader'))
        cam.put(cam.state, 17)
        for value in (0, 2):
            cam.put(CACHE, value)
            cam.call(cam.core + lut.ENTRY_PICKER, 17)
            for ui_flag in (0, 1):
                self.assertEqual(cam.call(cam.core + lut.ENTRY_PREVIEW, cam.state, 17, ui_flag), 0)
            self.assertEqual(cam.call(cam.core + lut.ENTRY_NEXT, 0, 1), 0)
            # An active slot must be ignored before touching the capture context.
            cam.call(cam.core + lut.ENTRY_HOOK, 0, 0, lut.SITE_MAIN)
        self.assertEqual(cam.word(cam.state), 17)

    def test_off_live_view_after_scan(self):
        cam = Camera()
        cam.scan([entry(f'{i:02d}.YF4') for i in range(34)])
        for address in (cat.FS_ENUM, lut.FS_OPEN, lut.FS_SEEK, lut.FS_READ, lut.FS_CLOSE,
                        lut.POOL_ALLOC, lut.POOL_FREE, lut.PROP_SET, lut.RTOS_SLEEP,
                        lut.MIPU_WRITE_CMAT, lut.MIPU_WRITE_TONE, lut.MIPU_WRITE_Y2C, lut.MIPU_WRITE_HSL):
            cam.service(address, lambda *_, a=address: self.fail(f'unexpected idle call at {a:#x}'))
        gate = BASE + 0x50000
        src = lut._mipu_hook_asm(cam.menu['get'], cam.state - MENU, PREVIEW, SNAP,
                                 popup_tick=cam.core + lut.ENTRY_POPUP_TICK)
        cam.u.mem_write(gate, assemble(src, gate, lut.MIPU_HOOK_BYTES))
        # Mock stock parameter application, preserving its saved registers.
        resume = lut.MIPU_APPLY_RESUME
        cam.u.mem_write(resume, assemble('movs r0,#0;pop.w {r4-r8,pc};', resume, 16))
        handle, frame, cmat = SCRATCH + 0x800, SCRATCH + 0x900, SCRATCH + 0xb00
        cam.put(lut.VG_UI_PHASE, 1)
        cam.put(frame + 0x54, cmat)
        for i in range(256):
            cam.put(lut.MS_CLOCK, i * 1000)
            for k, site in enumerate(lut.MIPU_LV_RETURN_SITES[-2:]):
                cam.put(handle + 4, k)
                cam.put(cmat, i * 2 + k)
                self.assertEqual(cam.call(gate, handle, frame, 0, 0, stop=site), 0)
                self.assertEqual(cam.word(SNAP + k * lut.STOCK_SNAP_BYTES + lut.SNAP_CMAT), i * 2 + k)
            cam.call(cam.core + lut.ENTRY_TICK)
        self.assertEqual(cam.word(cam.state), 0)
        self.assertEqual(cam.reads, 34)

    def test_oversize_and_changed_files(self):
        cam = Camera()
        closed = []
        cam.service(lut.FS_CLOSE, lambda fd, *_: closed.append(fd) or 0)
        self.assertEqual(cam.scan([entry('big.YF4', size=(1 << 32) + lut.YF4_FILE_BYTES)]), [0])
        self.assertEqual(cam.reads, 0)
        self.assertEqual(cam.scan([entry('film.YF4')]), [0, 1])
        cam.put(cam.state + lut.ST_TABLE, SCRATCH + 0x1000)
        for file, error in ((entry('film.YF4', size=512), lut.R_FS_SIZE),
                            (entry('film.YF4', magic=b'XXXX'), lut.R_FS_READ)):
            cam.files[file[1]] = file
            self.assertEqual(cam.call(cam.core + lut.ENTRY_ENSURE, cam.state, 1), error)
            self.assertEqual(cam.word(cam.state + lut.ST_LOADED_SLOT), 0)
        self.assertEqual(closed, [7] * 4)

    def test_seek_result_and_empty_menu_diagnostics(self):
        cam = Camera()
        closed = []
        cam.service(lut.FS_CLOSE, lambda fd, *_: closed.append(fd) or 0)
        # Missing directory size forces the compatibility path on an open file.
        rec, name, _, hdr = entry('film.YF4', size=0)
        files = [(rec, name, lut.YF4_FILE_BYTES, hdr)]
        for failed_origin in (2, 0):
            def seek(fd, offset, origin, out):
                # Even if the output word looks correct, a failed seek must
                # close this file without reading its header.
                cam.seek(fd, offset, origin, out)
                return int(origin != failed_origin)
            cam.service(lut.FS_SEEK, seek)
            self.assertEqual(cam.scan(files), [0])
            self.assertEqual(cam.reads, 0)
            cam.call(cam.func['plut_rows'], 0)
            self.assertEqual(cam.labels[ui.ROW_LABEL_SLOTS[0]], 'OFF D01 O01 S00 R00 *')
        cam.service(lut.FS_SEEK, cam.seek)
        self.assertEqual(cam.scan([entry('film.YF4', magic=b'XXXX')]), [0])
        cam.call(cam.func['plut_rows'], 0)
        self.assertEqual(cam.labels[ui.ROW_LABEL_SLOTS[0]], 'OFF D01 O01 S01 R01 *')
        self.assertEqual(cam.scan(files), [0, 1])
        cam.call(cam.func['plut_rows'], 0)
        self.assertEqual(cam.labels[ui.ROW_LABEL_SLOTS[0]], 'OFF *')
        self.assertEqual(closed, [7] * 4)

    def test_empty_and_filtering(self):
        cam = Camera()
        self.assertEqual(cam.scan([]), [0])
        self.assertEqual(cam.scan([entry('._fake.YF4'), entry('folder.YF4', attrs=16),
                                   entry('hide.YF4', attrs=2), entry('x.cube'), entry('bad.yf4', size=512),
                                   entry('broken.YF4', magic=b'XXXX'), entry('a/b.yf4'),
                                   entry('a'*120+'.YF4')]), [0])
        self.assertEqual(cam.opened[-2:], [cat.DIRECTORY.decode()+s for s in ('bad.yf4', 'broken.YF4')])

    def test_mixed_and_numbered(self):
        cam = Camera()
        files = [entry('z.YF4', 'Z'), entry('LUT04.YF4', 'Four'), entry('a.yF4', 'A'),
                 entry('', 'Two', short='LUT2.YF4')]
        slots = cam.scan(files)
        self.assertEqual(slots, [0, 1, 2, 3, 4])
        self.assertEqual(cam.names(slots), ['OFF', 'A', 'Two', 'Z', 'Four'])
        self.assertEqual(cam.scan(files, fallback=True), [0, 2, 4])
        self.assertEqual(cam.call(cam.core + lut.ENTRY_NEXT, 0, 0xffffffff), 4)

    def test_short_alias_and_missing_title(self):
        cam = Camera()
        # Simulate a card which reports both names but accepts only the alias.
        short = 'MYFILM~1.YF4'
        rec, long, size, hdr = entry('My Film Look.YF4', '', short=short)
        slots = cam.scan([(rec, short, size, hdr)])
        self.assertEqual(cam.names(slots), ['OFF', 'My Film Look'])
        self.assertEqual(cam.opened, [cat.DIRECTORY.decode() + p for p in (long, short)])
        self.assertEqual(cam.call(cam.core + lut.ENTRY_OPEN, 1), 7)
        self.assertTrue(cam.opened[-1].endswith(short))
        rec, _, size, hdr = entry('月光.YF4', 'Moonlight', short=short)
        self.assertEqual(cam.names(cam.scan([(rec, short, size, hdr)])), ['OFF', 'Moonlight'])

    def test_old_numbered_settings(self):
        cam = Camera()
        cam.saved = struct.pack('<4I', 2, 16, 0, 0)
        cam.call(cam.func['plut_restore'])
        self.assertEqual(cam.scan([entry('film.YF4'), entry('LUT16.YF4')]), [0, 1, 16])
        self.assertEqual(cam.word(cam.state), 16)
        self.assertEqual(cam.word(cam.state + ui.STRENGTH), 2)
        cam.scan([entry(f'{i:02d}.YF4') for i in range(16)])
        self.assertEqual(cam.word(cam.state), 0)

    def test_sorted_selection_and_restore(self):
        cam = Camera()
        files = [entry(f'{i:02d}-film.YF4', f'Film {i}') for i in range(1, 35)]
        slots = cam.scan(files[::-1])
        self.assertEqual(cam.reads, 34)
        self.assertEqual(cam.names(slots)[-1], 'Film 34')
        cam.call(cam.func['plut_rows'], 0)
        self.assertEqual(cam.labels[ui.ROW_LABEL_SLOTS[34]], '34 Film 34')
        cam.call(cam.func['plut_select'], 34)
        self.assertEqual(cam.word(cam.state), 34)
        self.assertNotEqual(cam.word(cam.state + cat.SAVED_KEY), 0)
        cam.u.mem_write(cam.state, bytes(cat.STATE_BYTES))
        cam.call(cam.func['plut_restore'])
        cam.scan([entry('00-first.YF4')] + files)
        self.assertEqual(cam.word(cam.state), 35)
        cam.call(cam.core + lut.ENTRY_OPEN, 35)
        self.assertTrue(cam.opened[-1].endswith('34-film.YF4'))
        cam.scan(files[:-1])
        self.assertEqual(cam.word(cam.state), 0)

    def test_capacity(self):
        cam = Camera()
        files = [entry(f'x{i:02d}.YF4', f'X{i}') for i in range(70)]
        end = CACHE + lut.CACHE_BYTES
        cam.put(end, 0xfeedcafe)
        slots = cam.scan(files)
        self.assertEqual(slots, list(range(65)))
        cam.call(cam.func['plut_rows'], 0)
        self.assertEqual(len(cam.labels), 65)
        self.assertEqual(cam.labels[ui.ROW_LABEL_SLOTS[64]], '64 X63')
        self.assertEqual(cam.word(end), 0xfeedcafe)
        self.assertEqual(cam.call(cam.core + lut.ENTRY_NEXT, 64, 1), 0)
        self.assertEqual(len({imenu.icon_file(f'plut_{i}') for i in slots}), 65)


if __name__ == '__main__':
    unittest.main()
