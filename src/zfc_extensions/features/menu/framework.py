"""Nikon Z fc C 1.81 extension menu framework (decoupled from shutter-sound)."""
import itertools
import struct

from ...assembly import assemble, constant, invoke, jump
from .layout import *
from .slots import BLOCKS, check_refresh, shared

# Verified Z fc C 1.81 menu hooks & navigation callback addresses
ROW_DISPATCH_TABLE = 0x114FD368     # Setup row 0 event table (57 rows, terminator 0x31B)
EVENT_TERMINATOR = 0x31B
ACTIVATE_EVENTS = (0x256, 0x25B, 0x26F, 0x27C)  # Right, OK, Dial, Touch-UP (0x27C on Z fc!)
NAVIGATION_CBS = {
    0x104570E1, 0x104570E3, 0x10457109, 0x104570C5,
    0x104570D1, 0x104570DD, 0x10457157,
}
DEFAULT_MENU_CB = 0x10457401
HOOK_SITES = (
    (0x10455998, 'row', 8),
    (0x1044F1D6, 'getter', 12),
    (0x100725CA, 'shot', 10),
    (0x1006BE2A, 'config', 12),
    (0x1006BDDC, 'data', 8),
    (0x103C61F8, 'route', 8),
    (0x1046BFD8, 'touch_page', 8),
)

CATEGORIES = (
    ('photo', 'Photo', ('aspect', 'zebra', 'nef', 'isodbl')),
    ('effects', 'Image effects', ('plut', 'plutst', 'soft', 'skin', 'grain', 'stamp')),
    ('focus', 'Focus & display', ('trk3d', 'afcol', 'aftrk', 'flock', 'level', 'cdisp', 'portrait')),
    ('video', 'Video', ('bitrate', 'gyro')),
    ('sound', None, ('sound',)),
    ('lab', 'Experimental', ('modules', 'mods')),
)
CATEGORY_PAGES = dict(photo=970, focus=971, video=972, lab=973, effects=985)
CATEGORY_TITLE_SLOTS = dict(
    photo=BLOCKS['category'][0],
    focus=BLOCKS['category'][0] + 1,
    video=BLOCKS['category'][0] + 2,
    lab=BLOCKS['category'][0] + 3,
    effects=BLOCKS['category_effects'][0],
)
ROOT_ORDER = tuple(key for _, _, members in CATEGORIES for key in members)

STATUS_INDEX = 974
STATUS_FEATURES = ()
# 8 rows (fits MAX_ROWS=8): includes live Z fc Gyro IMU sensor probe (ICM-42605 vs Accel only)!
STATUS_ROWS = ('card', 'host', 'imu', 'version', 'features', 'settings', 'copyright', 'project')
STATUS_SLOTS = tuple(base + i for name in ('status', 'status2', 'status3')
                     for base, size in [BLOCKS[name]] for i in range(size))
STATUS_TITLE_SLOT, STATUS_ROOT_VALUE_SLOT = STATUS_SLOTS[:2]
STATUS_SHARED_ROWS = ('host', 'imu', 'copyright', 'project')
_STATUS_SHARED = shared('choice6', 'status')[1:9]  # 8 slots (266..273) inside choice6 (13 slots)
STATUS_LABEL_SLOTS = {
    'card': STATUS_SLOTS[2], 'version': STATUS_SLOTS[3],
    'features': STATUS_SLOTS[4], 'settings': STATUS_SLOTS[5],
    'host': _STATUS_SHARED[0], 'imu': _STATUS_SHARED[1],
    'copyright': _STATUS_SHARED[2], 'project': _STATUS_SHARED[3],
}
STATUS_VALUE_SLOTS = {
    'card': STATUS_SLOTS[6], 'version': STATUS_SLOTS[7],
    'features': STATUS_SLOTS[8], 'settings': STATUS_SLOTS[9],
    'host': _STATUS_SHARED[4], 'imu': _STATUS_SHARED[5],
    'copyright': _STATUS_SHARED[6], 'project': _STATUS_SHARED[7],
}
STATUS_TEXTS = dict(
    title='Status', card='Card file', host='Host', imu='Gyro IMU', version='Version',
    features='Features', settings='Settings', copyright='Copyright', project='Project',
    loaded='Loaded', check='Check', built_in='Built in',
    saved='Saved', not_saved='Not saved', normal='Normal',
    imu_gyro='ICM-42605', imu_accel='Accel only',
)
CARD_LOADED = 0x8000 | (1 << 8)

SLOT_ORDER = (
    'get', 'cas', 'validate', 'convert', 'load', 'start', 'stop', 'trigger', 'complete', 'open',
    'config', 'data', 'shot', 'ensure', 'labels', 'render', 'action', 'row', 'getter', 'route',
    'setup_init', 'show_error', 'save_settings', 'restore_settings', 'settings_close',
    'dismiss_error', 'page_return', 'touch_page', 'rescale',
)
TEXT_ORDER = (
    'entry', 'title', 'volume', 'enable', 'file', 'preview', 'reload', 'off', 'on', 'none',
    'root', 'one', 'two', 'three', 'four', 'empty', 'current', 'missing', 'read', 'invalid', 'close',
    'busy', 'queue', 'audio', 'ok', 'save',
)
FRAMEWORK_TEXTS = dict(entry='Extensions', title='Extensions', empty='', current='*', ok='OK',
                       save='Settings not saved')
