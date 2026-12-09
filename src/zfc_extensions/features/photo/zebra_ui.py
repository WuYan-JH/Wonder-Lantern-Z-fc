"""Independent photo zebra switch in Z fc extension & photo shooting menus (key 0x1099)."""
import struct

from ...assembly import assemble, constant as c, invoke as n
from ..menu.slots import page_slots
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top

PAGE_INDEX = 963
TITLE_SLOT, ROOT_SLOT, LABEL_SLOT, MARK_SLOT, CURRENT_SLOT = page_slots('zebra', 2)
MAGIC = 0x315A4C57  # WLZ1
ZEBRA_PATTERN_KEY = 0x1099      # Verified on Z fc C 1.81 (vs 0x1182 on Z30!)
SETTING_GET = 0x1045D964
SETTING_SET = 0x1045D970
SIZES = dict(zebra_get=96, zebra_labels=320, zebra_open=160,
             zebra_action=384, zebra_save=640, zebra_restore=640, zebra_close=128)


def prepare(plan, f, resources, allocation_size):
    for name, size in SIZES.items():
        f[name] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = {k: resources.alloc(v) for k, v in
               dict(title='Photo zebra', off='OFF', on='ON', empty='', mark='*').items()}
    labels = plan.alloc(struct.pack('<2I', strings['off'], strings['on']))
    path = plan.alloc(b'A:\\WL-ZEBRA.CFG\0')
    call = lambda name: n(f[name])
    from ..sound.settings import settings_code
    persistence = settings_code(
        f, path, state_get='zebra_get', close='zebra_close',
        magic=MAGIC, enabled_offset=8, selected_offset=0, fd_offset=4,
        enabled_max=0, selected_max=1, load_sound=False,
    )
    codes = {new: persistence[old] for old, new in (
        ('save_settings', 'zebra_save'), ('restore_settings', 'zebra_restore'),
        ('settings_close', 'zebra_close'),
    )}
    codes['zebra_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r0,r1;done:pop {{r4,pc}};'''
    codes['zebra_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}movs r1,#{TITLE_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['title'])}movs r1,#{ROOT_SLOT};movs r2,#0;{call('text')}
        {call('zebra_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#1;it hi;movhi r4,#0;
        ready:movs r5,#0;
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r5,r4;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')}
        adds r5,#1;cmp r5,#2;bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];movs r1,#{CURRENT_SLOT};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['zebra_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}
        movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r0,r1;
        ZEBRA_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    codes['zebra_action'] = f'''push {{r4-r6,lr}};mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r5,r0;cmp r5,#1;bhi done;
        {call('zebra_get')}cmp r0,#0;beq done;str r5,[r0];dmb ish;
        movw r0,#{ZEBRA_PATTERN_KEY};{n(SETTING_GET)}mov r6,r0;cmp r6,#2;bhi save;
        cmp r5,#1;bne toggle;cmp r6,#0;bne toggle;
        movw r0,#{ZEBRA_PATTERN_KEY};movs r1,#1;{n(SETTING_SET)}b save;
        toggle:movw r0,#{ZEBRA_PATTERN_KEY};movs r1,#0;cmp r6,#0;it eq;moveq r1,#1;{n(SETTING_SET)}
        movw r0,#{ZEBRA_PATTERN_KEY};mov r1,r6;{n(SETTING_SET)}
        save:{call('zebra_save')}cmp r0,#1;beq root;
        mov r0,r4;{call('show_error')}b done;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    return dict(page_offset=page_offset, state_offset=state_offset,
                allocation_size=state_offset + 16, codes=codes)


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack('<2I', *identifiers))
    extension['codes']['zebra_open'] = extension['codes']['zebra_open'].replace('ZEBRA_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], SIZES[name]))
    plan.features['photo_zebra_control'] = dict(
        default=0, page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], settings_file='WL-ZEBRA.CFG',
        pattern_key=hex(ZEBRA_PATTERN_KEY),
        functions={k: hex(f[k] | 1) for k in SIZES}, camera_verified=False,
    )
