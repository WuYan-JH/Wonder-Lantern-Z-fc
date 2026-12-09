"""8th tab in the Nikon Z fc C 1.81 stock menu tab bar (--menu-tab)."""
import struct
from importlib.resources import files

from ...assembly import assemble, constant, invoke, jump
from . import images
from .layout import PAGE_COUNT, PAGE_INDEX as ROOT_PAGE, PAGE_OFFSET, POPUP_INDEX
from .ui import UI_OPEN_PAGE

TAB_META = 0xC187597C           # Z fc page[1] RAM metadata (scatter)
TABS = 7
TAB_ROW = 52                    # 8 x 52 = 416 px, above the help icon
CONTROL_ID = 0x14CC             # verified free ID next to Z fc's 0x14C0..0x14C6
ICON = 0x1B3
ICON_SETS = 0x10738E88          # 9 x 6 image IDs
ICON_SET_LITERALS = (0x10455FB4, 0x1045690C)
ICON_SET_COUNT = 9
ICON_SET = ICON_SET_COUNT
FIRST_IMAGE = images.FIRST_IMAGE
STATES = 5
STRIP_IMAGE = FIRST_IMAGE + STATES
STRIPS = 0x10738E48             # 8 x (strip, separator) image IDs
STRIP_LITERAL = 0x10455148
SETUP_TAB = 4
TEMPLATE_TAB = SETUP_TAB
PAGE_TABLE_LITERAL = 0x10420870
STORE_SITE = 0x104207BA         # movw r0,#0x3d07; bl 0x1045d970; movs r1,#0x12 (10 B)
STORE_STOCK = bytes.fromhex('43f607503df0d7f81221')
STORE_RESUME = 0x104207C4
PROPERTY_SET = 0x1045D970
PROPERTY_GET = 0x1045D964
RESTORE_SITE = 0x104208A0      # movw r0,#0x3d07; bl property_get
RESTORE_STOCK = bytes.fromhex('43f607503df05ef8')
RESTORE_RESUME = 0x104208A8
RESTORE_DONE = 0x1042090E      # pop {r4,pc} in the native menu restore routine
OPEN_END_SITE = 0x103C6AFE    # bl 0x10422B5C; bl 0x1045C0EA; cbz r5,0x103C6B12
OPEN_END_STOCK = bytes.fromhex('5cf02df895f0f2fa25b1')
OPEN_END_RESUME = 0x103C6B08
OPEN_END_SKIP = 0x103C6B12
CURRENT_PAGE = 0x104584D2


def icon_files():
    root = files('zfc_extensions.platform')
    return [root.joinpath(f'menu_tab_icon_{n}.png').read_bytes() for n in range(STATES)]


def strip_file():
    return files('zfc_extensions.platform').joinpath('menu_tab_strip.png').read_bytes()


def add_icon(plan):
    im = plan.image
    if any(im.words(literal, 1)[0] != ICON_SETS for literal in ICON_SET_LITERALS):
        raise ValueError('Unexpected stock Z fc tab icon set literal')
    if images.register(plan, [(data, images.PALETTE) for data in icon_files() + [strip_file()]]) != FIRST_IMAGE:
        raise ValueError('The menu tab icon must be the first registered image')
    ids = [FIRST_IMAGE + n for n in range(STATES)] + [FIRST_IMAGE + STATES - 1]
    new_sets = plan.alloc(im.read(ICON_SETS, ICON_SET_COUNT * 24) + struct.pack('<6I', *ids))
    for literal in ICON_SET_LITERALS:
        plan.edit(literal, struct.pack('<I', new_sets), 'Menu tab: icon sets with extension tab icon',
                  struct.pack('<I', ICON_SETS))
    if im.words(STRIP_LITERAL, 1)[0] != STRIPS:
        raise ValueError('Unexpected stock Z fc tab strip literal')
    strips = bytearray(im.read(STRIPS, 8 * 8))
    struct.pack_into('<I', strips, TABS * 8, STRIP_IMAGE)
    new_strips = plan.alloc(bytes(strips))
    plan.edit(STRIP_LITERAL, struct.pack('<I', new_strips), 'Menu tab: teal strip beside tab bar',
              struct.pack('<I', STRIPS))
    return ICON_SET, dict(
        strips=hex(new_strips), strip_image=hex(STRIP_IMAGE), first_image=hex(FIRST_IMAGE),
        icon_sets=hex(new_sets), icon_set=ICON_SET,
    )


