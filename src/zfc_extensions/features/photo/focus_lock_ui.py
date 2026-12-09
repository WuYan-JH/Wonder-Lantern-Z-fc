"""Focus limit menu page (OFF / ON / Near / Far / Reset lens / Reset all) for Nikon Z fc."""
import struct
from ...assembly import constant as c, invoke as n, assemble
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top
from ..menu.slots import BLOCKS

PAGE_INDEX = 979
LABELS = ('OFF', 'ON', 'Near = now', 'Far = now', 'Reset this lens', 'Reset all lenses')
DYNAMIC = (2, 3)
INFO = 6
INFO_ROW = 4
ROWS = len(LABELS)
_BASE = BLOCKS['flock'][0]
TITLE_SLOT, ROOT_SLOT, CURRENT_SLOT = _BASE, _BASE + 1, _BASE + 2
LABEL_SLOTS = tuple(range(_BASE + 3, _BASE + 9))
MARK_SLOTS = tuple(range(_BASE + 9, _BASE + 15))
LABEL_SLOT, MARK_SLOT = LABEL_SLOTS[0], MARK_SLOTS[0]
TITLE = 'Focus limit'
SIZES = dict(flock_get=96, flock_labels=256, flock_page_labels=512, flock_open=160, flock_action=192)


def prepare(plan, f, resources, allocation_size, entries):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LABELS)))
    call = lambda name: n(f[name])
    menu, state, text = (entries + 8) | 1, (entries + 12) | 1, (entries + 16) | 1
    slots = plan.alloc(struct.pack(f'<{2 * ROWS}H', *LABEL_SLOTS, *MARK_SLOTS))
    codes = {}
    codes['flock_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['flock_labels'] = f'''push {{r3-r5,lr}};
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {n(state)}mov r4,r0;cmp r4,#1;it hi;movhi r4,#1;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r3-r5,pc}};'''
    codes['flock_page_labels'] = f'''push {{r3-r7,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}{c('r1', ROOT_SLOT)};movs r2,#0;{call('text')}
        {n(state)}mov r4,r0;cmp r4,#1;it hi;movhi r4,#1;movs r5,#0;{c('r7', slots)}
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];ldrh r1,[r7,r5,lsl #1];movs r2,#0;{call('text')}
        cmp r5,#{DYNAMIC[0]};beq dyn;cmp r5,#{DYNAMIC[1]};beq dyn;cmp r5,#{INFO_ROW};beq info;
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r7,#{2 * ROWS};ldrh r1,[r1,r5,lsl #1];movs r2,#0;{call('text')}b next;
        dyn:mov r0,r5;b dyn_put;
        info:movs r0,#{INFO};
        dyn_put:{n(text)}add r1,r7,#{2 * ROWS};ldrh r1,[r1,r5,lsl #1];movs r2,#0;{call('text_ascii')}
        next:adds r5,#1;cmp r5,#{ROWS};bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];{c('r1', CURRENT_SLOT)};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r3-r7,pc}};'''
    codes['flock_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('flock_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        FLOCK_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['flock_action'] = f'''push {{r4-r6,lr}};mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#{ROWS - 1};bhi done;
        mov r0,r5;{n(menu)}cmp r0,#1;beq root;
        mov r0,r4;{call('show_error')}b done;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 16, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['flock_open'] = extension['codes']['flock_open'].replace('FLOCK_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['focus_lock_control'] = dict(
        page_index=PAGE_INDEX, page_offset=extension['page_offset'], rows=list(LABELS),
        settings_file='WL-FOCUS.CFG',
        functions={k: hex(f[k] | 1) for k in SIZES})
