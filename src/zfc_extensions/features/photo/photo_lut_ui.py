"""Photo LUT scrolling menu page for Nikon Z fc C 1.81 (saved to WL-PLUT.CFG, tag WPL2)."""
import struct
from ...assembly import assemble, constant as c, invoke as n
from ...host.photo_lut import SLOTS
from .photo_lut_catalog import SAVED_KEY, SCAN_COUNTS, SLOT_KEYS, STATE_BYTES
from ..menu.layout import EMPTY_SLOT, MAX_ROWS
from ..menu.slots import BLOCKS, page_slots, shared
from ..menu.ui import UI_OPEN_PAGE

PAGE_INDEX = 976
ROWS = len(SLOTS)
LIST_BYTES = (ROWS + 7) & ~7
VISIBLE = MAX_ROWS                           # rows per screen (8)
_SPARE, ROOT_SLOT, LABEL_SLOT, MARK_SLOT, CURRENT_SLOT = page_slots('plut', 1)
TITLE_SLOT = ROOT_SLOT
_ROWS_BASE, _ROWS_SIZE = BLOCKS['plut_rows']
# The native scroller can display any slice at any offset. Each selectable row
# owns its label, so touch scroll and button scroll see the same absolute list.
# The native text table ends at 299. Share only leaf controls, never their
# headers or parent values. menu.ui.render refreshes global labels first and
# then draws the active leaf (including this page) before binding widgets.
def _leaf_slots(key):
    base, count = BLOCKS[key]
    return range(base + 2, base + count - 1)


ROW_LABEL_SLOTS = (LABEL_SLOT, *range(_ROWS_BASE, _ROWS_BASE + _ROWS_SIZE),
                   MARK_SLOT, _SPARE, *shared('choice6', 'plut'), *shared('choice2', 'plut'),
                   *_leaf_slots('aspect'), *_leaf_slots('stamp'), *_leaf_slots('grain'))[:ROWS]