def add(plan, functions, resume_offset):
    im = plan.image
    flags, geometry, layout, controls, dispatch, rows, extra = im.words(TAB_META, 7)
    if rows != (TABS << 16) | TABS:
        raise ValueError('Unexpected stock Z fc tab bar row count')
    if im.read(STORE_SITE, len(STORE_STOCK)) != STORE_STOCK:
        raise ValueError('Unexpected stock Z fc last-tab store')
    icon_set, icon_report = add_icon(plan)
    stock_controls = im.read(controls, TABS * 28)
    ours = bytearray(stock_controls[SETUP_TAB * 28:(SETUP_TAB + 1) * 28])
    struct.pack_into('<3I', ours, 0, ICON, 0xFFFF, 0xFFFF)
    struct.pack_into('<I', ours, 20, icon_set)
    struct.pack_into('<I', ours, 24, CONTROL_ID)
    new_controls = plan.alloc(stock_controls + bytes(ours))
    count, boxes, labels, values = im.words(geometry, 4)
    if count != TABS:
        raise ValueError('Unexpected stock Z fc tab bar geometry')
    rects = [plan.alloc(struct.pack('<32h', *[v for i in range(8) for v in
                                              (0, i * TAB_ROW, 64, (i + 1) * TAB_ROW)]))
             for _ in ('boxes', 'values')]
    label_rects = plan.alloc(struct.pack('<32h', *([-1] * 32)))
    new_geometry = plan.alloc(struct.pack('<4I', 8, rects[0], label_rects, rects[1]))

    template = im.words(dispatch + TEMPLATE_TAB * 4, 1)[0]
    template_page = struct.unpack('<8H', im.read(im.words(PAGE_TABLE_LITERAL, 1)[0], 16))[TEMPLATE_TAB]
    words, redirected = [], []
    for n in range(200):
        event, fn, predicate, destination = im.words(template + n * 16, 4)
        if destination == template_page:
            redirected.append(event)
            fn, predicate, destination = functions['open'] | 1, 0, PAGE_COUNT
        words.extend((event, fn, predicate, destination))
        if event == 0x31B:
            break
    else:
        raise ValueError('Missing tab event-map terminator')
    if sorted(redirected) != [0x256, 0x25B, 0x26F, 0x27C]:
        raise ValueError(f'Unexpected stock Z fc setup tab events: {[hex(e) for e in redirected]}')
    events = plan.alloc(struct.pack(f'<{len(words)}I', *words))
    new_dispatch = plan.alloc(struct.pack(f'<{TABS}I', *im.words(dispatch, TABS)) + struct.pack('<I', events))

    page_table = im.words(PAGE_TABLE_LITERAL, 1)[0]
    stock_pages = struct.unpack('<8H', im.read(page_table, 16))
    if stock_pages[TABS] != 0:
        raise ValueError('Unexpected stock Z fc tab page table')
    new_pages = plan.alloc(struct.pack('<8H', *stock_pages[:TABS], ROOT_PAGE))
    plan.edit(PAGE_TABLE_LITERAL, struct.pack('<I', new_pages), 'Menu tab: page table with extension tab',
              struct.pack('<I', page_table))

    for address, value in ((TAB_META + 4, new_geometry), (TAB_META + 12, new_controls),
                           (TAB_META + 16, new_dispatch), (TAB_META + 20, (8 << 16) | 8)):
        plan.edit(address, struct.pack('<I', value), 'Menu tab: eight tabs')

    memory = add_menu_memory(plan, functions, resume_offset)
    plan.features['menu_tab'] = dict(
        tab_index=TABS, root_events=[hex(e) for e in redirected], root_page=ROOT_PAGE,
        control_id=hex(CONTROL_ID), icon=hex(ICON), row_height=TAB_ROW,
        controls=hex(new_controls), geometry=hex(new_geometry), dispatch=hex(new_dispatch),
        events=hex(events), page_table=hex(new_pages), last_tab_property='0x3d07',
        **memory, **icon_report,
    )


