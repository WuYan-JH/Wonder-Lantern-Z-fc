"""Soft-mask geometry and EVF + LCD GPU submit drawing hook for Nikon Z fc C 1.81.

Combines Wonder Lantern Z30's 50%-black semi-transparent soft-mask projection
and safe bounded-try-lock pixel retirement with PuzzleFF/zfc-patchkit's
real-camera-verified Z fc EVF + LCD surface discovery and video-mode auto-hide:
- LCD: 720 x 480 RGBA live-view surface at 0xD0959600, viewport (0, 0, 720, 480)
- EVF: 1024 x 768 RGBA live-view surface at 0xD045F200, viewport (0, 44, 1024, 724)
  (preserves EVF top/bottom UI bars at y=0..44 and y=724..768)
- Auto-hides when switching the Z fc Still/Movie lever to Movie mode
  (verified stock Z fc property 0xC2525C40 == 0 and VIEW_KIND in {0, 6}) or exiting live view.
"""
from ...assembly import constant as c, invoke as n
from .frame import projection_instructions

DEFAULT_ALPHA = 128  # 50% semi-transparent black (0x80000000 in RGBA)

# Real-camera-verified Nikon Z fc C 1.81 live-view RGBA surfaces
LCD_SURFACE = 0xD0959600
EVF_SURFACE = 0xD045F200
LCD_W, LCD_H = 720, 480
EVF_W, EVF_H = 1024, 768
EVF_Y0, EVF_Y1 = 44, 724  # 0x2C .. 0x2D4 (preserves EVF top/bottom UI bars)

GRID_RECORD = 0xC201A9EC
SNAPSHOT = 0xC237CEB4          # bit 0 = LCD active, bit 1 = EVF active; +8 = viewport rect (i16 x4)
SOURCE_WINDOW = 0xC237CAD2     # 0xC237CA80 + 0x52
VIEW_KIND = 0xC182CF20         # 0 or 6
OVERLAY_BUSY = (0xC2016B20, 0xC2016B14)
PHOTO_BACKEND = 0xC181B270     # 1 = LCD live view, 4 = EVF live view
VIDEO_MODE_A = 0xC2525C40      # stock Z fc 4-byte property (0x11600C5C): 0 in photo mode, non-zero in video/playback
UI_SERVICE_PHASE = 0xC18233E4  # 1 or 2 while live view is active

SUBMIT_SITE = 0x1055CF82
SUBMIT_INNER = 0x10580606
SUBMIT_CONTINUE = SUBMIT_SITE + 10
SUBMIT_EXPECTED = '70b50c46054623f03dfb'
SUBMIT_SIZE = 10

STATE_SIZE = 128
STATE_FLAGS = 0x00
STATE_IMAGE = 0x04
STATE_WIDTH = 0x08
STATE_COUNT = 0x0C
STATE_RECTS = 0x10
STATE_COLOR = 0x50
STATE_LOCK = 0x54
STATE_HEIGHT = 0x58
HISTORY_OFFSET = 16
FLAG_ACTIVE = 1

SIZES = dict(
    aspect_mask_fill=512,
    aspect_mask_submit=1408,
    aspect_mask_project=768,
    aspect_mask_photo_context=256,
    aspect_mask_erase=512,
    aspect_mask_update=512,
    aspect_mask_retire=256,
)


