"""Photo aspect selector menu, geometry selectors, grid frame, and EVF/LCD mask on Nikon Z fc C 1.81."""
import struct

from ...assembly import assemble, constant as c, invoke as n, jump
from ...platform.zfc_181 import BASE
from ..menu.slots import page_slots
from ..menu.ui import UI_FOCUS_ROW, UI_OPEN_PAGE, list_top
from .geometry import PROFILES, build_trial, preview_dimensions

PAGE_INDEX = 961
TITLE_SLOT, ROOT_SLOT, LABEL_SLOT, MARK_SLOT, CURRENT_SLOT = page_slots('aspect', 7)
MAGIC = 0x32414C57  # WLA2
AREA_KEY = 0x403    # Verified Z fc C 1.81 image area setting key (Z30 0x501)
MOVIE_MODE_KEY = 0x188C
GET_SETTING = 0x1045D964
SET_SETTING = 0x1045D970
GET_MOVIE_STATE = 0x10198112

NAMES = ('OFF (stock)', '4:3', '5:4', '2:1', '2.35:1', '2.39:1', '65:24 XPAN')
SPANS = ((0x116863AC, 120), (0x116B931C, 0x1E0))
SELECTOR_RAM_BASE = 0xC18C8858  # Z30 0xC18C7DE8
FALLBACK_TABLE = 0x116B9250     # Z30 0x115A4C80
DESCRIPTOR_EDGES = 0x116B9480   # Z30 0x115A4EB0
PREVIEW_DIRECT_SPAN = (0x1168680C, 80)

SIZES = dict(
    aspect_get=96, aspect_labels=384, aspect_open=160, aspect_action=512, aspect_select=448,
    aspect_save=640, aspect_restore=640, aspect_close=128,
    aspect_translate=256, aspect_file_guard=128, aspect_index=160, aspect_trim=160, aspect_trim_alternate=192,
    aspect_grid=384, aspect_grid_original=64, aspect_sync=256, aspect_output_data=160,
    aspect_frame_axis=384, aspect_frame_prepare=1024,
)

# Verified Z fc C 1.81 BL return addresses (1-to-1 cross-matched against Z30 C 1.20)
LIVEVIEW_OUTPUT_CALLERS = (0x1018999D, 0x10196B2D, 0x10197325, 0x10189CB3)

PREVIEW_CALLERS = {
    'small': (0x100A4FE9, 0x100A5231, 0x10142249, 0x1014238D, 0x10145483),
    'large': (0x10142291, 0x101423BD, 0x10142627, 0x101454B9),
}

FILE_GEOMETRY_CALLERS = (
    0x1021F025,
    0x1033F9A5, 0x1033F9B7, 0x1033FEDD, 0x1034001B,
    0x103409E3, 0x10340A63, 0x10340A75, 0x10340A8F,
    0x10340E77, 0x1034134F, 0x10341661, 0x103416A1,
    0x10343221, 0x10346523, 0x103472EF, 0x1034761D,
    0x1034A1B7, 0x10350AFD, 0x1035324B,
    0x1038EB3F, 0x1038EB57, 0x103A8FA9, 0x103A906B, 0x103AF6D1,
)

PREVIEW_DIRECT_HOOKS = (
    (0x10141B36, 10, 'r3', 0x11686820,
     'movs r2,#1;strb r2,[r4,#0x14];addw r1,r1,#0x1ff;',
     'ff4b0122227501f2ff11'),
    (0x10141B98, 12, 'r3', 0x11686820,
     'strb.w r2,[r4,#0x30];adds r3,#0x14;add.w r3,r3,r1,lsl #2;',
     'e64b84f83020143303eb8103'),
    (0x101424EE, 10, 'r0', 0x11686834,
     'add.w r1,r0,r1,lsl #2;ldrsh.w r0,[r1];',
     'f74800eb8101b1f90000'),
    (0x10145268, 8, 'r0', 0x11686820,
     'strh.w r8,[r4,#4];subs r0,#0x14;',
     'f548a4f804801438'),
    (0x1014529E, 12, 'r1', 0x11686820,
     'strb.w lr,[r4,#0x1c];adds r1,#0x14;add.w r1,r1,r2,lsl #2;',
     'e84984f81ce0143101eb8201'),
)

GRID_SITE = 0x1044CD0A
GRID_CALLER = 0x10485CA5
VIEWPORT_GETTER = 0x104B9C88
GRID_RECORD = 0xC201A9EC
RTOS_SLEEP = 0x10217026


