"""Photo LUT scrolling menu page for Nikon Z fc C 1.81 (saved to WL-PLUT.CFG, tag WPL2)."""
import struct
from ...assembly import assemble, constant as c, invoke as n
from ...host.photo_lut import SLOTS
from ..menu.layout import MAX_ROWS
from ..menu.slots import BLOCKS, page_slots, shared
from ..menu.ui import (
    UI_DRAW_CALL, UI_DRAW_CB, UI_FOCUS_ROW, UI_OPEN_PAGE,
    UI_WIDGET_REFRESH, UI_WIDGET_SET_VIS, list_top,
)

PAGE_INDEX = 976
ROWS = len(SLOTS)                            # controls: OFF + LUT01..16 at most
VISIBLE = MAX_ROWS                           # rows per screen (8)
_SPARE, ROOT_SLOT, LABEL_SLOT, MARK_SLOT, CURRENT_SLOT = page_slots('plut', 1)
TITLE_SLOT = ROOT_SLOT
_ROWS_BASE = BLOCKS['plut_rows'][0]          # high slots (>= 256)
_POOL = shared('choice6', 'plut')[-2:]       # 276, 277
SCREEN_LABEL_SLOTS = (LABEL_SLOT, *range(_ROWS_BASE, _ROWS_BASE + 7))
SCREEN_MARK_SLOTS = (MARK_SLOT, *range(_ROWS_BASE + 7, _ROWS_BASE + 11), _SPARE, *_POOL)
ROW_SLOTS = tuple((SCREEN_LABEL_SLOTS[i % VISIBLE], SCREEN_MARK_SLOTS[i % VISIBLE]) for i in range(ROWS))
MAGIC = 0x324C5057  # 'WPL2'
STRENGTH = 64       # state: 0=100%, 1=75%, 2=50%, 3=25% (matches photo_lut.ST_STRENGTH)
HEADER = 104        # state: page header copy (7 words)
STATE_BYTES = HEADER + 28
STOCK_NAV_UP = 0x104570C5
STOCK_NAV_DOWN = 0x104570D1
SIZES = dict(
    plut_get=96, plut_list=128, plut_labels=320, plut_rows=640, plut_header=128,
    plut_open=352, plut_action=352, plut_up=128, plut_down=128, plut_select=224,
    plut_set_strength=192, plut_save=640, plut_restore=640, plut_close=128,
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
        load_sound=False, restore_enabled=True,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'plut_save'), ('restore_settings', 'plut_restore'),
        ('settings_close', 'plut_close'))}
    codes['plut_get'] = (
        f'push {{r4,lr}};{call("get")}cmp r0,#0;beq done;'
        f'{c("r1", state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'
    )

    def core(entry, reg='r2'):
        return f'{c(reg, core_cell)}ldr {reg},[{reg}];adds {reg},#{entry + 1};'

    def ui_preview(skip):
        return (f'{c("r3", core_cell)}ldr r3,[r3];cmp r3,#0;beq {skip};adds r3,#17;'
                'mov r0,r6;ldr r1,[r6];movs r2,#1;blx r3;')

    row_slots = plan.alloc(struct.pack(f'<{2 * VISIBLE}H', *SCREEN_LABEL_SLOTS, *SCREEN_MARK_SLOTS))
    empty_ascii, mark_ascii, off_ascii = plan.alloc(b'\0'), plan.alloc(b'*\0'), plan.alloc(b'OFF\0')
    codes['plut_list'] = (
        'push {r4-r6,lr};mov r4,r0;movs r0,#0;strb r0,[r4];movs r5,#1;movs r6,#0;'
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq every;'
        f'more:mov r0,r6;movs r1,#1;{core(24)}blx r2;cmp r0,r6;bls done;mov r6,r0;'
        f'strb r6,[r4,r5];adds r5,#1;cmp r5,#{len(SLOTS)};blo more;b done;'
        f'every:strb r5,[r4,r5];adds r5,#1;cmp r5,#{len(SLOTS)};blo every;'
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
        'push {r4-r11,lr};sub sp,#68;mov r5,r0;'
        f'{call("plut_get")}mov r6,r0;movs r4,#0;cmp r6,#0;beq ready;'
        f'ldr r4,[r6];cmp r4,#{len(SLOTS) - 1};it hi;movhi r4,#0;'
        f'ready:mov r0,sp;{call("plut_list")}mov r8,r0;ldrh r9,[r5,#24];'
        f'movs r7,#0;{c("r11", row_slots)}'
        'row:add r0,r9,r7;cmp r0,r8;bhs blank;ldrb r10,[sp,r0];add r0,sp,#20;'
        f'cmp r10,#0;bne number;{c("r1", off_ascii)}ldr r1,[r1];str r1,[r0];b line;'
        'number:movs r1,#10;udiv r2,r10,r1;mls r3,r2,r1,r10;adds r2,#48;strb r2,[r0];adds r3,#48;strb r3,[r0,#1];'
        'movs r1,#32;strb r1,[r0,#2];movs r1,#0;strb r1,[r0,#3];'
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq line;mov r0,r10;{core(20)}blx r2;'
        'add r1,sp,#23;movs r2,#0;'
        'copy:ldrb r3,[r0,r2];strb r3,[r1,r2];cmp r3,#0;beq line;adds r2,#1;cmp r2,#19;blo copy;movs r3,#0;strb r3,[r1,r2];'
        f'line:add r0,sp,#20;add r1,r9,r7;and r1,r1,#{VISIBLE - 1};ldrh r1,[r11,r1,lsl #1];movs r2,#0;{call("text_ascii")}'
        f'{c("r0", empty_ascii)}cmp r10,r4;bne put_mark;{c("r0", mark_ascii)}'
        f'put_mark:add r1,r9,r7;and r1,r1,#{VISIBLE - 1};adds r1,#{VISIBLE};ldrh r1,[r11,r1,lsl #1];movs r2,#0;{call("text_ascii")}b next_row;'
        f'blank:{c("r0", empty_ascii)}add r1,r9,r7;and r1,r1,#{VISIBLE - 1};ldrh r1,[r11,r1,lsl #1];movs r2,#0;{call("text_ascii")}'
        f'{c("r0", empty_ascii)}add r1,r9,r7;and r1,r1,#{VISIBLE - 1};adds r1,#{VISIBLE};ldrh r1,[r11,r1,lsl #1];movs r2,#0;{call("text_ascii")}'
        f'next_row:adds r7,#1;cmp r7,#{VISIBLE};blo row;'
        'movs r0,#0;add sp,#68;pop {r4-r11,pc};'
    )
    codes['plut_header'] = (
        f'push {{r4-r6,lr}};mov r4,r0;mov r5,r1;{call("plut_get")}cmp r0,#0;beq done;'
        f'add r6,r0,#{HEADER};ldr r1,[r4,#40];cmp r1,r6;beq set;'
        'movs r2,#0;cp:ldr r3,[r1,r2];str r3,[r6,r2];adds r2,#4;cmp r2,#28;blo cp;'
        f'set:mov r0,r5;cmp r0,#{VISIBLE};it hi;movhi r0,#{VISIBLE};orr r0,r5,r0,lsl #16;'
        'str r0,[r6,#20];dmb ish;str r6,[r4,#40];'
        'done:pop {r4-r6,pc};'
    )
    codes['plut_open'] = (
        f'push {{r4-r6,lr}};sub sp,#24;{call("ensure")}cmp r0,#0;beq done;{list_top(page_offset)}'
        f'{c("r5", page_offset)}add r5,r0,r5;'
        f'{c("r2", core_cell)}ldr r2,[r2];cmp r2,#0;beq listed;movs r0,#0;{core(12)}blx r2;'
        f'listed:mov r0,sp;{call("plut_list")}mov r6,r0;movs r4,#0;'
        f'{call("plut_get")}cmp r0,#0;beq sized;ldr r1,[r0];'
        'find:ldrb r2,[sp,r4];cmp r2,r1;beq sized;adds r4,#1;cmp r4,r6;blo find;movs r4,#0;'
        f'sized:mov r0,r5;mov r1,r6;{call("plut_header")}'
        f'bic r0,r4,#{VISIBLE - 1};strh r0,[r5,#24];subs r1,r4,r0;strh r1,[r5,#22];'
        f'mov r0,r5;{call("plut_rows")}{call("plut_labels")}'
        f'movs r0,#2;{c("r1", PAGE_INDEX)}{n(UI_OPEN_PAGE)}'
        f'mov r0,r5;PLUT_IDS;ldr r1,[r1,r4,lsl #2];{n(UI_FOCUS_ROW)}'
        'done:movs r0,#0;add sp,#24;pop {r4-r6,pc};'
    )
    codes['plut_action'] = (
        f'push {{r4-r7,lr}};sub sp,#28;mov r4,r0;'
        f'ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;'
        f'{call("plut_get")}movs r6,r0;beq redraw;'
        f'mov r0,sp;{call("plut_list")}mov r7,r0;cmp r5,r7;bhs redraw;ldrb r1,[sp,r5];'
        f'str r1,[r6];dmb ish;{call("plut_save")}cmp r0,#1;beq preview;'
        f'mov r0,r4;{call("show_error")}b done;'
        f'preview:{ui_preview("back")}'
        'ldr r1,[r6];cmp r1,#0;bne back;movs r0,#0;str r0,[r6,#24];'
        f'back:mov r0,r4;{call("page_return")}b done;'
        f'redraw:mov r0,r4;{call("plut_rows")}'
        'done:movs r0,#0;add sp,#28;pop {r4-r7,pc};'
    )
    for name, stock in (('plut_up', STOCK_NAV_UP), ('plut_down', STOCK_NAV_DOWN)):
        codes[name] = (
            f'push {{r4-r6,lr}};mov r4,r0;ldrh r6,[r4,#24];{c("r12", stock)}blx r12;mov r5,r0;'
            f'ldrh r1,[r4,#24];cmp r1,r6;beq done;'
            f'mov r0,r4;{call("render")}'
            f'ldr r6,[r4,#12];cmp r6,#0;beq draw;'
            f'mov r0,r6;movs r1,#1;{n(UI_WIDGET_SET_VIS)}mov r0,r6;{n(UI_WIDGET_REFRESH)}'
            f'draw:{c("r0", UI_DRAW_CB)}movs r1,#3;movs r2,#7;{n(UI_DRAW_CALL)}'
            f'done:mov r0,r5;pop {{r4-r6,pc}};'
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
    if not getattr(plan, 'card', False):
        from .photo_lut import ram_layout
        ram_offset = (end + 63) & ~63
        end = ram_offset + ram_layout()[1]
    return dict(page_offset=page_offset, state_offset=state_offset, ram_offset=ram_offset,
                allocation_size=end, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    for name in ('plut_open',):
        extension['codes'][name] = extension['codes'][name].replace('PLUT_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['photo_lut_control'] = dict(
        default=0, page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], core_cell=hex(f['plut_core_cell']),
        ram_offset=extension['ram_offset'],
        settings_file='WL-PLUT.CFG', slots=list(SLOTS),
        functions={name: hex(f[name] | 1) for name in SIZES},
    )