def add_menu_memory(plan, functions, resume_offset):
    c, n = constant, invoke
    get = n(functions['get'])
    page = n(functions['getter'])
    saved = c('r1', resume_offset)
    # Keep the extension's page and cursor in RAM. The native property always receives a stock tab.
    store = f'''
        push {{r4-r6,lr}}; mov r5,r1; {get} cmp r0,#0; beq stock;
        {saved} add r4,r0,r1; movs r0,#0; str r0,[r4];
        cmp r5,#{TABS}; bne stock;
        movw r0,#{ROOT_PAGE}; str r0,[r4];
        {n(CURRENT_PAGE)} cmp r0,#0; beq root;
        mov r6,r0; ldrh r1,[r6,#2]; movw r2,#{POPUP_INDEX}; cmp r1,r2; bne check_page;
        ldr r6,[r6,#4]; cmp r6,#0; beq root; ldrh r1,[r6,#2];
        check_page: movw r2,#{ROOT_PAGE}; cmp r1,r2; blo root;
        movw r2,#{POPUP_INDEX}; cmp r1,r2; beq root;
        movs r0,#2; {page} cmp r0,r6; bne root;
        ldrh r1,[r6,#2]; str r1,[r4];
        ldrh r1,[r6,#22]; ldrh r2,[r6,#24]; strh r1,[r4,#4]; strh r2,[r4,#6]; b stock;
        root: {get} add r0,r0,#{PAGE_OFFSET};
        ldrh r1,[r0,#22]; ldrh r2,[r0,#24]; strh r1,[r4,#4]; strh r2,[r4,#6];
        stock: mov r1,r5; pop {{r4-r6,lr}};
        cmp r1,#{TABS}; blo store_native; movs r1,#{SETUP_TAB};
        store_native: movw r0,#0x3d07; {n(PROPERTY_SET)}
        movs r1,#0x12; ldr.w pc,={STORE_RESUME | 1};
    '''
    restore = f'''
        {get} cmp r0,#0; beq stock;
        {saved} add r1,r0,r1; ldr r2,[r1]; cmp r2,#0; beq stock;
        movs r3,#{TABS}; strh r3,[r4,#22]; movs r3,#0; strh r3,[r4,#24];
        movw r3,#{ROOT_PAGE}; cmp r2,r3; bne done;
        add r0,r0,#{PAGE_OFFSET}; ldrh r2,[r1,#4]; strh r2,[r0,#22];
        ldrh r2,[r1,#6]; strh r2,[r0,#24];
        done: ldr.w pc,={RESTORE_DONE | 1};
        stock: movw r0,#0x3d07; {n(PROPERTY_GET)} ldr.w pc,={RESTORE_RESUME | 1};
    '''
    reopen = f'''
        {n(0x10422B5C)} {n(0x1045C0EA)}
        push {{r0-r5,r12,lr}};
        ldr r0,[sp,#36]; ldrh r1,[r0,#22]; cmp r1,#{TABS}; bne pop_done;
        {get} cmp r0,#0; beq pop_done;
        {saved} add r4,r0,r1; ldr r5,[r4]; movw r1,#{ROOT_PAGE}; cmp r5,r1; bls pop_done;
        movs r0,#2; mov r1,r5; {page} cmp r0,#0; beq pop_done;
        ldrh r1,[r4,#4]; strh r1,[r0,#22]; ldrh r1,[r4,#6]; strh r1,[r0,#24];
        movs r0,#2; mov r1,r5; {n(UI_OPEN_PAGE)}
        pop_done: pop {{r0-r5,r12,lr}};
        cbz r5,skip; ldr.w pc,={OPEN_END_RESUME | 1};
        skip: ldr.w pc,={OPEN_END_SKIP | 1};
    '''
    report = dict(memory_offset=resume_offset)
    for name, site, expected, source, size in (
        ('store_clamp', STORE_SITE, STORE_STOCK, store, 224),
        ('restore_position', RESTORE_SITE, RESTORE_STOCK, restore, 112),
        ('reopen_page', OPEN_END_SITE, OPEN_END_STOCK, reopen, 144),
    ):
        stub = plan.alloc(bytes(size))
        plan.put(stub, assemble(source, stub, size))
        plan.edit(site, jump(site, stub, len(expected)), 'Menu tab: ' + name, expected=expected)
        report[name] = hex(stub)
    return report
