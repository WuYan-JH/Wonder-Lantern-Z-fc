# SPDX-License-Identifier: LicenseRef-Wonder-Lantern-Community
"""Z fc C 1.81 Photo LUT directory catalogue. Only the loader task scans the card.

The stock picture control importer at 0x10213E4C enumerates a trailing-backslash
directory with attribute mask 0x27 and a Thumb callback. Its wrapper (0x10337332)
calls the same synchronous filesystem service used here. 0x10213AE4 reads the
UTF-16 name at +14 or the short name at +0, 0x101CDFBE tests attributes at
+0x20E and returns 0 to continue, 1 to stop. Never call the FS from its callback.
"""
from ...assembly import constant as c, invoke as n
from ...host.photo_lut import LUT_SLOTS

FS_ENUM = 0x102C66F8
DIRECTORY = b'A:\\ZFC\\LUT\\'
PATH_BYTES = 128
MAX_NAME = PATH_BYTES - len(DIRECTORY) - 1
# count, 1-based slot -> path, sorted candidates, filename storage.
ORDER = (LUT_SLOTS + 1) * 4
FILES = ORDER + LUT_SLOTS * 4
# Some cards expose the long name to the iterator but only accept the 8.3
# alias when opening it. Keep both paths together as the array is sorted.
# C 1.81's 0x220-byte directory record contains a u64 size at +0x218.
# Keep it with both names so sorting and assigning legacy slots preserve it.
SIZE_OFFSET = PATH_BYTES + len(DIRECTORY) + 13
RECORD_BYTES = SIZE_OFFSET + 8
CATALOG_BYTES = FILES + LUT_SLOTS * RECORD_BYTES

# Append to the LUT menu state, after the native page header copy.
SAVED_KEY = 132
SLOT_KEYS = SAVED_KEY + 4
SCAN_COUNTS = SLOT_KEYS + (LUT_SLOTS + 1) * 4  # candidates, opened, sized, read
STATE_BYTES = SCAN_COUNTS + 4