ERROR_KEYS = ('empty', 'missing', 'read', 'invalid', 'close', 'busy', 'queue', 'audio', 'save')
PLAIN_POPUP_OFFSET = WAV_OFFSET
SEED_RECORD_BYTES = 32


def root_layout(present):
    rows, categories = [], []
    for key, title, members in CATEGORIES:
        have = tuple(m for m in members if m in present)
        if not have:
            continue
        if title is None or len(have) == 1:
            rows.extend(have)
        else:
            rows.append(key)
            categories.append(dict(key=key, title=title, members=have, index=CATEGORY_PAGES[key],
                                   title_slot=CATEGORY_TITLE_SLOTS[key]))
    if len(rows) == 1 and categories:
        return list(categories[0]['members']), []
    return rows, categories


def menu_paths(group, categories, category_ids, by_key):
    paths = {}
    if group.get('status'):
        paths['status'] = [dict(page=PAGE_INDEX, row=group['status']['root_row'],
                                control_id=category_ids['status'], opens=STATUS_INDEX)]
    for key in list(by_key) + (['sound'] if 'sound' in group['order'] else []):
        target = by_key[key]['index'] if key in by_key else SOUND_GROUP_INDEX
        cat = next((c for c in categories if key in c['members']), None)
        if cat:
            paths[key] = [
                dict(page=PAGE_INDEX, row=cat['root_row'], control_id=category_ids[cat['key']], opens=cat['index']),
                dict(page=cat['index'], row=cat['members'].index(key), control_id=category_ids[key], opens=target),
            ]
        elif key in group['order']:
            paths[key] = [dict(page=PAGE_INDEX, row=group['order'].index(key),
                               control_id=category_ids[key], opens=target)]
    return paths


def seed_record(plan, menu_object, callback, name):
    record = plan.image.words(menu_object + 16, 1)[0]
    if getattr(plan, 'card', False):
        copy = plan.copy_table(record, SEED_RECORD_BYTES, [(0, struct.pack('<I', callback | 1), None)])
        plan.edit(menu_object + 16, struct.pack('<I', copy), f'{name}: RAM record', struct.pack('<I', record))
    else:
        plan.edit(record, struct.pack('<I', callback | 1), name)


