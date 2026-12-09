"""Native Nikon live-view crop and black-bar framing for Photo Aspect on Nikon Z fc C 1.81."""
import struct

from ...assembly import constant as c, invoke as n, jump
from .geometry import PROFILES, dimensions

AREA_KEY = 0x403
GET = 0x1045D964
LV_INJECT_OFFSET = 12  # word in aspect_state (+12): 1 triggers one-shot LV_MSG injection

# All 5 hook sites uniquely verified byte-for-byte against Z fc C 1.81 EG:
ELBY_FILL = (0x1014449E, bytes.fromhex('2de9f05f04464ff0000b'))
LV_CROP_TBL = (0x1014371A, bytes.fromhex('30b50023138053809380'))
ELBR = (0x1020CA1C, bytes.fromhex('104a8c3252f82110'))
FIT_WRAP = (0x10189DC8, bytes.fromhex('2de9f04389b00c46'))
LV_MSG = (0x1018B88C, bytes.fromhex('2de9f04f81460079'))

# Z fc C 1.81 display-fit rectangles (+0x700 vs Z30, verified in FIT_WRAP @ 0x10189DC8):
FIT_RECTS = (0xC237CAA0, 0xC237CE24, 0xC237CAC0, 0xC237CE30)
ELBR_TABLE_BASE = 0xC18C8858 + 0x8C

SIZES = dict(
    aspect_lv_elby_orig=32,
    aspect_lv_elby=384,
    aspect_lv_crop_orig=32,
    aspect_lv_crop=256,
    aspect_lv_elbr=160,
    aspect_lv_fit_orig=32,
    aspect_lv_fit_rect=192,
    aspect_lv_fit=256,
    aspect_lv_msg=192,
)


