"""Photo LUT strength page (100% / 75% / 50% / 25%) for Nikon Z fc C 1.81."""
import struct
from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import BLOCKS, shared_choice_multi
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top
from . import photo_lut_ui as pl

PAGE_INDEX = 988
LEVELS = ('100%', '75%', '50%', '25%')     # state STRENGTH 0..3 (photo_lut.ST_STRENGTH)
ROWS = len(LEVELS)
TITLE_SLOT, LABEL_SLOT, MARK_SLOT = shared_choice_multi('plutst')
ROOT_SLOT = BLOCKS['plut_st'][0]
CURRENT_SLOT = ROOT_SLOT + 1
TITLE = 'LUT strength'
SIZES = dict(plutst_labels=256, plutst_page_labels=384, plutst_open=160, plutst_action=320)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset = allocation_size
    strings = {k: resources.alloc(v) for k, v in dict(title=TITLE, empty='', mark='*').items()}
    labels = plan.alloc(struct.pack(f'<{ROWS}I', *(resources.alloc(s) for s in LEVELS)))
    core_cell = f['plut_core_cell']
    call = lambda name: n(f[name])
    strength = (f"{call('plut_get')}movs r4,#0;cmp r0,#0;beq ready;"
                f"ldr r4,[r0,#{pl.STRENGTH}];cmp r4,#{ROWS - 1};it hi;movhi r4,#0;ready:")
    codes = {}
    codes['plutst_labels'] = f'''push {{r4,lr}};
        {c('r0', strings['title'])}movs r1,#{ROOT_SLOT};movs r2,#0;{call('text')}
        {strength}{c('r0', labels)}ldr r0,[r0,r4,lsl #2];movs r1,#{CURRENT_SLOT};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4,pc}};'''
    codes['plutst_page_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}{c('r1', TITLE_SLOT)}movs r2,#0;{call('text')}
        {strength}movs r5,#0;
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];{c('r1', LABEL_SLOT)}add r1,r1,r5;movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:{c('r1', MARK_SLOT)}add r1,r1,r5;movs r2,#0;{call('text')}
        adds r5,#1;cmp r5,#{ROWS};bne loop;
        {call('plutst_labels')}movs r0,#0;pop {{r4-r6,pc}};'''
    codes['plutst_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        {call('plutst_page_labels')}movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {strength}{call('get')}{c('r1', page_offset)}add r0,r0,r1;
        PLUTST_IDS;ldr r1,[r1,r4,lsl #2];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['plutst_action'] = f'''push {{r4-r6,lr}};mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#{ROWS - 1};bhi done;
        {call('plut_get')}movs r6,r0;beq done;str r5,[r6,#{pl.STRENGTH}];dmb ish;
        {call('plut_save')}cmp r0,#1;beq preview;
        mov r0,r4;{call('show_error')}b done;
        preview:{c('r3', core_cell)}ldr r3,[r3];cmp r3,#0;beq root;adds r3,#17;
        mov r0,r6;ldr r1,[r6];movs r2,#1;blx r3;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    return dict(page_offset=page_offset, state_offset=page_offset + 44,
                allocation_size=page_offset + 52, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack(f'<{ROWS}I', *identifiers))
    extension['codes']['plutst_open'] = extension['codes']['plutst_open'].replace('PLUTST_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['photo_lut_strength_control'] = dict(
        page_index=PAGE_INDEX, page_offset=extension['page_offset'], levels=list(LEVELS),
        state='photo_lut_control state + STRENGTH', settings_file='WL-PLUT.CFG',
        text_slots=dict(title=TITLE_SLOT, root=ROOT_SLOT, labels=LABEL_SLOT, marks=MARK_SLOT,
                        current=CURRENT_SLOT),
        functions={k: hex(f[k] | 1) for k in SIZES})
