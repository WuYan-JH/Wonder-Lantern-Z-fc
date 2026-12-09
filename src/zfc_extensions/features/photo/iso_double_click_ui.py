"""Auto ISO double-click menu page (Enable (Fn x2) / Disable) for Nikon Z fc C 1.81.

Nikon Z fc replaces Z30's top ISO button (group 1 mask 0x20000000, unmapped code 0x01
in Z fc button table 0x1073FF08) with a physical top ISO dial. On Z fc, this feature
monitors a fast double-press of the body Fn button (group 0 mask 0x00004000, code 0x0B)
to toggle Auto ISO in Photo (key 0x40C) and Movie M (key 0xB0A) modes.
"""
import struct

from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import BLOCKS, shared_choice
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top

PAGE_INDEX = 982
ENABLE, DISABLE = 0, 1
LABELS = ('Enable (Fn x2)', 'Disable')
ROWS = len(LABELS)
DEFAULT = ENABLE
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice('isodbl')
ROOT_SLOT, CURRENT_SLOT = BLOCKS['isodbl_root'][0], BLOCKS['isodbl_value'][0]
MAGIC = 0x31444957  # WID1
TITLE = 'Fn x2: Auto ISO'
PHASE, PRESS_MS, RELEASE_MS = 16, 20, 24
SIZES = dict(
    isodbl_get=96, isodbl_choice=96, isodbl_labels=384, isodbl_page_labels=384,
    isodbl_open=160, isodbl_action=320, isodbl_save=640, isodbl_restore=640, isodbl_close=128,
)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LABELS)))
    path = plan.alloc(b'A:\\WL-ISODBL.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='isodbl_get', close='isodbl_close',
        magic=MAGIC, enabled_offset=8, selected_offset=0, fd_offset=4,
        enabled_max=0, selected_max=ROWS - 1, load_sound=False,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'isodbl_save'), ('restore_settings', 'isodbl_restore'),
        ('settings_close', 'isodbl_close'),
    )}
    codes['isodbl_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['isodbl_choice'] = f'''push {{r4,lr}};{call('ensure')}
        {call('isodbl_get')}movs r4,#{DEFAULT};cmp r0,#0;beq done;
        ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#{DEFAULT};
        done:mov r0,r4;pop {{r4,pc}};'''
    codes['isodbl_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('isodbl_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;
        ready:
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['isodbl_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('isodbl_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;
        ready:movs r5,#0;
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')}
        adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['isodbl_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('isodbl_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        ISODBL_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['isodbl_action'] = f'''push {{r4-r6,lr}};mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#{ROWS - 1};bhi done;
        {call('isodbl_get')}cmp r0,#0;beq done;str r5,[r0];movs r1,#0;str r1,[r0,#{PHASE}];dmb ish;
        {call('isodbl_save')}cmp r0,#1;beq root;
        mov r0,r4;{call('show_error')}b done;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    plan.isodbl_get = f['isodbl_get']
    plan.isodbl_choice = f['isodbl_choice']
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 32, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['isodbl_open'] = extension['codes']['isodbl_open'].replace('ISODBL_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['iso_double_click_control'] = dict(
        default='Enable (Fn x2)', page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], settings_file='ZFC/WL.CFG (tag WID1)',
        selections={'0': 'Enable (Fn x2)', '1': 'Disable'},
        choice=hex(f['isodbl_choice'] | 1), functions={k: hex(f[k] | 1) for k in SIZES},
        camera_verified=False,
    )
