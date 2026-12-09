"""Level type (Stock / Type A) menu page for Nikon Z fc C 1.81."""
import struct
from ...assembly import constant as c, invoke as n, assemble
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top
from ..menu.slots import BLOCKS, shared_choice

PAGE_INDEX = 981
LABELS = ('Stock', 'Type A')
ROWS = len(LABELS)
DEFAULT = 0
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice('level')
ROOT_SLOT, CURRENT_SLOT = BLOCKS['level_root'][0], BLOCKS['level_value'][0]
MAGIC = 0x314C564C  # LVL1
TITLE = 'Level type'
SIZES = dict(level_get=96, level_choice=96, level_labels=384, level_page_labels=384, level_open=160,
             level_action=320, level_save=640, level_restore=640, level_close=128)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LABELS)))
    path = plan.alloc(b'A:\\WL-LEVEL.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(f, path, state_get='level_get', close='level_close',
        magic=MAGIC, enabled_offset=8, selected_offset=0, fd_offset=4,
        enabled_max=0, selected_max=ROWS - 1, load_sound=False)
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'level_save'), ('restore_settings', 'level_restore'),
        ('settings_close', 'level_close'))}
    codes['level_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['level_choice'] = f'''push {{r4,lr}};{call('ensure')}
        {call('level_get')}movs r4,#{DEFAULT};cmp r0,#0;beq done;
        ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#{DEFAULT};
        done:mov r0,r4;pop {{r4,pc}};'''
    codes['level_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('level_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;
        ready:
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['level_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {call('level_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;
        ready:movs r5,#0;
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')}
        adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['level_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('level_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        LEVEL_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['level_action'] = f'''push {{r4-r6,lr}};mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#{ROWS - 1};bhi done;
        {call('level_get')}cmp r0,#0;beq done;str r5,[r0];dmb ish;
        {call('level_save')}cmp r0,#1;beq root;
        mov r0,r4;{call('show_error')}b done;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    plan.level_choice = f['level_choice']
    plan.level_get = f['level_get']
    plan.level_restore = f['level_restore']
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 16, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['level_open'] = extension['codes']['level_open'].replace('LEVEL_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['level_type_control'] = dict(
        default='Stock', page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], settings_file='ZFC/WL.CFG (tag LVL1)',
        selections={'0': 'Stock', '1': 'Type A (EXPEED 7)'},
        choice=hex(f['level_choice'] | 1), functions={k: hex(f[k] | 1) for k in SIZES})