assert len(set(ROW_LABEL_SLOTS)) == len(ROW_LABEL_SLOTS) == ROWS
ROW_SLOTS = tuple((slot, EMPTY_SLOT) for slot in ROW_LABEL_SLOTS)
MAGIC = 0x324C5057  # 'WPL2'
STRENGTH = 64       # state: 0=100%, 1=75%, 2=50%, 3=25% (matches photo_lut.ST_STRENGTH)
HEADER = 104        # state: page header copy (7 words)
assert SAVED_KEY == HEADER + 28
SIZES = dict(
    plut_get=96, plut_list=128, plut_labels=320, plut_rows=640, plut_header=128,
    plut_open=352, plut_action=352, plut_select=224,
    plut_set_strength=192, plut_save=96, plut_save_record=640, plut_restore=640, plut_close=128,
)
TITLE = ('照片 LUT', '照片 LUT')


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    title = resources.alloc('Photo LUT', TITLE)
    slot_names = plan.alloc(struct.pack(f'<{len(SLOTS)}I', *(resources.alloc(s) for s in SLOTS)))
    core_cell = plan.alloc(bytes(4))
    f['plut_core_cell'] = core_cell
    path = plan.alloc(b'A:\\WL-PLUT.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='plut_get', close='plut_close',
        magic=MAGIC, enabled_offset=STRENGTH, selected_offset=0, fd_offset=4,
        enabled_max=3, selected_max=len(SLOTS) - 1,
        load_sound=False, restore_enabled=True, extra_offset=SAVED_KEY, extra_max=0x80000000,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'plut_save_record'), ('restore_settings', 'plut_restore'),
        ('settings_close', 'plut_close'))}
    codes['plut_get'] = (
        f'push {{r4,lr}};{call("get")}cmp r0,#0;beq done;'
        f'{c("r1", state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'
    )

    # Persist the filename key with WPL2 so inserting a new file cannot
    # silently switch the selected look. Slot 0 and numbered LUTs use key 0.
    codes['plut_save'] = f"""
        push {{r4,lr}};{call('plut_get')}cmp r0,#0;beq fail;
        ldr r1,[r0];cmp r1,#{ROWS};bhs fail;
        add r2,r0,#{SLOT_KEYS};ldr r1,[r2,r1,lsl #2];str r1,[r0,#{SAVED_KEY}];
        {call('plut_save_record')}pop {{r4,pc}};
        fail:movs r0,#0;pop {{r4,pc}};
    """

    def core(entry, reg='r2'):
        return f'{c(reg, core_cell)}ldr {reg},[{reg}];adds {reg},#{entry + 1};'

    def ui_preview(skip):
        return (f'{c("r3", core_cell)}ldr r3,[r3];cmp r3,#0;beq {skip};adds r3,#17;'
                'mov r0,r6;ldr r1,[r6];movs r2,#1;blx r3;')

    row_slots = plan.alloc(struct.pack(f'<{ROWS}H', *ROW_LABEL_SLOTS))
    off_ascii = plan.alloc(b'OFF\0')
    codes['plut_list'] = (
        'push {r4-r6,lr};mov r4,r0;movs r0,#0;strb r0,[r4];movs r5,#1;movs r6,#0;'
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq done;'
        f'more:mov r0,r6;movs r1,#1;{core(24)}blx r2;cmp r0,r6;bls done;mov r6,r0;'
        f'strb r6,[r4,r5];adds r5,#1;cmp r5,#{len(SLOTS)};blo more;b done;'
        'done:mov r0,r5;pop {r4-r6,pc};'
    )
    codes['plut_labels'] = (
        f'push {{r4,lr}};sub sp,#40;{c("r0", title)}movs r1,#{ROOT_SLOT};movs r2,#0;{call("text")}'
        f'{call("plut_get")}movs r4,#0;cmp r0,#0;beq ready;'
        f'ldr r4,[r0];cmp r4,#{len(SLOTS) - 1};it hi;movhi r4,#0;'
        f'ready:cmp r4,#0;beq fallback;'
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq fallback;'
        'mov r0,r4;adds r2,#21;blx r2;'
        'mov r1,sp;movs r2,#0;'
        'cp:ldrb r3,[r0,r2];strb r3,[r1,r2];cmp r3,#0;beq put_dyn;adds r2,#1;cmp r2,#23;blo cp;movs r3,#0;strb r3,[r1,r2];'
        f'put_dyn:mov r0,sp;movs r1,#{CURRENT_SLOT};movs r2,#0;{call("text_ascii")}b done;'
        f'fallback:{c("r0", slot_names)}ldr r0,[r0,r4,lsl #2];movs r1,#{CURRENT_SLOT};movs r2,#0;{call("text")}'
        'done:movs r0,#0;add sp,#40;pop {r4,pc};'
    )
    codes['plut_rows'] = (
        f'push {{r4-r11,lr}};sub sp,#{LIST_BYTES + 36};'
        f'{call("plut_get")}mov r6,r0;movs r4,#0;cmp r6,#0;beq ready;'
        f'ldr r4,[r6];cmp r4,#{len(SLOTS) - 1};it hi;movhi r4,#0;'
        f'ready:mov r0,sp;{call("plut_list")}mov r8,r0;'
        f'movs r7,#0;{c("r11", row_slots)}'
        f'row:ldrb r10,[sp,r7];add r0,sp,#{LIST_BYTES};'
        f'cmp r10,#0;bne number;{c("r1", off_ascii)}ldr r1,[r1];str r1,[r0];'
        f'add r1,sp,#{LIST_BYTES + 3};cmp r8,#1;bne mark;cmp r6,#0;beq mark;'
        # Empty lists show read-only diagnostics in the OFF row, e.g.
        # "OFF D34 O34 S34 R00 *". No extra log files or settings writes.
        f'addw r3,r6,#{SCAN_COUNTS};{c("r5", int.from_bytes(b"DOSR", "little"))}'
        'movs r9,#10;counts:movs r0,#32;strb r0,[r1],#1;strb r5,[r1],#1;'
        'ldrb r0,[r3],#1;udiv r2,r0,r9;mls r0,r2,r9,r0;adds r2,#48;adds r0,#48;'
        'strb r2,[r1],#1;strb r0,[r1],#1;lsrs r5,r5,#8;bne counts;b mark;'
        'number:movs r1,#10;udiv r2,r10,r1;mls r3,r2,r1,r10;adds r2,#48;strb r2,[r0];adds r3,#48;strb r3,[r0,#1];'
        'movs r1,#32;strb r1,[r0,#2];movs r1,#0;strb r1,[r0,#3];'
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq empty_name;mov r0,r10;{core(20)}blx r2;'
        f'add r1,sp,#{LIST_BYTES + 3};movs r2,#0;'
        'copy:ldrb r3,[r0,r2];cmp r3,#0;beq copied;strb r3,[r1,r2];'
        'adds r2,#1;cmp r2,#19;blo copy;'
        'copied:add r1,r1,r2;b mark;'
        f'empty_name:add r1,sp,#{LIST_BYTES + 3};'
        'mark:cmp r10,r4;bne terminate;movs r0,#32;strb r0,[r1],#1;movs r0,#42;strb r0,[r1],#1;'
        'terminate:movs r0,#0;strb r0,[r1];'
        f'add r0,sp,#{LIST_BYTES};ldrh r1,[r11,r7,lsl #1];movs r2,#0;{call("text_ascii")}'
        'adds r7,#1;cmp r7,r8;blo row;'
        f'movs r0,#0;add sp,#{LIST_BYTES + 36};pop {{r4-r11,pc}};'
    )
    codes['plut_header'] = (
        f'push {{r4-r6,lr}};mov r4,r0;mov r5,r1;{call("plut_get")}cmp r0,#0;beq done;'
        f'add r6,r0,#{HEADER};ldr r1,[r4,#40];cmp r1,r6;beq set;'
        'movs r2,#0;cp:ldr r3,[r1,r2];str r3,[r6,r2];adds r2,#4;cmp r2,#28;blo cp;'
        f'set:mov r0,r5;cmp r0,#{VISIBLE};it hi;movhi r0,#{VISIBLE};orr r0,r5,r0,lsl #16;'
        'str r0,[r6,#20];dmb ish;str r6,[r4,#40];'
        'done:pop {r4-r6,pc};'
    )
    is_card = bool(getattr(plan, 'card', False))
    # Card builds have a populated slot cache before the extension menu can open.
    scan = '' if is_card else (
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq listed;movs r0,#0;{core(12)}blx r2;'
    )
    codes['plut_open'] = (
        f'push {{r4-r6,lr}};sub sp,#{LIST_BYTES};{call("ensure")}cmp r0,#0;beq done;'
        f'{c("r5", page_offset)}add r5,r0,r5;'
        + scan +
        f'listed:mov r0,sp;{call("plut_list")}mov r6,r0;movs r4,#0;'
        f'{call("plut_get")}cmp r0,#0;beq sized;ldr r1,[r0];'
        'find:ldrb r2,[sp,r4];cmp r2,r1;beq sized;adds r4,#1;cmp r4,r6;blo find;movs r4,#0;'
        f'sized:mov r0,r5;mov r1,r6;{call("plut_header")}'
        # Set focus before the native opener creates and selects the row widgets.
        f'bic r0,r4,#{VISIBLE - 1};strh r0,[r5,#24];subs r1,r4,r0;strh r1,[r5,#22];'
        f'mov r0,r5;{call("plut_rows")}{call("plut_labels")}'
        f'movs r0,#2;{c("r1", PAGE_INDEX)}{n(UI_OPEN_PAGE)}'
        f'done:movs r0,#0;add sp,#{LIST_BYTES};pop {{r4-r6,pc}};'
    )
    codes['plut_action'] = (
        f'push {{r4-r7,lr}};sub sp,#{LIST_BYTES + 4};mov r4,r0;'
        f'ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;'
        f'{call("plut_get")}movs r6,r0;beq redraw;'
        f'mov r0,sp;{call("plut_list")}mov r7,r0;cmp r5,r7;bhs redraw;ldrb r1,[sp,r5];'
        f'str r1,[r6];dmb ish;{call("plut_save")}cmp r0,#1;beq preview;'
        f'mov r0,r4;{call("show_error")}b done;'
        f'preview:{ui_preview("back")}'
        'ldr r1,[r6];cmp r1,#0;bne back;movs r0,#0;str r0,[r6,#24];'
        f'back:mov r0,r4;{call("page_return")}b done;'
        f'redraw:mov r0,r4;{call("plut_rows")}'
        f'done:movs r0,#0;add sp,#{LIST_BYTES + 4};pop {{r4-r7,pc}};'
    )
    codes['plut_set_strength'] = (
        'push {r4-r6,lr};mov r5,r0;movs r4,#0;cmp r5,#3;bhi done;'
        f'{call("plut_get")}cmp r0,#0;beq done;mov r6,r0;'
        f'str r5,[r6,#{STRENGTH}];dmb ish;{call("plut_save")}'
        f'{ui_preview("st_ok")}'
        'st_ok:movs r4,#1;done:mov r0,r4;pop {r4-r6,pc};'
    )
    codes['plut_select'] = (
        f'push {{r4-r6,lr}};mov r5,r0;movs r4,#0;cmp r5,#{len(SLOTS) - 1};bhi done;'
        f'{call("plut_get")}cmp r0,#0;beq done;mov r6,r0;str r5,[r6];dmb ish;{call("plut_save")}'
        f'{ui_preview("chosen")}'
        'cmp r5,#0;bne chosen;movs r0,#0;str r0,[r6,#24];'
        'chosen:movs r4,#1;done:mov r0,r4;pop {r4-r6,pc};'
    )
    end = state_offset + STATE_BYTES
    ram_offset = None
    if not is_card:
        from .photo_lut import ram_layout
        ram_offset = (end + 63) & ~63
        end = ram_offset + ram_layout()[1]
    return dict(page_offset=page_offset, state_offset=state_offset, ram_offset=ram_offset,
                allocation_size=end, codes=codes)


def finish(plan, f, extension, _identifiers):
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['photo_lut_control'] = dict(
        default=0, page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], core_cell=hex(f['plut_core_cell']),
        ram_offset=extension['ram_offset'],
        settings_file='WL-PLUT.CFG', slots=list(SLOTS),
        functions={name: hex(f[name] | 1) for name in SIZES},
    )
