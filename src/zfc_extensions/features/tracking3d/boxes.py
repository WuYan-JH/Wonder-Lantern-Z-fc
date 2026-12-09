"""3D tracking: boxes on every detected eye / face in the tracking mode (screen 1)
on Nikon Z fc C 1.81.

Ported from Wonder Lantern Z30 with Z fc C 1.81 addresses verified by Capstone
disassembly against unpacked/zfc_eg.bin.
"""
from ...assembly import constant as c, invoke as n

RENDER_SITE = 0x1046F50C
RENDER_EXPECTED = 'bdf912000090bdf91030'   # ldrsh.w r0,[sp,#0x12]; str r0,[sp]; ldrsh.w r3,[sp,#0x10]
RENDER_SIZE = 10
RENDER_CONTINUE = RENDER_SITE + RENDER_SIZE

VG_GETI, VG_SETI, VG_GETIV, VG_SETIV = 0x10509914, 0x1050989E, 0x10509968, 0x105098DA
VG_BLEND_MODE, VG_SCISSORING, VG_SCISSOR_RECTS, VG_BLEND_SRC = 0x1104, 0x1131, 0x1106, 0x2000
CLIP_RESET = 0x1046DEC6
FILL = 0x1046E370

UI_SERVICE_PHASE = 0xC18233E4
SUBJECT_COUNT = 0xC2597990 + 0x38
SUBJECT_ENTRIES = 0xC2597990 + 0x3C
ENTRY_BYTES = 0x40
MAX_BOXES = 8
BOX_SHOWN = 0xC237FD84
TRACKING = 0xC237FD88
GREY = 0xA0A0A0E0            # RGBA
WHITE = 0xFFFFFFE0
THICK = 2
MIN_SIZE = 8
STOCK_FRAME = 0xC237CEB4 + 0xC0   # stock selected frame (x0 y0 x1 y1 int16, tracking units)
FRAME_OFFSET, FRAME_TO_LIST = 140, 19
EYE_RADIUS = 15
X_MUL, X_ADD = 447, 15
Y_MUL, Y_ADD = 413, 33
FACE_HALF_MUL, FACE_HALF_ADD = 182, 9
EYE_HALF = 8
HIST = 24
STATE_BYTES = 8 + 8 + 8 * MAX_BOXES
SIZE = 1024
HOOK_SIZE = 64
SHAPE, TARGET_X, TARGET_Y, TARGET_ON, CLIP, SAVED, NEED, FRAME = 0, 28, 32, 36, 40, 56, 72, 76
VG_MATRIX_MODE, VG_IMAGE_MODE, VG_VENDOR_C1A0 = 0x1100, 0x1105, 0xC1A0
VG_GET_PAINT, VG_SET_PAINT, VG_FILL_PATH = 0x1050A21A, 0x1050A1FE, 2