def source_codes(f, state_address=None, *, trial=False, geometry_table=None):
    if geometry_table is None:
        raise ValueError('Dynamic mask needs the photo geometry table')
    code = {}

    # Fill up to 4 rectangles in top-down screen coordinates on surface STATE_IMAGE
    # with width STATE_WIDTH (720 for LCD, 1024 for EVF) and height STATE_HEIGHT (480 / 768).
    code['aspect_mask_fill'] = f'''push {{r4-r11,lr}};
        mov r4,r0;mov r6,r1;
        ldr r5,[r4,#{STATE_IMAGE}];
        lsrs r0,r5,#28;cmp r0,#0xd;bne mask_done;
        ldr r9,[r4,#{STATE_WIDTH}];ldr r10,[r4,#{STATE_HEIGHT}];
        cmp r9,#720;beq dims_ok;movw r0,#1024;cmp r9,r0;bne mask_done;
        dims_ok:
        ldr r7,[r4,#{STATE_COUNT}];cmp r7,#0;beq mask_done;cmp r7,#4;bhi mask_done;
        add r8,r4,#{STATE_RECTS};
        lsl r11,r9,#2;
        mask_rect:
        ldr r0,[r8];ldr r1,[r8,#4];ldr r2,[r8,#8];ldr r3,[r8,#0xc];
        cmp r2,r9;bhi mask_next;cmp r3,r10;bhi mask_next;
        cmp r0,r2;bhs mask_next;cmp r1,r3;bhs mask_next;
        subs r2,r2,r0;
        mul r12,r1,r11;add r12,r5,r12;add r12,r12,r0,lsl #2;
        mask_row:
        cmp r1,r3;bhs mask_next;
        mov r0,r12;mov lr,r2;
        mask_col:
        str r6,[r0],#4;subs lr,#1;bne mask_col;
        add r12,r12,r11;adds r1,#1;b mask_row;
        mask_next:
        add r8,#0x10;subs r7,#1;bne mask_rect;
        mask_done:
        dsb sy;
        pop {{r4-r11,pc}};'''

    # Photo live-view context guard (supports BOTH Z fc LCD backend=1 and EVF backend=4,
    # and auto-hides in Movie mode via verified stock Z fc property 0xC2525C40 and VIEW_KIND).
    code['aspect_mask_photo_context'] = f'''
        {c('r1', UI_SERVICE_PHASE)}ldrb r0,[r1];cmp r0,#1;beq stage_ok;cmp r0,#2;bne not_photo;
        stage_ok:
        {c('r1', VIEW_KIND)}ldrb r0,[r1];cmp r0,#0;beq kind_ok;cmp r0,#6;bne not_photo;
        kind_ok:
        {c('r1', OVERLAY_BUSY[0])}ldr r0,[r1];cmp r0,#0;bne not_photo;
        {c('r1', OVERLAY_BUSY[1])}ldr r0,[r1];cmp r0,#0;bne not_photo;
        {c('r1', PHOTO_BACKEND)}ldrb r0,[r1];cmp r0,#1;beq backend_ok;cmp r0,#4;bne not_photo;
        backend_ok:
        {c('r1', SNAPSHOT)}ldr r0,[r1];tst r0,#3;beq not_photo;
        {c('r1', VIDEO_MODE_A)}ldr r0,[r1];cmp r0,#0;bne not_photo;
        movs r0,#1;bx lr;
        not_photo:movs r0,#0;bx lr;'''

    # Erase only our exact committed mask pixel word inside the last owned rectangles.
    code['aspect_mask_erase'] = f'''push {{r4-r11,lr}};mov r4,r0;
        ldr r0,[r4];cmp r0,#1;bne erase_done;
        ldr r5,[r4,#{STATE_IMAGE}];
        {c('r0', LCD_SURFACE)}cmp r5,r0;beq surf_ok;
        {c('r0', EVF_SURFACE)}cmp r5,r0;bne erase_done;
        surf_ok:
        ldr r9,[r4,#{STATE_WIDTH}];ldr r10,[r4,#{STATE_HEIGHT}];
        ldr r6,[r4,#{STATE_COLOR}];movs r0,#0;movt r0,#{DEFAULT_ALPHA << 8};cmp r6,r0;bne erase_done;
        ldr r7,[r4,#{STATE_COUNT}];cmp r7,#1;blo erase_done;cmp r7,#4;bhi erase_done;
        add r8,r4,#{STATE_RECTS};
        lsl r11,r9,#2;
        erase_rect:
        ldm r8,{{r0-r3}};
        cmp r2,r9;bhi erase_next;cmp r3,r10;bhi erase_next;
        cmp r0,r2;bhs erase_next;cmp r1,r3;bhs erase_next;
        subs r2,r2,r0;
        mul r12,r1,r11;add r12,r5,r12;add r12,r12,r0,lsl #2;
        erase_row:
        cmp r1,r3;bhs erase_next;
        mov r0,r12;mov lr,r2;
        erase_col:
        ldr r5,[r0];cmp r5,r6;bne erase_skip;movs r5,#0;str r5,[r0];
        erase_skip:adds r0,#4;subs lr,#1;bne erase_col;
        add r12,r12,r11;adds r1,#1;b erase_row;
        erase_next:
        ldr r5,[r4,#{STATE_IMAGE}];
        add r8,#16;subs r7,#1;bne erase_rect;
        erase_done:movs r0,#0;str r0,[r4];dsb sy;pop {{r4-r11,pc}};'''

    code['aspect_mask_retire'] = f'''push {{r4-r6,lr}};
        {n(f['aspect_get'])}cmp r0,#0;beq retire_done;add r4,r0,#{HISTORY_OFFSET};
        add r5,r4,#{STATE_LOCK};movs r6,#4;
        retire_claim:ldrex r1,[r5];cmp r1,#0;bne retire_busy;
        movs r1,#1;strex r0,r1,[r5];cmp r0,#0;beq retire_owned;
        subs r6,#1;bne retire_claim;clrex;b retire_done;
        retire_busy:clrex;b retire_done;
        retire_owned:dmb ish;mov r0,r4;{n(f['aspect_mask_erase'])}
        movs r0,#0;dmb ish;str r0,[r5];
        retire_done:pop {{r4-r6,pc}};'''

    code['aspect_mask_update'] = f'''push {{r4-r8,lr}};mov r4,r0;mov r5,r1;
        ldr r0,[r5];cmp r0,#1;bne update_fill;
        ldr r0,[r4,#{STATE_IMAGE}];ldr r1,[r5,#{STATE_IMAGE}];cmp r0,r1;bne update_erase;
        ldr r0,[r4,#{STATE_COUNT}];ldr r1,[r5,#{STATE_COUNT}];cmp r0,r1;bne update_erase;
        lsls r2,r0,#2;add r0,r4,#{STATE_RECTS};add r1,r5,#{STATE_RECTS};
        update_compare:ldr r3,[r0],#4;ldr r6,[r1],#4;cmp r3,r6;bne update_erase;
        subs r2,#1;bne update_compare;b update_fill;
        update_erase:mov r0,r5;{n(f['aspect_mask_erase'])}
        update_fill:mov r0,r4;movs r1,#0;movt r1,#{DEFAULT_ALPHA << 8};{n(f['aspect_mask_fill'])}
        movs r0,#0;str r0,[r5];
        ldr r6,[r4,#{STATE_IMAGE}];str r6,[r5,#{STATE_IMAGE}];
        ldr r6,[r4,#{STATE_WIDTH}];str r6,[r5,#{STATE_WIDTH}];
        ldr r6,[r4,#{STATE_HEIGHT}];str r6,[r5,#{STATE_HEIGHT}];
        ldr r7,[r4,#{STATE_COUNT}];str r7,[r5,#{STATE_COUNT}];lsls r7,r7,#2;
        add r0,r4,#{STATE_RECTS};add r1,r5,#{STATE_RECTS};
        update_copy:ldr r2,[r0],#4;str r2,[r1],#4;subs r7,#1;bne update_copy;
        movs r0,#0;movt r0,#{DEFAULT_ALPHA << 8};str r0,[r5,#{STATE_COLOR}];
        dmb ish;movs r0,#1;str r0,[r5];
        pop {{r4-r8,pc}};'''

    code['aspect_mask_project'] = f'''push {{r4-r11,lr}};sub sp,#132;
        mov r4,r0;mov r5,r1;mov r6,r2;mov r7,r3;
        {projection_instructions()}
        axes:ldr r0,[sp,#16];ldr r1,[sp,#20];ldr r2,[sp,#24];ldr r3,[sp,#28];
        adds r0,#1;bic r0,r0,#1;adds r1,#1;bic r1,r1,#1;
        bic r2,r2,#1;bic r3,r3,#1;
        ldr r5,[sp];cmp r0,r5;it lt;movlt r0,r5;
        ldr r5,[sp,#4];cmp r1,r5;it lt;movlt r1,r5;
        ldr r5,[sp,#8];cmp r2,r5;it gt;movgt r2,r5;
        ldr r5,[sp,#12];cmp r3,r5;it gt;movgt r3,r5;
        cmp r0,r2;bge bad;cmp r1,r3;bge bad;
        stm r4,{{r0-r3}};movs r0,#1;b done;
        bad:movs r0,#0;done:add sp,#132;pop {{r4-r11,pc}};'''

    # Scan the submitted GPU command batch (r0 = cmd array, r1 = count, 0x64 B/entry)
    # for a live 0xA03 surface clear matching either LCD (720x480 @ 0xD0959600) or EVF (1024x768 @ 0xD045F200).
    code['aspect_mask_submit'] = f'''push {{r0-r11,lr}};sub sp,#0x9c;
        mov r10,r0;mov r11,r1;
        {c('r1', UI_SERVICE_PHASE)}ldrb r1,[r1];cmp r1,#1;beq check_batch;
        cmp r1,#2;beq check_batch;
        {n(f['aspect_mask_retire'])}b mask_done_all;

        check_batch:
        cmp r11,#1;blo mask_done_all;cmp r11,#50;bhi mask_done_all;
        lsrs r1,r10,#28;cmp r1,#0xc;bne mask_done_all;

        scan_loop:
        ldr r0,[r10];movw r2,#0xa03;cmp r0,r2;bne scan_next;
        ldr r5,[r10,#0x14];lsrs r1,r5,#28;cmp r1,#0xc;bne scan_next;
        ldr r6,[r5,#0x88];ldr r7,[r5,#0x8c];
        cmp r6,#{LCD_W};bne check_evf;
        cmp r7,#{LCD_H};bne scan_next;
        {c('r2', LCD_SURFACE)}b verify_surf;
        check_evf:
        movw r1,#{EVF_W};cmp r6,r1;bne scan_next;
        movw r1,#{EVF_H};cmp r7,r1;bne scan_next;
        {c('r2', EVF_SURFACE)}
        verify_surf:
        ldr r0,[r5,#0xb0];cmp r0,r2;beq found_surf;
        ldr r3,[r5,#0x68];lsrs r1,r3,#28;cmp r1,#0xc;beq check_sub;cmp r1,#0xd;bne scan_next;
        check_sub:ldr r0,[r3,#0x74];cmp r0,r2;beq found_surf;
        scan_next:
        add r10,r10,#0x64;subs r11,r11,#1;bne scan_loop;
        b mask_done_all;

        found_surf:
        str r2,[sp,#{STATE_IMAGE}];str r6,[sp,#{STATE_WIDTH}];str r7,[sp,#{STATE_HEIGHT}];
        {n(f['aspect_get'])}cmp r0,#0;beq mask_done_all;
        str r0,[sp,#0x90];add r8,r0,#{HISTORY_OFFSET};str r8,[sp,#0x80];
        add r2,r8,#{STATE_LOCK};movs r3,#4;
        mask_claim:ldrex r1,[r2];cmp r1,#0;bne mask_claim_busy;
        movs r1,#1;strex r0,r1,[r2];cmp r0,#0;beq mask_claimed;
        subs r3,#1;bne mask_claim;clrex;b mask_done_all;
        mask_claim_busy:clrex;b mask_done_all;
        mask_claimed:dmb ish;

        {n(f['aspect_mask_photo_context'])}cmp r0,#1;bne mask_drop;
        ldr r0,[sp,#0x90];ldr r5,[r0];cmp r5,#1;blo mask_drop;cmp r5,#6;bhi mask_drop;

        @ Determine active viewport (0,0,720,480 for LCD; 0,44,1024,724 for EVF; or valid SNAPSHOT+8)
        ldr r6,[sp,#{STATE_WIDTH}];ldr r7,[sp,#{STATE_HEIGHT}];
        {c('r4', SNAPSHOT + 8)}ldrsh r0,[r4];ldrsh r1,[r4,#2];ldrsh r2,[r4,#4];ldrsh r3,[r4,#6];
        cmp r0,#0;blt use_default_vp;cmp r1,#0;blt use_default_vp;
        cmp r2,r6;bgt use_default_vp;cmp r3,r7;bgt use_default_vp;
        cmp r0,r2;bge use_default_vp;cmp r1,r3;bge use_default_vp;
        movw r8,#{EVF_W};cmp r6,r8;bne vp_ok;
        subs r8,r2,r0;cmp r8,#{LCD_W};bgt vp_ok;
        use_default_vp:
        movs r0,#0;movs r1,#0;mov r2,r6;mov r3,r7;
        movw r8,#{EVF_W};cmp r6,r8;bne vp_ok;
        movs r1,#{EVF_Y0};movw r3,#{EVF_Y1};
        vp_ok:
        strh r0,[sp,#0x60];strh r1,[sp,#0x62];strh r2,[sp,#0x64];strh r3,[sp,#0x66];

        add r0,sp,#0x70;add r1,sp,#0x60;
        {c('r2', geometry_table)}add r2,r2,r5,lsl #4;mov r3,r5;
        {n(f['aspect_mask_project'])}cmp r0,#0;beq mask_drop;
        {n(f['aspect_mask_photo_context'])}cmp r0,#1;bne mask_drop;

        @ Outer mask boundary: full LCD (0,0,720,480) or EVF image viewport (0,44,1024,724)
        ldrsh r4,[sp,#0x60];ldrsh r5,[sp,#0x62];ldrsh r6,[sp,#0x64];ldrsh r7,[sp,#0x66];
        add r0,sp,#0x70;ldm r0,{{r8-r11}};
        ldr r0,[sp,#{STATE_WIDTH}];movw r1,#{EVF_W};cmp r0,r1;beq evf_outer;
        @ LCD outer bounds = (0, 0, 720, 480)
        cmp r8,r4;it eq;moveq r8,#0;
        cmp r9,r5;it eq;moveq r9,#0;
        cmp r10,r6;bne lcd_x1_ok;movw r10,#{LCD_W};lcd_x1_ok:
        cmp r11,r7;bne lcd_y1_ok;movw r11,#{LCD_H};lcd_y1_ok:
        movs r4,#0;movs r5,#0;movw r6,#{LCD_W};movw r7,#{LCD_H};
        b build_rects;
        evf_outer:
        @ EVF outer bounds = viewport (preserves EVF top/bottom UI bars)
        build_rects:
        movs r0,#0;str r0,[sp,#{STATE_COUNT}];add r12,sp,#{STATE_RECTS};
        mov r0,r4;mov r1,r5;mov r2,r6;mov r3,r9;bl mask_append;
        mov r0,r4;mov r1,r11;mov r2,r6;mov r3,r7;bl mask_append;
        mov r0,r4;mov r1,r9;mov r2,r8;mov r3,r11;bl mask_append;
        mov r0,r10;mov r1,r9;mov r2,r6;mov r3,r11;bl mask_append;
        ldr r0,[sp,#{STATE_COUNT}];cmp r0,#0;beq mask_drop;
        mov r0,sp;ldr r1,[sp,#0x80];{n(f['aspect_mask_update'])}
        b mask_unlock;

        mask_append:
        cmp r0,r2;bge mask_append_done;cmp r1,r3;bge mask_append_done;
        stm r12!,{{r0-r3}};ldr r0,[sp,#{STATE_COUNT}];adds r0,#1;str r0,[sp,#{STATE_COUNT}];
        mask_append_done:bx lr;

        mask_drop:ldr r0,[sp,#0x80];{n(f['aspect_mask_erase'])}
        mask_unlock:ldr r1,[sp,#0x80];movs r0,#0;dmb ish;str r0,[r1,#{STATE_LOCK}];
        mask_done_all:add sp,#0x9c;pop {{r0-r11,lr}};
        push {{r4,r5,r6,lr}};mov r4,r1;mov r5,r0;{n(SUBMIT_INNER)}
        {c('r12', SUBMIT_CONTINUE | 1)}bx r12;'''
    return code