def add(plan, sound=False, menu_tab=False, bitrate=False, aspect=False, zebra=False, stamp=False,
        grain=False, plut=False, soft=False, skin=False, portrait=False, nef=False, gyro=False,
        trk3d=False, afcol=False, aftrk=False, flock=False, level=False, cdisp=False, isodbl=False,
        fnkey=False, imenu=False, aspect_mask=False, aspect_native_lv=False, build_tag='zfc-dev',
        resident_id=None, feature_count=None):
    if cdisp and level:
        raise ValueError('Custom DISP replaces the standalone Level type page: choose one')
    grouped = bool(menu_tab or bitrate or aspect or zebra or fnkey or imenu or stamp or grain or plut
                   or soft or skin or portrait or nef or gyro or trk3d or afcol or aftrk or flock
                   or level or cdisp or isodbl)
    if not (sound or grouped):
        raise ValueError('The extension menu needs shutter-sound or at least one feature page')
    if sound:
        from ..sound import shutter_sound
    im = plan.image
    if im.read(STATE_ANCHOR, 44) != bytes(44):
        raise ValueError('Extension menu state requires unused Z fc page-0 slot at 0xC18365F8')
    setup_header = list(im.words(SETUP_META_SOURCE, 7))
    if setup_header[5] & 0xFFFF != SETUP_STOCK_ROWS:
        raise ValueError(f'Unexpected Z fc Setup menu row count: {setup_header[5] & 0xFFFF}')

    anchor_table = im.words(ANCHOR_PAGE + 16, 1)[0]
    sizes = {
        'get': 128, 'cas': 96, 'open': 192, 'ensure': 768, 'labels': 1024, 'render': 640,
        'action': 1024, 'row': 256, 'getter': 384, 'route': 320, 'setup_init': 128,
        'show_error': 192, 'dismiss_error': 96, 'page_return': 96, 'touch_page': 48,
    }
    from . import config_store
    if sound:
        sizes.update(shutter_sound.SIZES)
    sizes = {name: sizes[name] for name in SLOT_ORDER if name in sizes}
    sizes.update(config_store.SIZES)
    if aspect:
        sizes.update(ensure=1024, getter=512, route=448, row=384)
    if grouped:
        sizes.update(ensure=1280, getter=640, route=640, action=1280)
    for flag in (stamp, nef, grain, plut, plut, soft, skin, fnkey, gyro, trk3d, afcol, aftrk, flock, level, isodbl):
        if flag:
            sizes.update(
                ensure=sizes['ensure'] + 128, getter=sizes['getter'] + 64,
                route=sizes['route'] + 64, action=sizes['action'] + 128,
            )
    if cdisp:
        sizes.update(
            ensure=sizes['ensure'] + 256, getter=sizes['getter'] + 128,
            route=sizes['route'] + 128, action=sizes['action'] + 256,
            render=sizes['render'] + 64,
        )
    if imenu:
        sizes.update(ensure=sizes['ensure'] + 32)

    present = {key for key, on in dict(
        bitrate=bitrate, aspect=aspect, zebra=zebra, fnkey=fnkey, stamp=stamp, grain=grain,
        plut=plut, plutst=plut, soft=soft, skin=skin, portrait=portrait, nef=nef, gyro=gyro,
        trk3d=trk3d, afcol=afcol, aftrk=aftrk, flock=flock, level=level, cdisp=cdisp,
        isodbl=isodbl, sound=sound and grouped,
    ).items() if on}
    root_keys, categories = root_layout(present) if grouped else ([], [])
    card = bool(getattr(plan, 'card', False))
    status = None
    if grouped:
        status = dict(
            key='status', title=STATUS_TEXTS['title'], index=STATUS_INDEX,
            title_slot=STATUS_TITLE_SLOT, system=STATUS_ROWS,
            members=tuple(k for k in STATUS_FEATURES if k in present), card=card,
        )
        root_keys = ['status'] + list(root_keys)
        sizes.update(
            ensure=sizes['ensure'] + 64, getter=sizes['getter'] + 48, route=sizes['route'] + 32,
            action=sizes['action'] + 128, labels=sizes['labels'] + 768,
            show_error=sizes['show_error'] + 32, render=sizes['render'] + 32, status_info=288,
        )
    if categories:
        n = len(categories)
        members = sum(len(cat['members']) for cat in categories)
        sizes.update(
            ensure=sizes['ensure'] + 64 * n, getter=sizes['getter'] + 48 * n,
            route=sizes['route'] + 32 * n, action=sizes['action'] + 96 * n + 64 * members,
            labels=sizes['labels'] + 32 * n,
        )
    native_flags = dict(
        aspect=aspect, zebra=zebra, portrait=portrait, stamp=stamp,
        bitrate=bitrate, trk3d=trk3d, afcol=afcol, aftrk=aftrk,
    )
    native_menus = tuple(menu for menu in NATIVE_MENUS if any(native_flags.get(k) for k in menu[3]))
    if native_menus:
        sizes.update(row=768)
        for name, _, _, keys in native_menus:
            sizes[f'select_{name}'] = 128
            sizes[f'init_{name}'] = 128
            sizes.update({f'direct_{key}': 96 for key in keys if native_flags.get(key)})

    f = {name: plan.alloc(bytes(size)) for name, size in sizes.items()}
    if aspect and grain:
        f['grain_crd'] = plan.alloc(bytes(256))
    from . import text as ui_text
    text_resources = ui_text.prepare(plan, f)

    own_indexes = [PAGE_INDEX] + ([FILES_INDEX, SWITCH_INDEX] if sound else []) + [POPUP_INDEX]
    tables = {i: plan.alloc(bytes(32)) for i in own_indexes}
    metas = {i: plan.alloc(bytes(28)) for i in own_indexes}
    texts = dict(FRAMEWORK_TEXTS)
    if sound:
        texts.update(shutter_sound.TEXTS)
        if grouped:
            texts['entry'] = texts['title'] = 'Extensions'
    strings = {key: text_resources.alloc(texts[key]) for key in TEXT_ORDER if key in texts}
    for cat in categories:
        strings[f"category_{cat['key']}"] = text_resources.alloc(cat['title'])
    if status:
        from ..card import loader as card_loader
        status['strings'] = {key: text_resources.alloc(text) for key, text in STATUS_TEXTS.items()}
        status['strings']['host_value'] = text_resources.alloc(f'C 1.81 / v{card_loader.VERSION}')
        status['strings']['version_value'] = text_resources.alloc(build_tag)
        status['features'] = total = feature_count if feature_count is not None else len(present)
        status['strings']['features_value'] = text_resources.alloc(f'{total} features', (f'{total} 项', f'{total} 項'))
        status['strings']['copyright_value'] = text_resources.alloc('Wonder Lantern')
        status['strings']['project_value'] = text_resources.alloc('Wonder Lantern Z fc')
        status['string'] = status['strings']['title']
    if sound:
        parts = shutter_sound.prepare(plan, text_resources, strings, grouped)
    errors = plan.alloc(struct.pack('<9I', *[strings.get(k, strings['empty']) for k in ERROR_KEYS]))
    if sound:
        parts.update(shutter_sound.prepare_ids(plan))

    setup_parent = im.words(SETUP_OBJECT + 4, 1)[0]
    template = plan.alloc(struct.pack('<11I', (PAGE_INDEX << 16) | 2, setup_parent, 0, 0,
                                      tables[PAGE_INDEX], 0, 0, 0, 0, 0, metas[PAGE_INDEX]))
    child_templates = {
        i: plan.alloc(struct.pack('<11I', (i << 16) | 2, 0, 0, 0, tables[i], 0, 0, 0, 0, 0, metas[i]))
        for i in own_indexes[1:]
    }

    def declare(index):
        tables[index], metas[index] = plan.alloc(bytes(32)), plan.alloc(bytes(28))
        child_templates[index] = plan.alloc(struct.pack(
            '<11I', (index << 16) | 2, 0, 0, 0, tables[index], 0, 0, 0, 0, 0, metas[index],
        ))

    pages = []
    popup_offset = POPUP_OFFSET if sound else PLAIN_POPUP_OFFSET
    cfg_buf_offset = ((NEW_SIZE if sound else popup_offset + 44) + 63) & ~63
    cfg_lock_offset = cfg_buf_offset + config_store.BUF_BYTES
    allocation_size = cfg_lock_offset + 64
    cfg_paths = config_store.prepare(plan)

    def register(key, module, rows, prefix=None, restore=(), value_slot=None, prepare=None,
                 refresh_blocks=(), **options):
        nonlocal allocation_size
        declare(module.PAGE_INDEX)
        page = prepare() if prepare else module.prepare(plan, f, text_resources, allocation_size, **options)
        value_slot = value_slot or module.CURRENT_SLOT
        page.update(
            key=key, module=module, rows=rows, index=module.PAGE_INDEX, functions=prefix or key,
            restore=restore, template=child_templates[module.PAGE_INDEX],
            fd_offset=page.get('fd_offset', 4), root_slot=module.ROOT_SLOT, value_slot=value_slot,
            refresh_slots=(module.ROOT_SLOT, value_slot) + tuple(
                slot for name in refresh_blocks
                for slot in range(BLOCKS[name][0], BLOCKS[name][0] + BLOCKS[name][1])
            ),
        )
        allocation_size = page['allocation_size']
        pages.append(page)
        return page

    # Feature page registrations (each module imported lazily when enabled)
    if bitrate:
        from ..video import bitrate_ui as bu
        video = register('bitrate', bu, getattr(bu, 'ROWS', 3), restore=('bitrate_restore',),
                         refresh_blocks=('video',))
        video['default'] = video.get('default', 2)
    if aspect:
        from ..aspect import ui as au
        register('aspect', au, 7, restore=('aspect_restore', 'aspect_sync'), refresh_blocks=('aspect',),
                 mask=aspect_mask, native_lv=aspect_native_lv)
    if zebra:
        from ..photo import zebra_ui as zu
        register('zebra', zu, 2, restore=('zebra_restore',), refresh_blocks=('zebra',))
    if fnkey:
        from ..photo import fn_zebra as fk
        register('fnkey', fk, fk.ROWS, restore=('fnkey_restore',), refresh_blocks=('fnkey', 'fnkey2', 'fnkey3'))
    if portrait:
        from ..portrait import menu as pm
        register('portrait', pm, pm.ROWS, restore=('portrait_restore',), refresh_blocks=('portrait',))
    if stamp:
        from ..photo import date_stamp_ui as su
        register('stamp', su, su.ROWS, restore=('stamp_restore',), refresh_blocks=('stamp',))
    if grain:
        from ..photo import film_grain_ui as gr
        register('grain', gr, gr.ROWS, restore=('grain_restore',), refresh_blocks=('grain',))
    if plut:
        from ..photo import photo_lut_ui as pl
        register('plut', pl, pl.ROWS, restore=('plut_restore',))['draw'] = 'plut_rows'
        from ..photo import photo_lut_strength_ui as pst
        register('plutst', pst, pst.ROWS)
    if soft:
        from ..photo import soft_focus_ui as sf
        register('soft', sf, sf.ROWS, restore=('soft_restore',))
    if skin:
        from ..photo import skin_soften_ui as sk
        register('skin', sk, sk.ROWS, restore=('skin_restore',))
    if nef:
        from ..nef import ui as nu
        register('nef', nu, 3, restore=('nef_restore',), refresh_blocks=('nef',))
    if gyro:
        from ..gyro import ui as gu
        register('gyro', gu, gu.ROWS, restore=('gyro_restore',), refresh_blocks=('gyro',))
    if trk3d:
        from ..tracking3d import ui as fu
        register('trk3d', fu, fu.ROWS, restore=('trk3d_restore',), refresh_blocks=('trk3d',))
    if afcol:
        from ..photo import af_frame_colour_ui as au_col
        register('afcol', au_col, au_col.ROWS, restore=('afcol_restore',), refresh_blocks=('afcol',))
    if aftrk:
        from ..photo import af_tracker_ui as at
        register('aftrk', at, at.ROWS, restore=('aftrk_restore',))
    if flock:
        from ..photo import focus_lock_ui as fl
        register('flock', fl, fl.ROWS, entries=plan.focus_lock_entries)
    if level:
        from ..photo import level_ui as lu
        register('level', lu, lu.ROWS, restore=('level_restore',))
    if cdisp:
        from ..liveview import custom_disp_ui as cdu
        cdisp_root, cdisp_detail = cdu.prepare(plan, f, text_resources, allocation_size)
        register('cdisp', cdu.ROOT, cdu.ROOT_ROWS, restore=('cdisp_restore',),
                 prepare=lambda: cdisp_root)['draw'] = 'cdisp_page_labels'
        register('cdispd', cdu.DETAIL, cdu.DETAIL_ROWS,
                 prepare=lambda: cdisp_detail)['draw'] = 'cdispd_page_labels'
        cdisp_detail['parent_offset'] = cdisp_root['page_offset']
    if isodbl:
        from ..photo import iso_double_click_ui as idu
        register('isodbl', idu, idu.ROWS, restore=('isodbl_restore',))

    states = []
    if imenu:
        from ..photo import imenu_page2 as ip
        states.append(ip.prepare_state(plan, f, allocation_size,
                                       items=ip.built_items(aspect=aspect, grain=grain, plut=plut,
                                                            stamp=stamp, soft=soft, skin=skin)))
        allocation_size = states[-1]['allocation_size']

    by_key = {page['key']: page for page in pages}
    used = set()
    for index in range(PAGE_COUNT):
        page = im.words(STATE_ANCHOR + index * 44, 11)
        if not any(page):
            continue
        meta = im.words(page[10], 7)
        for row in range(meta[5] & 0xFFFF):
            used.add(struct.unpack('<H', im.read(meta[3] + row * 28 + 24, 2))[0])

    native_ids = (i for i in range(0x2FFF, 0x2400, -1) if i not in used)
    native = []
    for name, page_object, stock_rows, keys in native_menus:
        present_keys = tuple(key for key in keys if key in by_key)
        for key in present_keys:
            by_key[key]['direct'] = True
        native.append(dict(name=name, object=page_object, first_row=stock_rows, keys=present_keys,
                           select=f'select_{name}', ids=tuple(itertools.islice(native_ids, len(present_keys)))))

    group = None
    if grouped:
        order = list(root_keys)
        if sound:
            declare(SOUND_GROUP_INDEX)
            group = dict(order=order, page_offset=allocation_size, allocation_size=allocation_size + 44,
                         template=child_templates[SOUND_GROUP_INDEX],
                         labels={'sound': SOUND_GROUP_TITLE_SLOT}, values={'sound': ENABLED_VALUE_SLOT})
        else:
            group = dict(order=order, page_offset=None, allocation_size=allocation_size, labels={}, values={})
        for cat in categories:
            declare(cat['index'])
            cat.update(page_offset=group['allocation_size'], template=child_templates[cat['index']],
                       root_row=order.index(cat['key']), string=strings[f"category_{cat['key']}"],
                       first_id_word=plan.alloc(bytes(4)))
            group['allocation_size'] += 44
            group['labels'][cat['key']], group['values'][cat['key']] = cat['title_slot'], EMPTY_SLOT
        group['categories'] = categories
        if status:
            declare(STATUS_INDEX)
            status.update(page_offset=group['allocation_size'], template=child_templates[STATUS_INDEX],
                          root_row=order.index('status'), first_id_word=plan.alloc(bytes(4)),
                          flag_offset=group['allocation_size'] + 44)
            group['allocation_size'] += 48
            group['labels']['status'], group['values']['status'] = STATUS_TITLE_SLOT, STATUS_ROOT_VALUE_SLOT
        group['status'] = status
        for page in pages:
            group['labels'][page['key']], group['values'][page['key']] = page['root_slot'], page['value_slot']
            cat = next((cat for cat in categories if page['key'] in cat['members']), None)
            if cat:
                page.update(category=cat, category_row=cat['members'].index(page['key']),
                            parent_offset=cat['page_offset'])
            elif page['key'] in order:
                page['root_row'] = order.index(page['key'])
            if status and page['key'] in status['members']:
                page['status_row'] = len(status['system']) + status['members'].index(page['key'])

    refresh = {'framework': [ENTRY_SLOT, TITLE_SLOT, EMPTY_SLOT, CURRENT_SLOT, POPUP_BODY_SLOT, POPUP_OK_SLOT]}
    if grouped:
        for key in group['labels']:
            if group['labels'][key] != EMPTY_SLOT:
                refresh.setdefault(key, []).append(group['labels'][key])
            if group['values'][key] != EMPTY_SLOT:
                refresh.setdefault(key, []).append(group['values'][key])
        if status:
            refresh['status'] += [
                slot for row in status['system'] if row not in STATUS_SHARED_ROWS
                for slot in (STATUS_LABEL_SLOTS[row], STATUS_VALUE_SLOTS[row])
            ]
    for page in pages:
        refresh.setdefault(page['key'], []).extend(slot for slot in page['refresh_slots'] if slot != EMPTY_SLOT)
    check_refresh(refresh)

    codes = shutter_sound.code(plan, f, parts, anchor_table) if sound else {}
    codes.update(config_store.code(f, cfg_paths, cfg_buf_offset, cfg_lock_offset))
    from .ui import ui_code
    fragments = shutter_sound.fragments(f, strings, parts, child_templates, group) if sound else None
    codes.update(ui_code(
        f, strings, errors, anchor_table, template, child_templates, pages,
        sidebar_parent=setup_parent, group=group, sound=fragments,
        popup_offset=popup_offset, allocation_size=cfg_lock_offset + 64,
        states=states, ensure_root=menu_tab,
    ))

    c = constant
    call = lambda name: invoke(f[name])
    owned_pages = own_indexes + [page['index'] for page in pages]
    if grouped and sound:
        owned_pages.append(SOUND_GROUP_INDEX)
    owned_pages += [cat['index'] for cat in categories] + ([STATUS_INDEX] if status else [])
    codes['row'] = ui_text.row_code(f, SETUP_OBJECT, ENTRY_ID, owned_pages, native)

    for menu in native:
        for key in menu['keys']:
            page = by_key[key]
            codes[f'direct_{key}'] = f"""push {{r4,lr}};{call('ensure')}cmp r0,#0;beq done;
                {c('r1', page['page_offset'])}add r0,r0,r1;{c('r1', setup_parent)}str r1,[r0,#4];
                {call(page['functions'] + '_open')}done:movs r0,#0;pop {{r4,pc}};"""
        original = im.words(im.words(menu['object'] + 16, 1)[0], 1)[0]
        codes[f"init_{menu['name']}"] = f"""push {{r0-r4,lr}};{call(menu['select'])}{call('labels')}
            pop {{r0-r4,lr}};{c('r12', original | 1)}bx r12;"""

    setup_controls = im.read(setup_header[3], SETUP_STOCK_ROWS * 28)
    entry = bytearray(setup_controls[-28:])
    struct.pack_into('<I', entry, 0, ENTRY_SLOT)
    struct.pack_into('<I', entry, 16, 0x3001)
    struct.pack_into('<I', entry, 24, ENTRY_ID)
    unicode_controls = plan.alloc(setup_controls + entry)
    struct.pack_into('<I', entry, 16, 0x1201)
    controls_address = plan.alloc(setup_controls + entry)
    ui_text.configure_entry(plan, f, controls_address, unicode_controls)

    original_setup = im.words(im.words(SETUP_OBJECT + 16, 1)[0], 1)[0]
    codes['setup_init'] = f"""
        push {{r4,lr}}; mov r4,r0; {call('entry_select')} {call('labels')} mov r0,r4;
        {invoke(original_setup)} pop {{r4,pc}};
    """
    code_sizes = {}
    for name, source in codes.items():
        raw = assemble(source, f[name], sizes[name])
        plan.put(f[name], raw)
        code_sizes[name] = len(raw)
    zero = plan.alloc(bytes.fromhex('00207047 01207047'))

    source_events = []
    for n in range(200):
        row = im.words(ROW_DISPATCH_TABLE + n * 16, 4)
        source_events.append(row)
        if row[0] == EVENT_TERMINATOR:
            break
    else:
        raise ValueError('Missing Z fc native event-map terminator')

    def events(callback, up=None, down=None):
        words = []
        for event, fn, predicate, destination in source_events:
            if event in ACTIVATE_EVENTS:
                fn, predicate, destination = callback | 1, 0, PAGE_COUNT
            elif up is not None and event in (0x253, 0x26D):
                fn, predicate, destination = up | 1, predicate, PAGE_COUNT
            elif down is not None and event in (0x254, 0x26E):
                fn, predicate, destination = down | 1, predicate, PAGE_COUNT
            elif fn not in NAVIGATION_CBS:
                fn, predicate = 0, 0
                destination = PREV_PAGE if destination == PREV_PAGE else PAGE_COUNT
            words.extend((event, fn, predicate, destination))
        return plan.alloc(struct.pack('<' + 'I' * len(words), *words))

    entry_events = events(f['open'])
    owned_events = events(f['action'])
    scroll_events = {}
    if plut:
        scroll_events[pl.PAGE_INDEX] = events(f['action'], up=f['plut_up'], down=f['plut_down'])

    dispatch_address = plan.alloc(im.read(setup_header[4], SETUP_STOCK_ROWS * 4) + struct.pack('<I', entry_events))
    if not menu_tab:
        plan.edit(SETUP_META_SOURCE + 12, struct.pack('<2I', controls_address, dispatch_address),
                  'Extension menu entry tables')
        plan.edit(SETUP_META_SOURCE + 20, struct.pack('<I', (setup_header[5] & 0xFFFF0000) | (SETUP_STOCK_ROWS + 1)),
                  'Settings row count with extension entry')
        seed_record(plan, SETUP_OBJECT, f['setup_init'], 'Seed extension entry before settings rows')

    for menu in native:
        source = im.rom(im.words(menu['object'] + 40, 1)[0])
        header = im.words(source, 7)
        count = header[5] & 0xFFFF
        if count != menu['first_row'] or im.words(menu['object'] + 4, 1)[0] != setup_parent:
            raise ValueError(f"Unexpected native Z fc {menu['name']} menu")
        stock_controls = im.read(header[3], count * 28)

        def direct_rows(flags):
            added = bytearray()
            for key, ident in zip(menu['keys'], menu['ids']):
                row = bytearray(entry)
                struct.pack_into('<I', row, 0, by_key[key]['root_slot'])
                struct.pack_into('<I', row, 16, flags)
                struct.pack_into('<I', row, 24, ident)
                added += row
            return bytes(added)

        unicode_table = plan.alloc(stock_controls + direct_rows(0x3001))
        ascii_table = plan.alloc(stock_controls + direct_rows(0x1201))
        ui_text.configure_entry(plan, f, ascii_table, unicode_table, menu['select'])
        row_events = [events(f[f'direct_{key}']) for key in menu['keys']]
        dispatch = plan.alloc(im.read(header[4], count * 4) + struct.pack(f'<{len(row_events)}I', *row_events))
        plan.edit(source + 12, struct.pack('<2I', ascii_table, dispatch), f"Native {menu['name']} menu direct rows")
        plan.edit(source + 20, struct.pack('<I', (header[5] & 0xFFFF0000) | (count + len(row_events))),
                  f"Native {menu['name']} menu row count")
        seed_record(plan, menu['object'], f[f"init_{menu['name']}"], f"Seed native {menu['name']} menu rows")

    leaf = im.words(STATE_ANCHOR + LEAF_TEMPLATE_INDEX * 44, 11)
    if not setup_parent or leaf[1] != setup_parent:
        raise ValueError('Unexpected native Z fc settings tab parent')
    leaf_header = list(im.words(leaf[10], 7))
    if leaf_header[0] != 0x1008:
        raise ValueError('Unexpected native Z fc leaf menu flags')
    base_layout = bytearray(im.read(leaf_header[2], 96))
    if im.words(leaf_header[2] + 32, 8)[1] != 4:
        raise ValueError('Native Z fc back icon record missing')
    if im.words(leaf_header[2] + 64, 8)[1] != 0:
        raise ValueError('Unexpected Z fc leaf layout terminator')
    struct.pack_into('<I', base_layout, 28, HEADER_OBJECT_ID << 16)

    top_layout = bytearray(im.read(setup_header[2], 64))
    title_record = im.words(setup_header[2], 8)
    if title_record[1] != 1 or title_record[7] != HEADER_OBJECT_ID << 16 or im.words(setup_header[2] + 32, 8)[1] != 0:
        raise ValueError('Unexpected stock Z fc settings layout')

    if set(ROOT_IDS + FILE_IDS + SWITCH_IDS + (ENTRY_ID, POPUP_ID, VOLUME_ID)) & used:
        raise ValueError('Custom control identifiers conflict with stock Z fc IDs')

    page_report = {}
    page_specs = [(PAGE_INDEX, 4, ROOT_LABEL_SLOT, ENABLED_VALUE_SLOT, TITLE_SLOT, ROOT_IDS)]
    if sound:
        page_specs[0] = (PAGE_INDEX, shutter_sound.ROWS, ROOT_LABEL_SLOT, ENABLED_VALUE_SLOT,
                         TITLE_SLOT, shutter_sound.ROW_IDS)
        page_specs += shutter_sound.PAGE_SPECS
    page_specs.append((POPUP_INDEX, 1, POPUP_OK_SLOT, EMPTY_SLOT, TITLE_SLOT, (POPUP_ID,)))
    free_ids = (i for i in range(0x2400, 0x3000) if i not in used)

    def claim_ids(count):
        ids = tuple(itertools.islice(free_ids, count))
        if len(ids) != count:
            raise ValueError('No free control IDs for owned menu pages')
        return ids

    category_ids = {}
    for page in pages:
        ids = claim_ids(page['rows'] + 1)
        category_ids[page['key']] = ids[-1]
        module = page['module']
        page_specs.append((page['index'], page['rows'], module.LABEL_SLOT, module.MARK_SLOT, module.TITLE_SLOT, ids[:-1]))
        if page['key'] in ('cdisp', 'cdispd'):
            page['ids'] = ids[:-1]
        else:
            module.finish(plan, f, page, ids[:-1])
    if cdisp:
        cdu.finish(plan, f, by_key['cdisp'], by_key['cdispd'], by_key['cdisp']['ids'], by_key['cdispd']['ids'])

    row_slots, choice_rows = {}, set()
    if sound:
        row_slots[SOUND_GROUP_INDEX if grouped else PAGE_INDEX] = list(shutter_sound.ROW_SLOTS)
    if plut:
        row_slots[pl.PAGE_INDEX] = list(pl.ROW_SLOTS)
        choice_rows.add(pl.PAGE_INDEX)
    for page in pages:
        module = page['module']
        if hasattr(module, 'LABEL_SLOTS'):
            row_slots[page['index']] = list(zip(module.LABEL_SLOTS, module.MARK_SLOTS))
            if not getattr(module, 'WIDE_VALUES', False):
                choice_rows.add(page['index'])

    if grouped:
        if sound:
            category_ids['sound'] = claim_ids(1)[0]
        for cat in categories:
            category_ids[cat['key']] = claim_ids(1)[0]
        if status:
            category_ids['status'] = claim_ids(1)[0]
            status['ids'] = claim_ids(len(status['system']) + len(status['members']))
            plan.put(status['first_id_word'], struct.pack('<I', status['ids'][0]))
        page_specs[0] = (
            PAGE_INDEX, len(group['order']), ROOT_LABEL_SLOT, ENABLED_VALUE_SLOT, TITLE_SLOT,
            tuple(category_ids[key] for key in group['order']),
        )
        row_slots[PAGE_INDEX] = [(group['labels'][key], group['values'][key]) for key in group['order']]
        for cat in categories:
            plan.put(cat['first_id_word'], struct.pack('<I', category_ids[cat['members'][0]]))
            page_specs.append((
                cat['index'], len(cat['members']), ROOT_LABEL_SLOT, EMPTY_SLOT, cat['title_slot'],
                tuple(category_ids[key] for key in cat['members']),
            ))
            row_slots[cat['index']] = [(group['labels'][key], group['values'][key]) for key in cat['members']]
        if status:
            page_specs.append((STATUS_INDEX, len(status['ids']), ROOT_LABEL_SLOT, EMPTY_SLOT, STATUS_TITLE_SLOT,
                               status['ids']))
            row_slots[STATUS_INDEX] = (
                [(STATUS_LABEL_SLOTS[k], STATUS_VALUE_SLOTS[k]) for k in status['system']]
                + [(group['labels'][k], group['values'][k]) for k in status['members']]
            )
        if sound:
            page_specs.append((SOUND_GROUP_INDEX, shutter_sound.ROWS, ROOT_LABEL_SLOT, ENABLED_VALUE_SLOT,
                               SOUND_GROUP_TITLE_SLOT, shutter_sound.ROW_IDS))

    scrolling = {pl.PAGE_INDEX} if plut else set()
    for index, count, label, value, title, identifiers in page_specs:
        if count > MAX_ROWS and index not in scrolling:
            raise ValueError(f'Owned menu page {index} has {count} rows; only {MAX_ROWS} fit one screen')
        visible = min(count, MAX_ROWS)
        is_root = index == PAGE_INDEX
        is_sound_group = grouped and sound and index == SOUND_GROUP_INDEX
        controls = bytearray()
        for i in range(count):
            control = bytearray(entry)
            label_slot = row_slots[index][i][0] if index in row_slots else label + i
            struct.pack_into('<I', control, 0, label_slot)
            struct.pack_into('<I', control, 16, 0x1209)
            if index in row_slots:
                value_slot = row_slots[index][i][1]
            elif is_root or is_sound_group:
                value_slot = value + i if i < 2 else EMPTY_SLOT
            else:
                value_slot = value + i
            struct.pack_into('<I', control, 20, value_slot)
            struct.pack_into('<I', control, 24, identifiers[i])
            controls.extend(control)
        control_address = plan.alloc(controls)
        page_events = scroll_events.get(index, owned_events)
        dispatch = plan.alloc(struct.pack('<' + 'I' * count, *([page_events] * count)))
        layout = bytearray(top_layout if menu_tab and is_root else base_layout)
        struct.pack_into('<I', layout, 0, title)
        if menu_tab and is_root:
            blank = bytearray(top_layout[:32])
            struct.pack_into('<I', blank, 0, EMPTY_SLOT)
            struct.pack_into('<4h', blank, 16, 628, 0, 720, 54)
            struct.pack_into('<I', blank, 28, ROOT_BLANK_OBJECT << 16)
            layout = layout[:32] + blank + layout[32:]
        if index == POPUP_INDEX:
            body = bytearray(base_layout[:32])
            struct.pack_into('<I', body, 0, POPUP_BODY_SLOT)
            struct.pack_into('<4h', body, 16, 150, 150, 620, 260)
            struct.pack_into('<I', body, 28, POPUP_BODY_OBJECT << 16)
            layout = layout[:64] + body + bytes(32)
        layout_address = plan.alloc(layout)

        boxes, labels, values = [], [], []
        for row in range(visible):
            y = ROW_TOP + row * ROW_PITCH
            boxes.extend((72, y, 702, y + 48))
            if index in choice_rows:
                has_value = None
            elif index in row_slots:
                has_value = row_slots[index][row][1] != EMPTY_SLOT
            elif is_root or is_sound_group:
                has_value = row < 2
            else:
                has_value = None
            if has_value is None:
                label_right, value_left = 550, 570
            else:
                label_right, value_left = (350, 366) if has_value else (696, 696)
            labels.extend((78, y + 4, label_right, y + 44))
            values.extend((value_left, y, 696, y + 48))
        if index == POPUP_INDEX:
            boxes, labels, values = [250, 280, 500, 332], [270, 284, 480, 328], [480, 280, 480, 332]
        rectangles = [plan.alloc(struct.pack('<' + 'h' * len(rect), *rect)) for rect in (boxes, labels, values)]
        geometry = plan.alloc(struct.pack('<4I', visible, *rectangles))
        header = leaf_header.copy()
        header[0] &= ~8
        header[1:5] = [geometry, layout_address, control_address, dispatch]
        header[5] = (visible << 16) | count
        plan.put(metas[index], struct.pack('<7I', *header))
        plan.put(tables[index], struct.pack(
            '<8I', f['render'] | 1, (f['dismiss_error'] if index == POPUP_INDEX else zero) | 1,
            DEFAULT_MENU_CB, (zero + 4) | 1, zero | 1, zero | 1, zero | 1, DEFAULT_MENU_CB,
        ))
        page_report[str(index)] = {
            'metadata': hex(metas[index]), 'functions': hex(tables[index]),
            'count': count, 'visible': visible, 'controls': hex(control_address), 'layout': hex(layout_address),
            'geometry': hex(geometry), 'title_index': title, 'label_start': label, 'value_start': value,
            'back_icon': not (menu_tab and is_root), 'header_object_id': hex(HEADER_OBJECT_ID),
        }

    for site, name, length in HOOK_SITES:
        if name in f:
            plan.edit(site, jump(site, f[name], length),
                      ('Sound hook: ' if name in ('shot', 'config', 'data') else 'Menu hook: ') + name)

    report = {
        'functions': {k: hex(v | 1) for k, v in f.items()}, 'code_sizes': code_sizes,
        'pages': page_report, 'state_anchor': hex(STATE_ANCHOR + 16), 'anchor_table': hex(anchor_table),
        'page_template': hex(template),
        'persistent_state_size': (group['allocation_size'] if grouped else NEW_SIZE) + 63,
        'root_parent': hex(setup_parent), 'shutter_sound': bool(sound), 'popup_offset': popup_offset,
        'menu_categories': ([dict(key=key, row=row, control_id=category_ids[key],
                                  page_index=(by_key[key]['index'] if key in by_key else
                                              CATEGORY_PAGES[key] if key in CATEGORY_PAGES else
                                              STATUS_INDEX if key == 'status' else SOUND_GROUP_INDEX))
                             for row, key in enumerate(group['order'])] if grouped else []),
        'menu_paths': menu_paths(group, categories, category_ids, by_key) if grouped else {},
        'setup_entry_id': hex(ENTRY_ID), 'settings_count': SETUP_STOCK_ROWS + 1,
        'ui_text_api': {
            'ascii': hex(ui_text.UI_TEXT_ASCII), 'utf16': hex(ui_text.UI_TEXT_UTF16),
            'language_key': hex(ui_text.LANGUAGE_KEY), 'unicode_style': ui_text.UNICODE_STYLE,
        },
        'imu_status_probe': '0xC1807DDC == 1 -> ICM-42605, 0 -> Accel only',
    }
    if menu_tab:
        from . import tab
        tab.add(plan, f, cfg_lock_offset + 12)
    if card:
        boot = plan.alloc(bytes(24))
        plan.put(boot, assemble(f"push {{r4,lr}};{invoke(f['ensure'])}movs r0,#1;pop {{r4,pc}};", boot, 24))
        plan.on_load_first(boot)
        report['boot_ensure'] = hex(boot | 1)
    plan.features['menu_framework'] = report
    if sound:
        report.update(shutter_sound.report(grouped))
        plan.features['shutter_sound'] = report
    return report
