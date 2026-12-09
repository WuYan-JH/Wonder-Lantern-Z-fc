"""Append '+WL2.5' suffix to C firmware version on Nikon Z fc Setup -> Firmware version.

Z fc C 1.81 (0x104D0262, halfword-aligned, 10-byte window):
  0x104D0262: f8b5   push {r3-r7, lr}
  0x104D0264: 0d00   movs r5, r1
  0x104D0266: 1446   mov  r4, r2
  0x104D0268: 0746   mov  r7, r0
  0x104D026A: 28d0   beq  0x104d02be
  0x104D026C: ...    resume
"""
from ...assembly import assemble, constant as c, jump
from . import loader as card_loader

SUFFIX = f'+WL{card_loader.VERSION}'.encode('ascii')
SIZES = dict(orig=32, hook=128)


def add(plan):
    anc = plan.profile.exports['fw.version_setter']
    site, expected = anc.address, anc.stock
    resume = plan.profile.exports['fw.version_resume']
    null_exit = plan.profile.exports['fw.version_null']
    if plan.image.read(site, len(expected)) != expected:
        raise ValueError('Unexpected stock bytes at Z fc firmware version value setter')
    suffix_addr = plan.alloc(SUFFIX + b'\0')
    f = {name: plan.alloc(bytes(size)) for name, size in SIZES.items()}
    # Replay displaced 10 bytes cleanly, branching to null_exit if r1 == 0 (Z flag from movs r5, r1).
    plan.put(f['orig'], assemble(f'''
        push {{r3-r7,lr}}; mov r4,r2; mov r7,r0; movs r5,r1; beq is_null;
        ldr.w pc,={resume};
        is_null: ldr.w pc,={null_exit};
    ''', f['orig'], SIZES['orig']))
    plan.put(f['hook'], assemble(f'''
        cmp r1,#0; beq pass;
        ldrh r3,[r2]; cmp r3,#1; bne pass;
        push {{r4-r7,lr}}; sub sp,#36; mov r4,r0; mov r5,r1; mov r6,r2;
        mov r7,sp; movs r3,#16;
        cp_v: ldrb r0,[r4],#1; cbz r0,add_s; strb r0,[r7],#1; subs r3,#1; bne cp_v;
        add_s: {c('r4', suffix_addr)}
        cp_s: ldrb r0,[r4],#1; strb r0,[r7],#1; cmp r0,#0; bne cp_s;
        mov r0,sp; mov r1,r5; mov r2,r6; {c('r12', f['orig'] | 1)} blx r12;
        add sp,#36; pop {{r4-r7,pc}};
        pass: {c('r12', f['orig'] | 1)} bx r12;
    ''', f['hook'], SIZES['hook']))
    plan.edit(site, jump(site, f['hook'], len(expected)), 'firmware version suffix', expected=expected)
    plan.features['firmware_banner'] = dict(
        site=hex(site),
        suffix=SUFFIX.decode('ascii'),
        display=f'1.81{SUFFIX.decode("ascii")}',
        functions={k: hex(v) for k, v in f.items()},
    )
    return f