def prepare(plan, f, resources, allocation_size, *, mask=False, native_lv=True):
    sizes = dict(SIZES)
    for key, size in SIZES.items():
        f[key] = plan.alloc(bytes(size))
    page_offset, state_offset = allocation_size, allocation_size + 44
    strings = {k: resources.alloc(v) for k, v in
               dict(title='Photo aspect', root='Photo aspect', empty='', mark='*').items()}
    labels = plan.alloc(struct.pack('<7I', *(resources.alloc(v) for v in NAMES)))
    copies = []
    geometries = [(0, 0, 5568, 3712)]
    profiles = []
    for profile in PROFILES:
        image, report = build_trial(plan.source, profile)
        copies.append([plan.alloc(image[a - BASE:a - BASE + length]) for a, length in SPANS])
        geometries.append(tuple(report['target_large_in_dx_xywh']))
        profiles.append(dict(
            name=profile, ratio=report['ratio'], jpeg_wh=report['target_jpeg_wh'],
            large_xywh=report['target_large_in_dx_xywh'],
            raw_plane_wh=report['raw_plane_wh'], raw_origin_xy=report['raw_origin_xy'],
            descriptor_edges=report['descriptor_edges'],
            preview_wh=[preview_dimensions(*report['target_jpeg_wh'][0], box)
                        for box in ((640, 360), (1920, 1080))],
        ))
    pointer_table = plan.alloc(struct.pack('<12I', *(v for row in copies for v in row)))
    geometry_table = plan.alloc(b''.join(struct.pack('<4I', *v) for v in geometries))
    path = plan.alloc(b'A:\\WL-ASPECT.CFG\0')
    call = lambda key: n(f[key])
    from ..sound.settings import settings_code
    settings = settings_code(
        f, path, state_get='aspect_get', close='aspect_close',
        magic=MAGIC, enabled_offset=8, selected_offset=0, fd_offset=4,
        enabled_max=4, selected_max=6, load_sound=False, restore_enabled=True,
    )
    codes = {new: settings[old] for old, new in (
        ('save_settings', 'aspect_save'), ('restore_settings', 'aspect_restore'),
        ('settings_close', 'aspect_close'),
    )}
    codes['aspect_get'] = f'''push {{r4,lr}};{call('get')}cmp r0,#0;beq done;
        {c('r1', state_offset)}add r0,r1;done:pop {{r4,pc}};'''
    codes['aspect_labels'] = f'''push {{r4-r6,lr}};
        {c('r0', strings['title'])}movs r1,#{TITLE_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['root'])}movs r1,#{ROOT_SLOT};movs r2,#0;{call('text')}
        {call('aspect_get')}movs r4,#0;cmp r0,#0;beq ready;ldr r4,[r0];cmp r4,#6;it hi;movhi r4,#0;
        ready:movs r5,#0;
        loop:{c('r0', labels)}ldr r0,[r0,r5,lsl #2];add r1,r5,#{LABEL_SLOT};movs r2,#0;{call('text')}
        {c('r0', strings['empty'])}cmp r4,r5;bne put;{c('r0', strings['mark'])}
        put:add r1,r5,#{MARK_SLOT};movs r2,#0;{call('text')}
        adds r5,#1;cmp r5,#7;bne loop;
        {c('r0', labels)}ldr r0,[r0,r4,lsl #2];movs r1,#{CURRENT_SLOT};movs r2,#0;{call('text')}
        movs r0,#0;pop {{r4-r6,pc}};'''
    codes['aspect_open'] = f'''push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;{list_top(page_offset)}{call('aspect_sync')}
        movs r0,#2;{c('r1', PAGE_INDEX)}{n(UI_OPEN_PAGE)}
        {call('get')}{c('r1', page_offset)}add r0,r1;
        ASPECT_IDS;ldr r1,[r1];{n(UI_FOCUS_ROW)}
        done:movs r0,#0;pop {{r4,pc}};'''
    lv_inj = 'movs r1,#1;str r1,[r6,#12];dmb ish;' if native_lv else ''
    lv_inj_sync = 'movs r1,#1;str r1,[r5,#12];dmb ish;' if native_lv else ''
    lv_bounce = (f"cmp r5,#0;beq set_go;cmp r7,#0;beq set_go;cmp r5,r7;beq set_go;"
                 f"{c('r0', AREA_KEY)}movs r1,#0;{n(SET_SETTING)}"
                 f"movs r0,#50;{n(RTOS_SLEEP)}set_go:" if native_lv else '')
    codes['aspect_sync'] = f'''push {{r4-r6,lr}};{call('aspect_get')}cmp r0,#0;beq done;mov r5,r0;
        ldr r4,[r5];subs r4,#1;cmp r4,#5;bhi done;
        {c('r0', MOVIE_MODE_KEY)}{n(GET_MOVIE_STATE)}cmp r0,#0;bne done;
        {lv_inj_sync}
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#2;beq done;
        {c('r0', AREA_KEY)}movs r1,#2;{n(SET_SETTING)}
        done:movs r0,#0;pop {{r4-r6,pc}};'''
    codes['aspect_action'] = f'''push {{r4-r9,lr}};sub sp,#4;mov r4,r0;
        ldrh r5,[r4,#22];ldrh r0,[r4,#24];add r5,r0;cmp r5,#6;bhi done;
        {c('r0', MOVIE_MODE_KEY)}{n(GET_MOVIE_STATE)}cmp r0,#0;bne done;
        {call('aspect_get')}cmp r0,#0;beq done;mov r6,r0;ldr r7,[r6];ldr r9,[r6,#8];
        cmp r5,#0;beq disable;cmp r7,#0;bne area;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#4;bhi zero;cmp r0,#1;beq zero;cmp r0,#3;bne prior;
        zero:movs r0,#0;prior:str r0,[r6,#8];
        area:movs r8,#2;b set_area;
        disable:cmp r7,#0;beq root;ldr r8,[r6,#8];cmp r8,#4;bhi fallback;cmp r8,#1;beq fallback;cmp r8,#3;bne set_area;
        fallback:movs r8,#0;
        set_area:str r5,[r6];{lv_inj}dmb ish;
        {lv_bounce}{c('r0', AREA_KEY)}mov r1,r8;{n(SET_SETTING)}cmp r0,#1;bne rollback;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,r8;bne rollback;
        {call('aspect_save')}cmp r0,#1;beq root;
        mov r0,r4;{call('show_error')}b done;
        rollback:str r7,[r6];str r9,[r6,#8];dmb ish;b done;
        root:mov r0,r4;{call('page_return')}
        done:movs r0,#0;add sp,#4;pop {{r4-r9,pc}};'''
    codes['aspect_select'] = f'''push {{r4-r9,lr}};sub sp,#4;mov r5,r0;movs r4,#0;cmp r5,#6;bhi done;
        {c('r0', MOVIE_MODE_KEY)}{n(GET_MOVIE_STATE)}cmp r0,#0;bne done;
        {call('aspect_get')}cmp r0,#0;beq done;mov r6,r0;ldr r7,[r6];ldr r9,[r6,#8];
        cmp r5,#0;beq disable;cmp r7,#0;bne area;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#4;bhi zero;cmp r0,#1;beq zero;cmp r0,#3;bne prior;
        zero:movs r0,#0;prior:str r0,[r6,#8];
        area:movs r8,#2;b set_area;
        disable:cmp r7,#0;beq ok;ldr r8,[r6,#8];cmp r8,#4;bhi fallback;cmp r8,#1;beq fallback;cmp r8,#3;bne set_area;
        fallback:movs r8,#0;
        set_area:str r5,[r6];{lv_inj}dmb ish;
        {lv_bounce}{c('r0', AREA_KEY)}mov r1,r8;{n(SET_SETTING)}cmp r0,#1;bne rollback;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,r8;bne rollback;
        {call('aspect_save')}
        ok:movs r4,#1;b done;
        rollback:str r7,[r6];str r9,[r6,#8];dmb ish;
        done:mov r0,r4;add sp,#4;pop {{r4-r9,pc}};'''
    codes['aspect_translate'] = f'''push {{r4-r6,lr}};mov r4,r0;{call('aspect_get')}
        cmp r0,#0;beq stock;ldr r5,[r0];subs r5,#1;cmp r5,#5;bhi stock;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#2;bne stock;
        {c('r1', SPANS[0][0])}subs r6,r4,r1;cmp r6,#{SPANS[0][1]};blo first;
        {c('r1', SPANS[1][0])}subs r6,r4,r1;{c('r2', SPANS[1][1])}cmp r6,r2;bhs stock;
        lsls r5,r5,#3;adds r5,#4;b translate;
        first:lsls r5,r5,#3;
        translate:{c('r1', pointer_table)}ldr r0,[r1,r5];add r0,r6;pop {{r4-r6,pc}};
        stock:mov r0,r4;pop {{r4-r6,pc}};'''
    file_callers = plan.alloc(struct.pack('<' + 'I' * len(FILE_GEOMETRY_CALLERS), *FILE_GEOMETRY_CALLERS))
    codes['aspect_file_guard'] = f'''push {{r4,lr}};mov r4,r0;
        {c('r2', file_callers)}movs r3,#{len(FILE_GEOMETRY_CALLERS)};
        next_file:ldr r0,[r2],#4;cmp r0,r1;beq original;
        subs r3,#1;bne next_file;
        mov r0,r4;{call('aspect_translate')}pop {{r4,pc}};
        original:mov r0,r4;pop {{r4,pc}};'''
    codes['aspect_index'] = '''cmp r0,#0;bne one;cmp r1,#0;beq i0;cmp r1,#1;beq i1;cmp r1,#2;beq i2;b bad;
        one:cmp r0,#1;bne two;cmp r1,#1;beq i3;cmp r1,#2;beq i4;b bad;
        two:cmp r0,#2;bne bad;cmp r1,#2;beq i5;
        bad:movs r0,#6;bx lr;i0:movs r0,#0;bx lr;i1:movs r0,#1;bx lr;
        i2:movs r0,#2;bx lr;i3:movs r0,#3;bx lr;i4:movs r0,#4;bx lr;i5:movs r0,#5;bx lr;'''
    view_callers = plan.alloc(struct.pack('<' + 'I' * len(LIVEVIEW_OUTPUT_CALLERS), *LIVEVIEW_OUTPUT_CALLERS))
    if native_lv:
        codes['aspect_output_data'] = f'''push {{r4,lr}};{call('aspect_file_guard')}pop {{r4,pc}};'''
    else:
        codes['aspect_output_data'] = f'''push {{r4,lr}};mov r4,r0;
            {c('r2', view_callers)}movs r3,#{len(LIVEVIEW_OUTPUT_CALLERS)};
            next_view:ldr r0,[r2],#4;cmp r1,r0;beq view;
            subs r3,#1;bne next_view;b custom;
            view:
            {call('aspect_get')}cmp r0,#0;beq original;ldr r0,[r0];subs r0,#1;cmp r0,#1;bls original;
            custom:mov r0,r4;{call('aspect_file_guard')}pop {{r4,pc}};
            original:mov r0,r4;pop {{r4,pc}};'''

    selectors = []

    def selector(name, address, size, source):
        sizes[name] = size
        f[name] = plan.alloc(bytes(size))
        codes[name] = source
        length = 8 if address % 4 == 0 else 10
        plan.edit(address, jump(address, f[name], length), 'Aspect selector: ' + name)
        selectors.append(address)

    for kind, address, base in (('small', 0x1020C87A, 0x116B92CC),
                                ('large', 0x1020C884, 0x116B92E0)):
        column = 0 if kind == 'small' else 1
        table = plan.alloc(b''.join(struct.pack('<2H', *p['preview_wh'][column]) for p in profiles))
        callers = PREVIEW_CALLERS[kind]
        caller_table = plan.alloc(struct.pack('<' + 'I' * len(callers), *callers))
        selector('aspect_preview_' + kind, address, 320, f'''push {{r4-r8,lr}};
            mov r4,r0;mov r5,lr;{c('r6', base)}add r6,r6,r4,lsl #2;
            cmp r4,#1;bne original;
            {c('r1', caller_table)}movs r2,#{len(callers)};
            next_caller:ldr r3,[r1],#4;cmp r5,r3;beq allowed;
            subs r2,#1;bne next_caller;b original;
            allowed:{call('aspect_get')}cmp r0,#0;beq original;
            ldr r7,[r0];subs r7,#1;cmp r7,#5;bhi original;
            {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#2;bne original;
            {c('r0', table)}add r0,r0,r7,lsl #2;pop {{r4-r8,pc}};
            original:mov r0,r6;pop {{r4-r8,pc}};''')

    preview_shadows = []
    preview_base, preview_length = PREVIEW_DIRECT_SPAN
    for profile in profiles:
        data = bytearray(plan.source[preview_base - BASE:preview_base - BASE + preview_length])
        struct.pack_into('<2H', data, 4, *profile['preview_wh'][0])
        struct.pack_into('<2H', data, 44, *profile['preview_wh'][1])
        preview_shadows.append(plan.alloc(data))
    preview_pointers = plan.alloc(struct.pack('<6I', *preview_shadows))
    sizes['aspect_preview_data'] = 192
    f['aspect_preview_data'] = plan.alloc(bytes(192))
    codes['aspect_preview_data'] = f'''push {{r4-r6,lr}};mov r4,r0;
        {call('aspect_get')}cmp r0,#0;beq unchanged;ldr r5,[r0];subs r5,#1;cmp r5,#5;bhi unchanged;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#2;bne unchanged;
        {c('r0', preview_base)}subs r6,r4,r0;cmp r6,#{preview_length};bhs unchanged;
        {c('r0', preview_pointers)}ldr r0,[r0,r5,lsl #2];add r0,r6;pop {{r4-r6,pc}};
        unchanged:mov r0,r4;pop {{r4-r6,pc}};'''
    for address, length, register, base, replay, expected in PREVIEW_DIRECT_HOOKS:
        name = f'aspect_preview_direct_{address:x}'
        sizes[name] = 192
        f[name] = plan.alloc(bytes(192))
        slot = {'r0': 0, 'r1': 4, 'r3': 12}[register]
        codes[name] = f'''push {{r0-r3,r12,lr}};{c('r0', base)}
            {call('aspect_preview_data')}str r0,[sp,#{slot}];pop {{r0-r3,r12,lr}};
            {replay}push {{r0,r1}};{c('r0', (address + length) | 1)}
            str r0,[sp,#4];pop {{r0,pc}};'''
        plan.edit(address, jump(address, f[name], length), 'Aspect independent preview producer', bytes.fromhex(expected))

    selector('aspect_output', 0x1020C826, 128, f'''push {{r4,lr}};mov r4,lr;{c('r2', SELECTOR_RAM_BASE + 0x14)}
        ldr r0,[r2,r0,lsl #2];add r0,r0,r1,lsl #2;mov r1,r4;{call('aspect_output_data')}pop {{r4,pc}};''')
    selector('aspect_internal', 0x1020C814, 160, f'''push {{r4,lr}};mov r4,lr;cmp r0,#0;bne fixed;
        {c('r0', SELECTOR_RAM_BASE)}ldr r0,[r0,r1,lsl #2];add r0,r0,r2,lsl #2;
        mov r1,r4;{call('aspect_file_guard')}pop {{r4,pc}};
        fixed:{c('r0', FALLBACK_TABLE)}pop {{r4,pc}};''')
    # For kind=1 NEF playback (0x1033FEDD, 0x10346523), narrow custom NEFs (4:3 / 5:4) carry
    # area=2 (16:9) in MakerNote while their actual RAW plane in INFO+0x398/0x39a is DX (5600x3728).
    # Use the DX row (r1=0) for those files so kind=1 descriptor matches the real 5600x3728 plane.
    selector('aspect_reduced', 0x1020C8A8, 256, f'''push {{r4-r6,lr}};mov r5,lr;cmp r0,#0;bne fixed;
        cmp r1,#2;bne lookup;
        {c('r3', 0x1033FEDD)}cmp r5,r3;beq chk_dx_nef;
        {c('r3', 0x10346523)}cmp r5,r3;bne lookup;
        chk_dx_nef:cmp r4,#0;beq lookup;ldrb r3,[r4,#4];cmp r3,#1;bne lookup;
        ldr r3,[r4,#12];cmp r3,#0;beq lookup;
        ldrh.w r6,[r3,#0x398];movw r0,#5600;cmp r6,r0;bne lookup;
        ldrh.w r6,[r3,#0x39a];movw r0,#3728;cmp r6,r0;bne lookup;
        movs r1,#0;
        lookup:{c('r0', SELECTOR_RAM_BASE + 0x28)}ldr r0,[r0,r1,lsl #2];add r0,r0,r2,lsl #2;
        mov r1,r5;{call('aspect_file_guard')}pop {{r4-r6,pc}};
        fixed:{c('r0', FALLBACK_TABLE + 8)}pop {{r4-r6,pc}};''')
    selector('aspect_offset', 0x1020C8BE, 128, f'''push {{r4,lr}};mov r4,lr;
        {c('r1', SPANS[1][0])}add r0,r1,r0,lsl #2;mov r1,r4;{call('aspect_file_guard')}pop {{r4,pc}};''')
    for name, address, offset, fallback in (('aspect_crop', 0x1020C8C8, 0x3C, 0xC),
                                            ('aspect_edges', 0x1020C91E, 0x50, 0x10)):
        selector(name, address, 224, f'''push {{r4-r6,lr}};mov r6,lr;cmp r0,#0;bne fixed;
            mov r4,r1;mov r0,r2;mov r1,r3;{call('aspect_index')}mov r5,r0;
            {c('r0', SELECTOR_RAM_BASE + offset)}ldr r0,[r0,r4,lsl #2];add r0,r0,r5,lsl #2;
            mov r1,r6;{call('aspect_file_guard')}pop {{r4-r6,pc}};
            fixed:{c('r0', FALLBACK_TABLE + fallback)}pop {{r4-r6,pc}};''')

    descriptor_tables = plan.alloc(b''.join(struct.pack('<2H', *wh) for p in profiles
                                            for wh in p['descriptor_edges']))
    selector('aspect_desc_edges', 0x1020C974, 288, f'''push {{r3-r7,lr}};mov r6,lr;cmp r0,#0;bne fixed;
        mov r4,r1;mov r0,r2;mov r1,r3;{call('aspect_index')}mov r5,r0;
        {c('r0', SELECTOR_RAM_BASE + 0x64)}ldr r0,[r0,r4,lsl #2];add r0,r0,r5,lsl #2;mov r7,r0;
        mov r1,r6;{call('aspect_file_guard')}cmp r0,r7;beq done;mov r5,r0;
        {c('r1', DESCRIPTOR_EDGES)}subs r4,r7,r1;cmp r4,#24;bhs keep;
        {call('aspect_get')}cmp r0,#0;beq keep;ldr r0,[r0];subs r0,#1;cmp r0,#5;bhi keep;
        add r0,r0,r0,lsl #1;{c('r1', descriptor_tables)}add r1,r1,r0,lsl #3;add r0,r1,r4;b done;
        keep:mov r0,r5;
        done:pop {{r3-r7,pc}};
        fixed:{c('r0', FALLBACK_TABLE + 0x10)}pop {{r3-r7,pc}};''')

    # Z fc normal trim at 0x10141600 (10B): ldr r2, =0x116863e8; add.w r0, r2, r0, lsl #2; add.w r0, r0, r1, lsl #2
    codes['aspect_trim'] = f'''push {{r0,r1,r3,lr}};{c('r0', 0x116863E8)}
        {call('aspect_translate')}mov r2,r0;pop {{r0,r1,r3,lr}};
        add.w r0,r2,r0,lsl #2;add.w r0,r0,r1,lsl #2;
        {c('r12', 0x1014160B)}bx r12;'''
    plan.edit(0x10141600, jump(0x10141600, f['aspect_trim'], 10), 'Aspect horizontal trim table',
              bytes.fromhex('f74a02eb800000eb8100'))

    # Z fc alternate trim at 0x10141542 (10B): ldr r1, =0x116863ac; add.w r0, r0, r0, lsl #1; add.w r1, r1, r0, lsl #2
    codes['aspect_trim_alternate'] = f'''push {{r0,r2,r3,lr}};{c('r0', 0x116863AC)}
        {call('aspect_translate')}mov r1,r0;pop {{r0,r2,r3,lr}};
        add.w r0,r0,r0,lsl #1;add.w r1,r1,r0,lsl #2;
        push {{r0,r1}};{c('r0', 0x1014154D)}str r0,[sp,#4];pop {{r0,pc}};'''
    plan.edit(0x10141542, jump(0x10141542, f['aspect_trim_alternate'], 10),
              'Aspect alternate horizontal trim table', bytes.fromhex('274900eb400001eb8001'))

    codes['aspect_grid_original'] = f'''push.w {{r4-r9,lr}};sub sp,#0x24;mov r6,r1;movs r2,#32;
        {c('r12', (GRID_SITE + 10) | 1)}bx r12;'''
    from .frame import source_codes as frame_source_codes
    codes.update(frame_source_codes(f, include_borders=not mask))
    codes['aspect_grid'] = f'''push {{r4-r6,lr}};mov r4,lr;
        {call('aspect_grid_original')}mov r6,r0;{c('r1', GRID_CALLER)}cmp r4,r1;bne done;
        {call('aspect_get')}cmp r0,#0;beq done;ldr r5,[r0];cmp r5,#0;beq done;cmp r5,#6;bhi done;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#2;bne done;
        subw sp,sp,#0x468;mov r0,sp;{n(VIEWPORT_GETTER)}
        {c('r0', GRID_RECORD)}add r1,sp,#8;
        {c('r2', geometry_table)}add r2,r2,r5,lsl #4;mov r3,r5;
        {call('aspect_frame_prepare')}addw sp,sp,#0x468;
        done:mov r0,r6;pop {{r4-r6,pc}};'''
    if not native_lv:
        plan.edit(GRID_SITE, jump(GRID_SITE, f['aspect_grid'], 10),
                  'Aspect grid frame after normalization', bytes.fromhex('2de9f04389b00e462022'))

    native_lv_info = None
    if native_lv:
        from . import native_lv as nlv
        for key, size in nlv.SIZES.items():
            sizes[key] = size
            f[key] = plan.alloc(bytes(size))
        lv_table, fit_table, lv_rows = nlv.prepare_tables(plan)
        codes.update(nlv.source_codes(f, lv_table, fit_table))
        nlv.install(plan, f)
        native_lv_info = dict(
            version=1,
            lv_table=hex(lv_table),
            fit_table=hex(fit_table),
            hooks=dict(elby=hex(nlv.ELBY_FILL[0]), lv_crop=hex(nlv.LV_CROP_TBL[0]),
                       elbr=hex(nlv.ELBR[0]), fit_wrap=hex(nlv.FIT_WRAP[0]),
                       lv_msg=hex(nlv.LV_MSG[0])),
            fit_rects=[hex(a) for a in nlv.FIT_RECTS],
            geometries=lv_rows,
        )

    from .mask import SIZES as mask_sizes, STATE_SIZE as MASK_STATE_SIZE, SUBMIT_EXPECTED, SUBMIT_SITE, SUBMIT_SIZE, source_codes as mask_source_codes
    mask_offset = None
    if mask:
        for key, size in mask_sizes.items():
            sizes[key] = size
            f[key] = plan.alloc(bytes(size))
        codes.update(mask_source_codes(f, geometry_table=geometry_table))
        plan.edit(SUBMIT_SITE, jump(SUBMIT_SITE, f['aspect_mask_submit'], SUBMIT_SIZE),
                  'Soft aspect mask (LCD + EVF): dim live-view surface at GPU submit boundary',
                  bytes.fromhex(SUBMIT_EXPECTED))
        mask_offset = state_offset + 16

    from .raw_playback import install as install_raw_playback
    raw_playback = install_raw_playback(plan, f, codes, sizes, profiles)
    from .xmp_crop import install as install_xmp_crop
    xmp_crop = install_xmp_crop(plan, f, codes, sizes, profiles)

    return dict(
        page_offset=page_offset, state_offset=state_offset,
        allocation_size=state_offset + 16 + (MASK_STATE_SIZE if mask else 0),
        mask_offset=mask_offset, mask=mask, native_lv=native_lv_info,
        raw_playback=raw_playback, xmp_crop=xmp_crop,
        codes=codes, geometry_table=geometry_table, selectors=selectors,
        function_names=list(codes), shadows=copies, sizes=sizes, profiles=profiles,
    )


def finish(plan, f, extension, identifiers):
    ids = plan.alloc(struct.pack('<7I', *identifiers))
    extension['codes']['aspect_open'] = extension['codes']['aspect_open'].replace('ASPECT_IDS;', c('r1', ids))
    for name, source in extension['codes'].items():
        plan.put(f[name], assemble(source, f[name], extension['sizes'][name]))
    plan.features['aspect_profiles'] = dict(
        names=list(NAMES), default=0,
        functions={k: hex(f[k] | 1) for k in extension['function_names']},
        page_index=PAGE_INDEX, page_offset=extension['page_offset'],
        state_offset=extension['state_offset'], geometry_table=hex(extension['geometry_table']),
        settings_file='WL-ASPECT.CFG', area_key=hex(AREA_KEY), profile_area=2,
        config_magic=hex(MAGIC), raw_preview_playback=extension['raw_playback'],
        xmp_crop=extension['xmp_crop'], profiles=extension['profiles'],
        evf_and_lcd_mask=bool(extension['mask']),
        native_liveview_mask=extension['native_lv'],
        camera_verified=False,
    )