def source(f):
    """trk3d_boxes(): called from the renderer hook; preserves r4-r11."""
    p_get = f.get('portrait_get')
    bypass_on = f'{n(p_get)}cbz r0,tb_byp_on;movs r1,#1;str r1,[r0,#12];tb_byp_on:' if p_get else ''
    bypass_off = f'{n(p_get)}cbz r0,tb_byp_off;movs r1,#0;str r1,[r0,#12];tb_byp_off:' if p_get else ''
    return f'''push {{r4-r11,lr}};sub sp,#{FRAME};mov r11,sp;
        {n(f['trk3d_get'])}cmp r0,#0;beq out;mov r4,r0;
        {c('r1', UI_SERVICE_PHASE)}ldrb r1,[r1];cmp r1,#1;beq phase_ok;cmp r1,#2;beq phase_ok;
        movs r0,#0;str r0,[r4,#{HIST}];str r0,[r4,#{HIST + 4}];b out;
        phase_ok:
        movs r6,#0;
        ldr r0,[r4];cmp r0,#1;bne need_done;
        {c('r1', BOX_SHOWN)}ldr r1,[r1];cmp r1,#1;bne need_done;
        {c('r1', TRACKING)}ldr r1,[r1];cmp r1,#0;bne need_done;
        {c('r0', SUBJECT_COUNT)}ldr r6,[r0];cmp r6,#{MAX_BOXES};it hi;movhi r6,#{MAX_BOXES};
        need_done:str r6,[sp,#{NEED}];
        cmp r6,#0;bne go;ldr r0,[r4,#{HIST}];cmp r0,#0;beq out;
        go:
        ldr r0,[r4,#16];adds r0,#1;str r0,[r4,#16];
        movs r0,#0;str r0,[sp,#{TARGET_ON}];
        {c('r0', STOCK_FRAME)}ldrsh r1,[r0];ldrsh r2,[r0,#4];cmp r2,r1;ble no_target;
        add r1,r1,r2;asrs r1,r1,#1;subs r1,#{FRAME_OFFSET};movs r12,#{FRAME_TO_LIST};mul r1,r1,r12;asrs r1,r1,#8;
        str r1,[sp,#{TARGET_X}];
        ldrsh r1,[r0,#2];ldrsh r2,[r0,#6];add r1,r1,r2;asrs r1,r1,#1;subs r1,#{FRAME_OFFSET};mul r1,r1,r12;asrs r1,r1,#8;
        str r1,[sp,#{TARGET_Y}];movs r1,#1;str r1,[sp,#{TARGET_ON}];
        no_target:
        {c('r0', VG_BLEND_MODE)}{n(VG_GETI)}mov r9,r0;
        {c('r0', VG_SCISSORING)}{n(VG_GETI)}mov r10,r0;
        {c('r0', VG_SCISSOR_RECTS)}movs r1,#4;add r2,sp,#{CLIP};{n(VG_GETIV)}
        {c('r0', VG_MATRIX_MODE)}{n(VG_GETI)}str r0,[sp,#{SAVED}];
        {c('r0', VG_IMAGE_MODE)}{n(VG_GETI)}str r0,[sp,#{SAVED + 4}];
        {c('r0', VG_VENDOR_C1A0)}{n(VG_GETI)}str r0,[sp,#{SAVED + 8}];
        movs r0,#{VG_FILL_PATH};{n(VG_GET_PAINT)}str r0,[sp,#{SAVED + 12}];
        movs r0,#0;{n(CLIP_RESET)}
        {c('r0', VG_BLEND_MODE)}{c('r1', VG_BLEND_SRC)}{n(VG_SETI)}
        {bypass_on}
        ldr r0,[r4,#{HIST}];cmp r0,#0;beq forget;
        add r5,r4,#{HIST + 8};ldr r6,[r4,#{HIST + 4}];cmp r6,#{MAX_BOXES};bhi forget;movs r8,#0;
        erase_loop:cmp r6,#0;beq forget;
        ldrsh r0,[r5];ldrsh r1,[r5,#2];ldrsh r2,[r5,#4];ldrsh r3,[r5,#6];bl outline;
        add r5,#8;subs r6,#1;b erase_loop;
        forget:movs r0,#0;str r0,[r4,#{HIST}];str r0,[r4,#{HIST + 4}];
        erased:
        ldr r6,[sp,#{NEED}];cmp r6,#0;beq restore;
        {c('r5', SUBJECT_ENTRIES)}
        box_loop:
        {c('r8', GREY)}ldr r0,[sp,#{TARGET_ON}];cmp r0,#0;beq colour_ok;
        ldrsh r0,[r5,#0x3a];cmp r0,#0;ble colour_ok;
        ldrsh r0,[r5,#0x36];ldr r1,[sp,#{TARGET_X}];subs r0,r0,r1;it lt;rsblt r0,r0,#0;cmp r0,#{EYE_RADIUS};bgt colour_ok;
        ldrsh r0,[r5,#0x38];ldr r1,[sp,#{TARGET_Y}];subs r0,r0,r1;it lt;rsblt r0,r0,#0;cmp r0,#{EYE_RADIUS};bgt colour_ok;
        {c('r8', WHITE)}
        colour_ok:
        ldrsh r0,[r5,#0x3a];cmp r0,#0;ble face_src;
        add r7,r5,#0x36;movs r3,#{EYE_HALF};b src_ok;
        face_src:add r7,r5,#6;ldrsh r0,[r7,#4];movs r3,#{FACE_HALF_MUL};mul r3,r0,r3;asrs r3,r3,#8;adds r3,#{FACE_HALF_ADD};
        src_ok:
        ldrsh r0,[r7];movw r12,#{X_MUL};mul r0,r0,r12;asrs r0,r0,#8;adds r0,#{X_ADD};
        subs r1,r0,r3;add r2,r0,r3;
        ldrsh r0,[r7,#2];movw r12,#{Y_MUL};mul r0,r0,r12;asrs r0,r0,#8;adds r0,#{Y_ADD};
        sub r12,r0,r3;add r3,r0,r3;mov r0,r1;mov r1,r12;
        cmp r0,#0;it lt;movlt r0,#0;cmp r1,#0;it lt;movlt r1,#0;
        cmp r2,#720;ble tb_x1_ok;movw r2,#720;tb_x1_ok:
        cmp r3,#480;ble tb_y1_ok;movw r3,#480;tb_y1_ok:
        sub r12,r2,r0;cmp r12,#{MIN_SIZE};blt box_next;
        sub r12,r3,r1;cmp r12,#{MIN_SIZE};blt box_next;
        ldr r12,[r4,#{HIST + 4}];cmp r12,#{MAX_BOXES};bhs box_next;
        bl outline;
        ldr r12,[r4,#{HIST + 4}];add r7,r4,#{HIST + 8};add r7,r7,r12,lsl #3;
        strh r0,[r7];strh r1,[r7,#2];strh r2,[r7,#4];strh r3,[r7,#6];
        adds r12,#1;str r12,[r4,#{HIST + 4}];movs r12,#1;str r12,[r4,#{HIST}];
        ldr r0,[r4,#20];adds r0,#1;str r0,[r4,#20];
        box_next:add r5,#{ENTRY_BYTES};subs r6,#1;bne box_loop;
        restore:
        {bypass_off}
        ldr r0,[sp,#{SAVED + 12}];movs r1,#{VG_FILL_PATH};{n(VG_SET_PAINT)}
        {c('r0', VG_VENDOR_C1A0)}ldr r1,[sp,#{SAVED + 8}];{n(VG_SETI)}
        {c('r0', VG_IMAGE_MODE)}ldr r1,[sp,#{SAVED + 4}];{n(VG_SETI)}
        {c('r0', VG_MATRIX_MODE)}ldr r1,[sp,#{SAVED}];{n(VG_SETI)}
        {c('r0', VG_BLEND_MODE)}mov r1,r9;{n(VG_SETI)}
        {c('r0', VG_SCISSOR_RECTS)}movs r1,#4;add r2,sp,#{CLIP};{n(VG_SETIV)}
        {c('r0', VG_SCISSORING)}mov r1,r10;{n(VG_SETI)}
        out:add sp,#{FRAME};pop {{r4-r11,pc}};

        outline:push {{r0-r4,lr}};
        ldr r0,[sp];ldr r1,[sp,#4];ldr r2,[sp,#8];adds r3,r1,#{THICK};bl bar;
        ldr r0,[sp];ldr r3,[sp,#12];subs r1,r3,#{THICK};ldr r2,[sp,#8];bl bar;
        ldr r0,[sp];ldr r1,[sp,#4];adds r1,#{THICK};ldr r3,[sp,#12];subs r3,#{THICK};adds r2,r0,#{THICK};bl bar;
        ldr r2,[sp,#8];subs r0,r2,#{THICK};ldr r1,[sp,#4];adds r1,#{THICK};ldr r3,[sp,#12];subs r3,#{THICK};bl bar;
        pop {{r0-r4,pc}};

        bar:push {{r4,lr}};
        cmp r0,r2;bge bar_done;cmp r1,r3;bge bar_done;
        str r0,[r11,#0];movw r4,#480;sub r4,r4,r3;str r4,[r11,#4];
        sub r4,r2,r0;str r4,[r11,#8];sub r4,r3,r1;str r4,[r11,#12];
        str r8,[r11,#16];movs r4,#0;str r4,[r11,#20];str r4,[r11,#24];
        mov r0,r11;{n(FILL)}
        bar_done:pop {{r4,pc}};'''


def hook(f):
    """Renderer hook at RENDER_SITE: draw, then the displaced stock instructions."""
    return f'''push {{r0-r12,lr}};{n(f['trk3d_boxes'])}pop {{r0-r12,lr}};
        ldrsh r0,[sp,#0x12];str r0,[sp];ldrsh r3,[sp,#0x10];
        {c('r12', RENDER_CONTINUE | 1)}bx r12;'''
