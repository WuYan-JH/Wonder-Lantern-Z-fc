"""Native Nikon Z fc C 1.81 routines of the extension menu framework."""
from ...assembly import constant, invoke
from .layout import (
    CURRENT_SLOT, EMPTY_SLOT, ENTRY_SLOT, HEADER_OBJECT_ID, MAGIC, PAGE_COUNT, PAGE_INDEX,
    PAGE_OFFSET, POPUP_BODY_OBJECT, POPUP_BODY_SLOT, POPUP_ID, POPUP_INDEX, POPUP_OK_SLOT,
    PREV_PAGE, RESULT, ROOT_BLANK_OBJECT, SETTINGS_FD, SOUND_GROUP_INDEX, SOUND_GROUP_TITLE_SLOT,
    STATE_ANCHOR, TITLE_SLOT,
)

# Verified Z fc C 1.81 native UI / memory addresses
MEMCPY_ARM = 0x101989BC         # ARM mode
MEMSET = 0x1019890C
HEAP_ALLOC = 0x1020DA74
UI_DRAW_CB = 0x1044BA87         # Thumb function pointer passed to UI_DRAW_CALL
UI_DRAW_CALL = 0x1044BF70
UI_FIND_WIDGET = 0x1044C1D4
UI_WIDGET_REFRESH = 0x1044C1EA
UI_WIDGET_SET_VIS = 0x1044C674
UI_LIST_ADD_ROW = 0x1044F436
UI_LIST_BIND_ROW = 0x1044F480
UI_FOCUS_ROW = 0x10454BAA
UI_OPEN_PAGE = 0x10456D90
UI_GET_PREV_PAGE = 0x10456DAA
PAGE_GROUPS = 0xC20067C4
GETTER_RESUME = 0x1044F1E3
ROUTE_RESUME = 0x103C6201
TOUCH_RESUME = 0x1046BFE1
IMU_ROOT = 0xC1807DDC           # Z fc byte[0]: 1 = ICM-42605 gyro+accel, 0 = 0x1D accel-only


def list_top(page_offset, state='r0'):
    return (f"{constant('r1', page_offset)}add r1,{state},r1;movs r2,#0;"
            "strh r2,[r1,#22];strh r2,[r1,#24];")