def assembly(catalog, directory, cache, entry_size, get_state):
    """Collect paths, sort independently of FAT order, reserve legacy slot numbers."""
    return f'''
        plut_discover:
        push {{r4-r10,lr}};
        {c('r4', catalog)}
        movs r0,#0;movs r1,#{LUT_SLOTS};
        dc_clear:str r0,[r4,r1,lsl #2];subs r1,#1;bpl dc_clear;
        dmb sy;
        {c('r0', directory)}movs r1,#0x27;adr.w r2,plut_visit;orr r2,r2,#1;
        {n(FS_ENUM)}
        dmb sy;ldr r5,[r4];cmp r5,#0;beq dc_out;
        addw r6,r4,#{ORDER};
        movs r7,#0;
        dc_next:addw r8,r4,#{FILES};movs r0,#{RECORD_BYTES};mla r8,r7,r0,r8;
        mov r9,r7;
        dc_shift:cmp r9,#0;beq dc_insert;
        sub r0,r9,#1;ldr r10,[r6,r0,lsl #2];movs r1,#{len(DIRECTORY)};
        dc_cmp:ldrb r2,[r8,r1];ldrb r3,[r10,r1];cmp r2,r3;blo dc_move;bhi dc_insert;
        cmp r2,#0;beq dc_insert;adds r1,#1;b dc_cmp;
        dc_move:str r10,[r6,r9,lsl #2];subs r9,#1;b dc_shift;
        dc_insert:str r8,[r6,r9,lsl #2];adds r7,#1;cmp r7,r5;blo dc_next;

        movs r7,#0;
        dc_legacy:ldr r8,[r6,r7,lsl #2];mov r0,r8;bl plut_number;
        cmp r0,#0;beq dc_skip;ldr r1,[r4,r0,lsl #2];cmp r1,#0;bne dc_skip;
        str r8,[r4,r0,lsl #2];movs r1,#0;str r1,[r6,r7,lsl #2];
        dc_skip:adds r7,#1;cmp r7,r5;blo dc_legacy;
        movs r7,#0;movs r8,#1;
        dc_fill:ldr r1,[r6,r7,lsl #2];cbz r1,dc_advance;
        dc_gap:cmp r8,#{LUT_SLOTS};bhi dc_out;ldr r2,[r4,r8,lsl #2];
        cmp r2,#0;beq dc_put;adds r8,#1;b dc_gap;
        dc_put:str r1,[r4,r8,lsl #2];adds r8,#1;
        dc_advance:adds r7,#1;cmp r7,r5;blo dc_fill;
        dc_out:dmb sy;mov r0,r5;pop {{r4-r10,pc}};

        plut_visit:
        push {{r3-r7,lr}};cmp r0,#0;beq dv_stop;
        ldrb r1,[r0,#0x20e];tst r1,#0x1e;bne dv_skip;
        {c('r4', catalog)}ldr r5,[r4];cmp r5,#{LUT_SLOTS};bhs dv_stop;
        addw r6,r4,#{FILES};movs r1,#{RECORD_BYTES};mla r6,r5,r1,r6;
        ldr r1,[r0,#0x218];str r1,[r6,#{SIZE_OFFSET}];
        ldr r1,[r0,#0x21c];str r1,[r6,#{SIZE_OFFSET + 4}];
        movs r1,#0;strb r1,[r6,#{PATH_BYTES}];
        ldrh r7,[r0,#14];cmp r7,#0;beq dv_short;
        add r7,r0,#14;bl dv_path;
        cmp r1,#0;beq dv_skip;cmp r1,#2;beq dv_short;
        ldrb r1,[r0];cmp r1,#0;beq dv_add;
        adds r6,#{PATH_BYTES};movs r7,#0;bl dv_path;
        cmp r1,#1;beq dv_add;movs r1,#0;strb r1,[r6];b dv_add;
        dv_short:movs r7,#0;bl dv_path;cmp r1,#1;bne dv_skip;
        dv_add:adds r5,#1;dmb sy;str r5,[r4];cmp r5,#{LUT_SLOTS};bhs dv_stop;
        dv_skip:movs r0,#0;pop {{r3-r7,pc}};
        dv_stop:movs r0,#1;pop {{r3-r7,pc}};

        @ r0 directory entry, r6 path destination, r7 long name or 0 for short
        @ r1 returns 0 on rejection, 1 on success, 2 to retry via short name
        dv_path:
        {c('r1', directory)}movs r2,#0;
        dv_prefix:ldrb r3,[r1,r2];strb r3,[r6,r2];adds r2,#1;cmp r2,#{len(DIRECTORY)};blo dv_prefix;
        adds r6,#{len(DIRECTORY)};movs r2,#0;
        dv_next:cmp r7,#0;beq dv_sfn;
        ldrh r3,[r7,r2,lsl #1];cmp r3,#0;beq dv_end;
        cmp r2,#{MAX_NAME};bhs dv_retry;cmp r3,#126;bhi dv_retry;b dv_valid;
        dv_sfn:cmp r2,#13;bhs dv_bad;ldrb r3,[r0,r2];cmp r3,#0;beq dv_end;
        cmp r3,#126;bhi dv_bad;
        dv_valid:cmp r3,#32;blo dv_bad;cmp r3,#47;beq dv_bad;
        cmp r3,#92;beq dv_bad;cmp r3,#58;beq dv_bad;cmp r2,#0;bne dv_ok;
        cmp r3,#46;beq dv_bad;
        dv_ok:strb r3,[r6,r2];adds r2,#1;b dv_next;
        dv_end:cmp r2,#5;blo dv_bad;movs r3,#0;strb r3,[r6,r2];
        subs r2,#4;add r1,r6,r2;
        ldrb r3,[r1];cmp r3,#46;bne dv_bad;
        ldrb r3,[r1,#1];orr r3,#32;cmp r3,#121;bne dv_bad;
        ldrb r3,[r1,#2];orr r3,#32;cmp r3,#102;bne dv_bad;
        ldrb r3,[r1,#3];cmp r3,#52;bne dv_bad;
        movs r1,#1;b dv_ret;
        dv_retry:movs r1,#2;b dv_ret;
        dv_bad:movs r1,#0;
        dv_ret:subs r6,#{len(DIRECTORY)};bx lr;

        plut_number:
        add r1,r0,#{len(DIRECTORY)};movs r0,#0;
        ldrb r2,[r1];orr r2,#32;cmp r2,#108;bne dn_ret;
        ldrb r2,[r1,#1];orr r2,#32;cmp r2,#117;bne dn_ret;
        ldrb r2,[r1,#2];orr r2,#32;cmp r2,#116;bne dn_ret;
        ldrb r2,[r1,#3];subs r2,#48;cmp r2,#9;bhi dn_ret;
        ldrb r3,[r1,#4];cmp r3,#46;beq dn_one;
        subs r3,#48;cmp r3,#9;bhi dn_ret;
        movs r0,#10;mla r2,r2,r0,r3;movs r0,#0;
        cmp r2,#{LUT_SLOTS};bhi dn_ret;adds r1,#1;
        dn_one:ldrb r3,[r1,#8];cmp r3,#0;bne dn_ret;mov r0,r2;
        dn_ret:bx lr;

        plut_reconcile:
        push {{r4-r10,lr}};mov r8,r0;
        {n(get_state)}cmp r0,#0;beq dr_out;mov r4,r0;
        str r8,[r4,#{SCAN_COUNTS}];
        ldr r5,[r4];ldr r6,[r4,#{SAVED_KEY}];movs r7,#0;movs r8,#1;
        {c('r9', catalog)}{c('r10', cache + 4)}
        dr_next:ldr r0,[r10];tst r0,#1;beq dr_skip;
        ldr r0,[r9,r8,lsl #2];cmp r0,#0;beq dr_legacy;
        bl plut_number;cmp r0,r8;beq dr_legacy;
        ldr r1,[r9,r8,lsl #2];{c('r0', 0x811c9dc5)}{c('r3', 0x1000193)}
        dr_hash:ldrb r2,[r1],#1;cbz r2,dr_match;eors r0,r2;mul r0,r0,r3;b dr_hash;
        dr_match:lsrs r0,#1;it eq;moveq r0,#1;
        cmp r0,r6;bne dr_save;mov r7,r8;b dr_save;
        dr_legacy:movs r0,#0;cmp r6,#0;bne dr_save;cmp r5,r8;it eq;moveq r7,r8;
        dr_save:add r1,r4,#{SLOT_KEYS};str r0,[r1,r8,lsl #2];
        dr_skip:addw r10,r10,#{entry_size};adds r8,#1;cmp r8,#{LUT_SLOTS};bls dr_next;
        str r7,[r4];dmb sy;
        dr_out:pop {{r4-r10,pc}};
    '''