def lv_geometries():
    """Per-profile Z fc live-view crop/warp/ELBR geometry and Q16 fit height ratio (identical 1390x928/780 readout)."""
    rows = []
    for name, (p, q) in PROFILES.items():
        jw, jh = dimensions(p, q)[0]
        narrow = p * 2 < q * 3
        if narrow:
            ih = 926
            iw = round(ih * jw / jh / 2) * 2
            w, h = iw + 2, 928
            x0 = (4 + (1390 - w) // 2) & ~1
            y0 = 2
            ix, iy = 1, 1
            if name == '4-3':
                ow, oh, ew, eh = 1536, 1152, 896, 672
            else:  # 5-4
                ow, oh, ew, eh = 1600, 1280, 800, 640
            fit_q16 = 0
        else:
            iw = 1388
            ih = round(iw * jh / jw / 2) * 2
            w, h = 1390, ih
            x0 = 4
            y0 = (2 + (928 - h) // 2) & ~1
            ix, iy = 1, 0
            ow = 1920
            oh = round(ow * jh / jw / 16) * 16
            ew = 1024
            eh = round(ew * jh / jw / 8) * 8
            fit_q16 = round(jh * 65536 / jw)
        rows.append(dict(
            name=name, w=w, h=h, x0=x0, y0=y0, iw=iw, ih=ih, ix=ix, iy=iy,
            ow=ow, oh=oh, ew=ew, eh=eh, fit_q16=fit_q16,
        ))
    return rows


def prepare_tables(plan):
    rows = lv_geometries()
    lv_table = plan.alloc(b''.join(
        struct.pack('<12H', r['w'], r['h'], r['x0'], r['y0'], r['iw'], r['ih'],
                    r['ix'], r['iy'], r['ow'], r['oh'], r['ew'], r['eh'])
        for r in rows
    ))
    fit_table = plan.alloc(struct.pack('<6H', *(r['fit_q16'] for r in rows)))
    return lv_table, fit_table, rows


def source_codes(f, lv_table, fit_table):
    call = lambda key: n(f[key])
    back = lambda addr: f'ldr.w pc,={addr | 1};'
    code = {}

    # 1. ELBY_FILL (0x1014449E): 8-byte SP aligned (push {r3-r9, lr} = 32B)
    code['aspect_lv_elby_orig'] = (
        f'push.w {{r4-r12,lr}};mov r4,r0;mov.w r11,#0;{back(ELBY_FILL[0] + 10)}'
    )
    code['aspect_lv_elby'] = f'''push {{r3-r9,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {call('aspect_lv_elby_orig')}
        {call('aspect_get')}cmp r0,#0;beq el_done;ldr r7,[r0];subs r7,#1;cmp r7,#5;bhi el_done;
        {c('r0', AREA_KEY)}{n(GET)}cmp r0,#2;bne el_done;
        lsrs r0,r4,#28;cmp r0,#0xc;blo el_done;lsrs r0,r5,#28;cmp r0,#0xc;blo el_done;
        ldrb r0,[r5,#0];cmp r0,#0;bne el_done;
        ldrb r0,[r5,#1];cmp r0,#0;bne el_done;
        ldrb.w r0,[r5,#0x4d4];cmp r0,#2;bne el_done;
        ldrh r0,[r4,#0x1e];ldrh r1,[r4,#0x20];
        movw r2,#1390;cmp r0,r2;bne el_chk2;movw r2,#780;cmp r1,r2;beq el_hit;b el_done;
        el_chk2:movw r2,#1392;cmp r0,r2;bne el_done;movw r2,#782;cmp r1,r2;bne el_done;
        el_hit:movs r0,#24;mul r7,r7,r0;{c('r8', lv_table)}add r8,r8,r7;
        ldrh r0,[r8,#0];ldrh r1,[r8,#2];
        adds r2,r0,#15;bic r2,r2,#15;strh r2,[r4,#0x1a];strh r2,[r4,#0x1c];
        strh r0,[r4,#0x1e];strh r1,[r4,#0x20];strh r0,[r4,#0x22];strh r1,[r4,#0x24];
        ldrh r3,[r8,#4];strh r3,[r4,#0x26];ldrh r3,[r8,#6];strh r3,[r4,#0x28];
        ldrh r3,[r8,#12];strh r3,[r4,#0x38];ldrh r3,[r8,#14];strh r3,[r4,#0x3a];
        ldrh r3,[r8,#8];strh r3,[r4,#0x3c];ldrh r3,[r8,#10];strh r3,[r4,#0x3e];
        ldrh r3,[r8,#16];strh r3,[r4,#0x44];ldrh r3,[r8,#18];strh r3,[r4,#0x46];
        cmp r6,#0x2b;beq el_done;
        ldr r0,[r4,#0x2c];mla r0,r2,r1,r0;adds r0,#15;bic r0,r0,#15;str r0,[r4,#0x30];
        el_done:pop {{r3-r9,pc}};'''

    # 2. LV_CROP_TBL (0x1014371A): 8-byte SP aligned (push {r4-r8, lr} = 24B)
    code['aspect_lv_crop_orig'] = (
        f'push {{r4,r5,lr}};movs r3,#0;strh r3,[r2];strh r3,[r2,#2];strh r3,[r2,#4];'
        f'{back(LV_CROP_TBL[0] + 10)}'
    )
    code['aspect_lv_crop'] = f'''push {{r4-r8,lr}};mov r4,r0;mov r5,r1;mov r6,r2;
        {call('aspect_lv_crop_orig')}
        {call('aspect_get')}cmp r0,#0;beq lc_done;ldr r7,[r0];subs r7,#1;cmp r7,#5;bhi lc_done;
        {c('r0', AREA_KEY)}{n(GET)}cmp r0,#2;bne lc_done;
        cmp r5,#0;beq lc_done;cmp r6,#0;beq lc_done;
        ldrb r0,[r4,#0];cmp r0,#0;bne lc_done;
        ldrb r0,[r4,#1];cmp r0,#0;bne lc_done;
        ldrb.w r0,[r4,#0x4d4];cmp r0,#2;bne lc_done;
        ldrh r0,[r5,#0];ldrh r1,[r5,#2];
        movw r2,#1390;cmp r0,r2;bne lc_chk2;movw r2,#780;cmp r1,r2;beq lc_hit;b lc_done;
        lc_chk2:movw r2,#1392;cmp r0,r2;bne lc_done;movw r2,#782;cmp r1,r2;bne lc_done;
        lc_hit:movs r0,#24;mul r7,r7,r0;{c('r8', lv_table)}add r8,r8,r7;
        ldrh r0,[r8,#0];ldrh r1,[r8,#2];strh r0,[r5,#0];strh r1,[r5,#2];
        ldrh r0,[r8,#4];ldrh r2,[r8,#12];add r0,r0,r2;strh r0,[r6,#0];
        ldrh r1,[r8,#6];ldrh r2,[r8,#14];add r1,r1,r2;strh r1,[r6,#2];
        ldrh r2,[r8,#8];add r0,r0,r2;strh r0,[r6,#4];
        ldrh r2,[r8,#10];add r1,r1,r2;strh r1,[r6,#6];
        lc_done:pop {{r4-r8,pc}};'''

    # 3. ELBR (0x1020CA1C): 8-byte SP aligned (push {r4, lr} = 8B)
    code['aspect_lv_elbr'] = f'''cmp r0,#2;bne eb_stock;cmp r1,#2;bne eb_stock;
        push {{r4,lr}};
        {call('aspect_get')}cmp r0,#0;beq eb_pop;ldr r4,[r0];subs r4,#1;cmp r4,#5;bhi eb_pop;
        {c('r0', AREA_KEY)}{n(GET)}cmp r0,#2;bne eb_pop;
        movs r0,#24;mul r4,r4,r0;{c('r0', lv_table + 20)}add r0,r0,r4;pop {{r4,pc}};
        eb_pop:movs r0,#2;movs r1,#2;pop {{r4,lr}};
        eb_stock:{c('r2', ELBR_TABLE_BASE)}ldr.w r1,[r2,r1,lsl #2];add.w r0,r1,r0,lsl #2;bx lr;'''

    # 4. FIT_WRAP (0x10189DC8)
    code['aspect_lv_fit_orig'] = (
        f'push.w {{r4-r9,lr}};sub sp,#0x24;mov r4,r1;{back(FIT_WRAP[0] + 8)}'
    )
    code['aspect_lv_fit_rect'] = '''push {r4-r6,lr};
        ldrsh r2,[r0,#0];ldrsh r3,[r0,#2];ldrsh r4,[r0,#4];ldrsh r5,[r0,#6];
        subs r4,r4,r2;ble fr_done;subs r5,r5,r3;ble fr_done;
        add r2,r4,r4,lsl #3;lsls r6,r5,#4;subs r2,r2,r6;
        cmp r2,#48;bgt fr_done;cmn r2,#48;blt fr_done;
        mul r2,r4,r1;lsrs r2,r2,#16;bic r2,r2,#1;
        ldrsh r5,[r0,#6];add r3,r3,r5;asrs r3,r3,#1;
        sub r3,r3,r2,lsr #1;bic r3,r3,#3;
        add r2,r3,r2;strh r3,[r0,#2];strh r2,[r0,#6];
        fr_done:pop {r4-r6,pc};'''
    adjust_rects = ''.join(f"{c('r0', addr)}mov r1,r4;{call('aspect_lv_fit_rect')}" for addr in FIT_RECTS)
    code['aspect_lv_fit'] = f'''push {{r4,lr}};
        {call('aspect_lv_fit_orig')}
        {call('aspect_get')}cmp r0,#0;beq fw_done;ldr r4,[r0];subs r4,#1;cmp r4,#5;bhi fw_done;
        {c('r0', AREA_KEY)}{n(GET)}cmp r0,#2;bne fw_done;
        {c('r0', fit_table)}ldrh r4,[r0,r4,lsl #1];cmp r4,#0;beq fw_done;
        {adjust_rects}
        fw_done:pop {{r4,pc}};'''

    # 5. LV_MSG (0x1018B88C): 8-byte SP aligned (push {r0-r4, lr} = 24B)
    code['aspect_lv_msg'] = f'''push {{r0-r4,lr}};
        {call('aspect_get')}cmp r0,#0;beq lm_done;mov r4,r0;
        ldr r0,[r4,#{LV_INJECT_OFFSET}];cmp r0,#0;beq lm_done;
        ldr r0,[sp,#0];ldrb r0,[r0,#4];cmp r0,#0;beq lm_done;
        ldr r1,[sp,#4];ldr r2,[sp,#8];add r3,r1,#0x160;cmp r2,r3;bne lm_done;
        movs r0,#0;str r0,[r4,#{LV_INJECT_OFFSET}];dmb ish;
        {c('r0', AREA_KEY)}{n(GET)}
        ldr r1,[sp,#4];movs r2,#1;str r2,[r1,#0x64];strb r0,[r1,#0x68];
        lm_done:pop {{r0-r4,lr}};
        push.w {{r4-r11,lr}};mov r9,r0;ldrb r0,[r0,#4];{back(LV_MSG[0] + 8)}'''

    return code


def install(plan, f):
    for name, (site, expected) in (
        ('aspect_lv_elby', ELBY_FILL),
        ('aspect_lv_crop', LV_CROP_TBL),
        ('aspect_lv_elbr', ELBR),
        ('aspect_lv_fit', FIT_WRAP),
        ('aspect_lv_msg', LV_MSG),
    ):
        plan.edit(site, jump(site, f[name], len(expected)), f'Photo aspect native LV: {name}', expected)