def ui_code(f, strings, errors, anchor_table, template, child_templates, pages=(), sidebar_parent=None,
            group=None, sound=None, popup_offset=None, allocation_size=None, ensure_root=False, states=()):
    code = {}
    category_rows = {}

    def parent_address(offset):
        return f"add r0,r4,#{offset};" if offset == PAGE_OFFSET else f"{constant('r0', offset)}add r0,r4,r0;"

    page_copy = page_restore = page_labels = getter_check = getter_result = route_extra = route_action = action_extra = ''
    for page in pages:
        key, fn = page['key'], page['functions']
        allocation_size = page['allocation_size']
        initial = f"movs r0,#{page['default']};str r0,[r5];" if 'default' in page else ''
        page_copy += f"""{constant('r5', page['page_offset'])}add r5,r4,r5;mov r0,r5;
            {constant('r1', page['template'])}movs r2,#44;{invoke(MEMCPY_ARM, thumb=False)}
            {parent_address(page.get('parent_offset', PAGE_OFFSET))}str r0,[r5,#4];
            {constant('r5', page['state_offset'])}add r5,r4,r5;{initial}mvn r0,#0;str r0,[r5,#{page['fd_offset']}];"""
        page_restore += ''.join(invoke(f[name]) for name in page['restore'])
        page_labels += invoke(f[fn + '_labels'])
        getter_check += f"{constant('r12', page['index'])}cmp r1,r12;beq {key}_page;"
        getter_result += f"""{key}_page:push {{r1-r3,lr}};{invoke(f['get'])}cmp r0,#0;beq ret;
            {constant('r2', page['page_offset'])}b add_page;"""
        route_extra += f"beq owned;{constant('r2', page['page_offset'])}add r2,r0,r2;cmp r4,r2;"
        route_action = f"""ldrh r2,[r4,#2];{constant('r12', page['index'])}cmp r2,r12;bne not_{key};
            {invoke(f[fn + '_action'])}b action_done;not_{key}:""" + route_action
        parent = (f"{constant('r0', page['page_offset'])}add r0,r4,r0;add r1,r4,#{PAGE_OFFSET};str r1,[r0,#4];"
                  if page.get('direct') or 'status_row' in page else '')
        if 'status_row' in page:
            status = group['status']
            category_rows.setdefault('status', []).append(
                f"""cmp r5,#{page['status_row']};bne not_{key}_status;
                {constant('r0', page['page_offset'])}add r0,r4,r0;{constant('r1', status['page_offset'])}add r1,r4,r1;str r1,[r0,#4];
                {invoke(f[fn + '_open'])}b done;not_{key}_status:""")
        if 'category' in page:
            cat = page['category']
            category_rows.setdefault(cat['key'], []).append(
                f"""cmp r5,#{page['category_row']};bne not_{key}_row;
                {constant('r0', page['page_offset'])}add r0,r4,r0;{constant('r1', cat['page_offset'])}add r1,r4,r1;str r1,[r0,#4];
                {invoke(f[fn + '_open'])}b done;not_{key}_row:""")
        if 'root_row' in page:
            action_extra = f"cmp r5,#{page['root_row']};bne not_{key}_root;{parent}{invoke(f[fn + '_open'])}b done;not_{key}_root:" + action_extra

    for state in states:
        allocation_size = state['allocation_size']
        page_restore += ''.join(invoke(address) for address in state['restore'])

    c = constant
    call = lambda name: invoke(f[name])
    native = lambda address: invoke(address, thumb=address != MEMCPY_ARM)
    category_copy = category_labels = category_actions = ''
    status = (group or {}).get('status')
    for cat in list((group or {}).get('categories', ())) + ([status] if status else []):
        ckey, offset, index = cat['key'], cat['page_offset'], cat['index']
        category_copy += f"""{c('r5', offset)}add r5,r4,r5;mov r0,r5;
            {c('r1', cat['template'])}movs r2,#44;{native(MEMCPY_ARM)}
            add r0,r4,#{PAGE_OFFSET};str r0,[r5,#4];"""
        category_labels += f"{c('r0', cat['string'])}movs r1,#{cat['title_slot']};movs r2,#0;{call('text')}"
        getter_check += f"{c('r12', index)}cmp r1,r12;beq cat_{ckey}_page;"
        getter_result += f"""cat_{ckey}_page:push {{r1-r3,lr}};{call('get')}cmp r0,#0;beq ret;
            {c('r2', offset)}b add_page;"""
        route_extra += f"beq owned;{c('r2', offset)}add r2,r0,r2;cmp r4,r2;"
        refresh_status = call('labels') + call('status_info') if ckey == 'status' else ''
        action_extra = f"""cmp r5,#{cat['root_row']};bne not_cat_{ckey};{refresh_status}{list_top(offset, 'r4')}
            movs r0,#2;{c('r1', index)}{native(UI_OPEN_PAGE)}
            {c('r0', offset)}add r0,r4,r0;{c('r1', cat['first_id_word'])}ldr r1,[r1];{native(UI_FOCUS_ROW)}
            b done;not_cat_{ckey}:""" + action_extra
        category_actions += f"""{c('r0', index)}cmp r6,r0;bne not_cat_{ckey}_page;
            {''.join(category_rows.get(ckey, ()))}b done;not_cat_{ckey}_page:"""

    status_draw = ''
    if status:
        s, card = status['strings'], status['card']

        def put(string, slot):
            load_slot = f'movw r1,#{slot};' if slot >= 256 else f'movs r1,#{slot};'
            return f"{c('r0', s[string])}{load_slot}movs r2,#0;{call('text')}"

        from .framework import (
            CARD_LOADED, STATUS_LABEL_SLOTS as L, STATUS_ROOT_VALUE_SLOT,
            STATUS_SHARED_ROWS, STATUS_VALUE_SLOTS as V,
        )
        from ..card.loader import CELL
        category_labels += ''.join(put(key, L[key]) for key in status['system'] if key not in STATUS_SHARED_ROWS)
        # Runtime Z fc IMU chip detection: *(uint8_t*)0xC1807DDC == 1 -> ICM-42605 (gyro), 0 -> 0x1D accel-only
        imu_slot = V['imu']
        imu_load = f'movw r1,#{imu_slot};' if imu_slot >= 256 else f'movs r1,#{imu_slot};'
        imu_probe = f"""{put('imu', L['imu'])}
            {c('r0', IMU_ROOT)}ldrb r0,[r0];cmp r0,#1;beq st_imu_gyro;
            {c('r0', s['imu_accel'])}b st_imu_put;
            st_imu_gyro:{c('r0', s['imu_gyro'])}
            st_imu_put:{imu_load}movs r2,#0;{call('text')}"""
        shared_static = ''.join(
            put(key, L[key]) + put(f'{key}_value', V[key])
            for key in status['system'] if key in STATUS_SHARED_ROWS and key != 'imu'
        )
        code['status_info'] = f"""push {{r4,lr}};
            {shared_static}{imu_probe}
            pop {{r4,pc}};"""
        status_draw = f"ldrh r0,[r4,#2];{c('r1', status['index'])}cmp r0,r1;bne status_done;{call('status_info')}status_done:"
        category_labels += put('version_value', V['version'])
        category_labels += put('features_value', V['features'])
        card_value = (f"""{c('r0', CELL)}ldrh r1,[r0];movw r2,#{CARD_LOADED};cmp r1,r2;beq st_card_ok;
            adds r6,#1;{c('r0', s['check'])}b st_card_put;st_card_ok:{c('r0', s['loaded'])}st_card_put:"""
                      if card else c('r0', s['built_in']))
        category_labels += f"""{call('get')}mov r5,r0;movs r6,#0;
            {card_value}movs r1,#{V['card']};movs r2,#0;{call('text')}
            {c('r0', s['saved'])}cmp r5,#0;beq st_saved_put;{c('r1', status['flag_offset'])}ldr r1,[r5,r1];cmp r1,#0;beq st_saved_put;
            adds r6,#1;{c('r0', s['not_saved'])}st_saved_put:movs r1,#{V['settings']};movs r2,#0;{call('text')}
            {c('r0', s['normal'])}cmp r6,#0;beq st_root_put;{c('r0', s['check'])}
            st_root_put:movs r1,#{STATUS_ROOT_VALUE_SLOT};movs r2,#0;{call('text')}"""

    group_copy = group_labels = ''
    if group:
        allocation_size = group['allocation_size']
        if sound:
            group_copy = f"""{c('r5', group['page_offset'])}add r5,r4,r5;mov r0,r5;
                {c('r1', group['template'])}movs r2,#44;{native(MEMCPY_ARM)}
                add r0,r4,#{PAGE_OFFSET};str r0,[r5,#4];"""
            group_labels = f"{c('r0', strings['sound_title'])}movs r1,#{SOUND_GROUP_TITLE_SLOT};movs r2,#0;{call('text')}"
            getter_check += f"{c('r12', SOUND_GROUP_INDEX)}cmp r1,r12;beq sound_group_page;"
            getter_result += f"""sound_group_page:push {{r1-r3,lr}};{call('get')}cmp r0,#0;beq ret;
                {c('r2', group['page_offset'])}b add_page;"""
            route_extra += f"beq owned;{c('r2', group['page_offset'])}add r2,r0,r2;cmp r4,r2;"
            action_extra = f"""{c('r0', PAGE_INDEX)}cmp r6,r0;bne sound_controls;
                {action_extra}
                cmp r5,#{group['order'].index('sound')};bne done;
                movs r0,#0;str r0,[r4,#{RESULT}];
                {c('r1', group['page_offset'])}add r1,r4,r1;strh r0,[r1,#22];strh r0,[r1,#24];
                movs r0,#2;{c('r1', SOUND_GROUP_INDEX)}{native(UI_OPEN_PAGE)}b done;
                sound_controls:"""
        else:
            action_extra = f"""{c('r0', PAGE_INDEX)}cmp r6,r0;bne done;
                {action_extra} b done;"""

    sidebar_refresh = ''
    if sidebar_parent:
        sidebar_refresh = f"""{c('r0', sidebar_parent)}ldr r0,[r0,#12];cmp r0,#0;beq done;
            mov r8,r0;movs r1,#1;{native(UI_WIDGET_SET_VIS)}mov r0,r8;{native(UI_WIDGET_REFRESH)}"""

    code['get'] = f"""
            {c('r0', STATE_ANCHOR)} ldr r0,[r0,#16]; {c('r1', anchor_table)}
            cmp r0,r1; beq absent; cmp r0,#0; beq absent;
            ldr r1,[r0,#56]; {c('r2', MAGIC)} cmp r1,r2; bne absent; bx lr;
            absent: movs r0,#0; bx lr;
        """
    code['cas'] = """
            movs r12,#8;
            retry: ldrex r3,[r0]; cmp r3,r1; bne mismatch;
            strex r3,r2,[r0]; cmp r3,#0; beq good;
            subs r12,r12,#1; bne retry;
            mismatch: clrex; movs r0,#0; bx lr;
            good: dmb ish; movs r0,#1; bx lr;
        """
    root_cursor = ('' if ensure_root else
                   f'movs r1,#0; strh r1,[r0,#{PAGE_OFFSET + 22}]; strh r1,[r0,#{PAGE_OFFSET + 24}];')
    code['open'] = f"""
            push {{r4,lr}}; {call('ensure')} cmp r0,#0; beq done;
            {root_cursor} {call('labels')}
            movs r0,#2; {c('r1', PAGE_INDEX)} {native(UI_OPEN_PAGE)}
            done: movs r0,#0; pop {{r4,pc}};
        """
    code['ensure'] = f"""
            push {{r4-r6,lr}}; {call('get')} cmp r0,#0; bne done;
            {c('r0', STATE_ANCHOR + 20)}movs r1,#0;movs r2,#1;{call('cas')}cmp r0,#1;bne done;
            {call('get')}cmp r0,#0;bne unlock;
            {c('r0', allocation_size + 63)} movs r1,#0; {native(HEAP_ALLOC)} cmp r0,#0; beq unlock;
            mov r6,r0; adds r0,#63; bic r4,r0,#63;
            mov r0,r4; {c('r1', allocation_size)} {native(MEMSET)}
            mov r0,r4; {c('r1', anchor_table)} movs r2,#32; {native(MEMCPY_ARM)}
            add r0,r4,#{PAGE_OFFSET}; {c('r1', template)} movs r2,#44; {native(MEMCPY_ARM)}
            {sound.ensure_pages if sound else ''}
            {c('r5', popup_offset)} add r5,r4,r5; mov r0,r5;
            {c('r1', child_templates[POPUP_INDEX])} movs r2,#44; {native(MEMCPY_ARM)}
            add r0,r4,#{PAGE_OFFSET};str r0,[r5,#4];
            {page_copy} {group_copy} {category_copy} {c('r0', MAGIC)} str r0,[r4,#56];str r6,[r4,#60];mvn r0,#0;str r0,[r4,#112];str r0,[r4,#{SETTINGS_FD}];
            dmb ish;{c('r0', STATE_ANCHOR)} str r4,[r0,#16];{sound.ensure_restore if sound else ''}{page_restore}mov r0,r4;
            unlock:{c('r1', STATE_ANCHOR + 20)}movs r2,#0;dmb ish;str r2,[r1];
            done: pop {{r4-r6,pc}};
        """
    plain_labels = f"""{c('r0', strings['entry'])}movs r1,#{ENTRY_SLOT};movs r2,#0;{call('text_entry')}
            {c('r0', strings['title'])}movs r1,#{TITLE_SLOT};movs r2,#0;{call('text')}
            {call('get')} mov r4,r0;
            {c('r0', strings['empty'])} movs r1,#{EMPTY_SLOT};movs r2,#0;{call('text')}
            {c('r0', strings['current'])} movs r1,#{CURRENT_SLOT};movs r2,#0;{call('text')}"""
    code['labels'] = f"""
            push {{r4-r8,lr}};{sound.labels if sound else plain_labels}
            {c('r0', strings['empty'])}cmp r4,#0;beq popup_text;
            ldr r1,[r4,#{RESULT}];cmp r1,#8;bhi popup_text;
            {c('r0', errors)}ldr r0,[r0,r1,lsl #2];
            popup_text:movs r1,#{POPUP_BODY_SLOT};movs r2,#0;{call('text')}
            {c('r0', strings['ok'])}movs r1,#{POPUP_OK_SLOT};movs r2,#0;{call('text')}
            done:{page_labels}{group_labels}{category_labels} movs r0,#0;pop {{r4-r8,pc}};
        """

    blank_bind = (f"ldr r1,[r4,#12];{c('r0', ROOT_BLANK_OBJECT)}{native(UI_FIND_WIDGET)}cmp r0,#0;beq blank_done;"
                  f"movs r1,#{EMPTY_SLOT};{call('text_bind')}blank_done:") if ensure_root else ''
    page_draw = ''.join(f"ldrh r0,[r4,#2];{constant('r1', page['index'])}cmp r0,r1;bne {page['key']}_drawn;"
                        f"mov r0,r4;{invoke(f[page['draw']])}{page['key']}_drawn:"
                        for page in pages if page.get('draw'))
    code['render'] = f"""
            push {{r4-r8,lr}};mov r4,r0;{call('labels')}{status_draw}{page_draw}
            ldr r5,[r4,#36];cmp r5,#0;beq done;ldr r6,[r4,#40];movs r7,#0;
            next_row:ldrh r0,[r6,#20];cmp r7,r0;bhs header;
            mov r0,r5;movs r1,#1;mov r2,r7;{native(UI_LIST_ADD_ROW)} movs r8,r0;beq no_label;
            ldr r0,[r6,#12];movs r1,#28;mla r0,r7,r1,r0;ldr r1,[r0];mov r0,r8;{call('text_bind')}
            no_label:mov r0,r5;mov r1,r7;movs r2,#0;{native(UI_LIST_BIND_ROW)} movs r8,r0;beq no_value;
            ldr r0,[r6,#12];movs r1,#28;mla r0,r7,r1,r0;ldr r1,[r0,#20];mov r0,r8;{call('text_bind')}
            no_value:adds r7,#1;b next_row;
            header:ldr r1,[r4,#12];{c('r0', HEADER_OBJECT_ID)}{native(UI_FIND_WIDGET)}
            cmp r0,#0;beq done;mov r8,r0;
            mov r0,r8;ldr r1,[r6,#8];ldr r1,[r1];{call('text_bind')}
            ldrh r0,[r4,#2];{c('r1', POPUP_INDEX)}cmp r0,r1;bne sidebar;
            ldr r1,[r4,#12];{c('r0', POPUP_BODY_OBJECT)}{native(UI_FIND_WIDGET)}cmp r0,#0;beq sidebar;
            movs r1,#{POPUP_BODY_SLOT};{call('text_bind')}
            sidebar:{blank_bind}
            {sidebar_refresh}
            ldr r1,[r4,#12];cmp r1,#0;beq done;movs r0,#4;{native(UI_FIND_WIDGET)}
            cmp r0,#0;beq done;mov r8,r0;movs r1,#1;{native(UI_WIDGET_SET_VIS)}mov r0,r8;{native(UI_WIDGET_REFRESH)}
            done:movs r0,#0;pop {{r4-r8,pc}};
        """

    code['action'] = f"""
            push {{r4-r8,lr}};mov r8,r0;{call('get')}mov r4,r0;cmp r4,#0;beq done;
            ldrh r5,[r8,#22];ldrh r0,[r8,#24];add r5,r5,r0;ldrh r6,[r8,#2];
            {c('r0', POPUP_INDEX)}cmp r6,r0;bne not_popup;
            movs r0,#0;str r0,[r4,#{RESULT}];ldr r1,[r8,#4];ldrh r1,[r1,#2];
            movs r0,#2;{native(UI_OPEN_PAGE)}b done;not_popup:
            {sound.action_pages if sound else ''}
            {category_actions} {action_extra} {sound.action_controls if sound else ''}
            redraw:ldr r0,[r4,#{RESULT}];cmp r0,#0;beq render_page;
            mov r0,r8;{call('show_error')}b done;
            render_page:{call('labels')}
            ldrh r1,[r8,#2];movs r0,#2;{native(UI_OPEN_PAGE)}
            ldr r0,[r8,#40];ldr r0,[r0,#12];movs r1,#28;mla r0,r5,r1,r0;ldr r1,[r0,#24];
            mov r0,r8;{native(UI_FOCUS_ROW)}b done;
            draw:{c('r0', UI_DRAW_CB)}movs r1,#3;movs r2,#7;{native(UI_DRAW_CALL)}
            done:movs r0,#0;pop {{r4-r8,pc}};
        """

    root_only = f"""{c('r12', PAGE_INDEX)}cmp r1,r12;bne original;
            push {{r1-r3,lr}};{call('get')}cmp r0,#0;beq ret;
            root:movs r2,#{PAGE_OFFSET};add_page:add r0,r0,r2;
            ret:pop {{r1-r3,pc}};"""
    code['getter'] = f"""
            cmp r0,#2;bne original;{c('r12', POPUP_INDEX)}cmp r1,r12;beq popup_page;
            {getter_check} {sound.getter_pages if sound else root_only}
            {getter_result} original:cmp r0,#7;mov r2,r0;mov.w r0,#0;bhs outside;{c('r0', PAGE_GROUPS)}
            .balign 4;ldr.w pc,[pc,#0];.word {GETTER_RESUME};outside:bx lr;
            popup_page:push {{r1-r3,lr}};{call('get')}cmp r0,#0;beq ret;
            {c('r2', popup_offset)}b add_page;
        """

    if ensure_root:
        lookup = f"push {{r1-r3,lr}};{call('get')}cmp r0,#0;beq ret;"
        assert lookup in code['getter']
        code['getter'] = code['getter'].replace(lookup, f"""push {{r1-r3,lr}};{call('get')}cmp r0,#0;bne have_state;
            {call('ensure')}cmp r0,#0;beq ret;have_state:""", 1)

    code['route'] = f"""
            push {{r0-r4,lr}};mov r4,r0;{call('get')}cmp r0,#0;beq original;
            {c('r2', popup_offset)}add r2,r0,r2;cmp r4,r2;beq owned;
            add r2,r0,#{PAGE_OFFSET};cmp r4,r2;{sound.route_pages if sound else ''}{route_extra} bne original;
            owned:ldr r3,[sp,#4];{c('r2', 0x256)}cmp r3,r2;beq activate;
            {c('r2', 0x25b)}cmp r3,r2;beq activate;
            {c('r2', 0x26f)}cmp r3,r2;beq activate;
            {c('r2', 0x27c)}cmp r3,r2;bne original;
            activate:mov r0,r4;mov r1,r3;{route_action} {call('action')} action_done:
            add sp,#4;pop {{r1-r4,lr}};{c('r0', PAGE_COUNT)}bx lr;
            original:pop {{r0-r4,lr}};push {{r4-r10,lr}};movs r5,r0;mov r6,r1;
            .balign 4;ldr.w pc,[pc,#0];.word {ROUTE_RESUME};
        """

    save_flag = (f"""ldr r1,[r0,#{RESULT}];cmp r1,#8;bne no_save_flag;
        {c('r1', status['flag_offset'])}movs r2,#1;str r2,[r0,r1];no_save_flag:""" if status else '')
    code['show_error'] = f"""
        push {{r4,lr}};mov r4,r0;{call('get')}cmp r0,#0;beq done;{save_flag}
        {c('r1', popup_offset)}add r1,r0,r1;str r4,[r1,#4];
        {call('labels')}movs r0,#2;{c('r1', POPUP_INDEX)}{native(UI_OPEN_PAGE)}
        {call('get')}{c('r1', popup_offset)}add r0,r0,r1;
        {c('r1', POPUP_ID)}{native(UI_FOCUS_ROW)}
        {c('r0', UI_DRAW_CB)}movs r1,#3;movs r2,#7;{native(UI_DRAW_CALL)}
        done:movs r0,#0;pop {{r4,pc}};
    """
    code['page_return'] = f"""
        push {{r4,lr}};ldr r1,[r0,#4];{c('r2', sidebar_parent or 0)}cmp r1,r2;beq previous;
        ldrh r1,[r1,#2];b go;
        previous:movw r0,#{PREV_PAGE};{native(UI_GET_PREV_PAGE)}mov r1,r0;
        go:movs r0,#2;{native(UI_OPEN_PAGE)}pop {{r4,pc}};
    """
    code['dismiss_error'] = f"""
        push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        movs r1,#0;str r1,[r0,#{RESULT}];
        done:movs r0,#0;pop {{r4,pc}};
    """
    code['touch_page'] = f"""
        cmp r8,r0;bne active_page;ldr r5,[r0,#8];b done;
        active_page:mov r5,r8;
        done:add.w fp,r4,#12;cmp r1,#1;
        .balign 4;ldr.w pc,[pc,#0];.word {TOUCH_RESUME};
    """
    return code
