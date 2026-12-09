"""Film grain on in-camera JPEG luma + Lightroom NEF XMP crd: grain on Nikon Z fc C 1.81."""
from ...assembly import assemble, constant as c, invoke as n, jump
from ...host import film_grain as host
from . import date_stamp
from .film_grain_payload import CODE, SHA256, SIZE
from .film_grain_ui import CRD_LEFT, CRD_SKIPPED, CRD_WRITTEN, NEF_FIELD, STRENGTH_FIELD

HOOK_BYTES = 128
GATE_BYTES = 256
# Verified Z fc C 1.81 XMP crd: closer (2-mod-4 -> 12B window including ldr.w r0,[r4,#0x844])
CRD_SITE = 0x101B806E
CRD_EXPECTED = bytes.fromhex('57a1384600f009f8d4f84408')
CRD_RESUME = CRD_SITE + len(CRD_EXPECTED)  # 0x101B807A
CRD_CLOSE = 0x101B81CC                     # '</rdf:Description>\0'
CRD_APPEND = 0x101B8088
CRD_ELEMENT = 0x101B809A
CRD_ROOM = 160
CRD_HOOK_BYTES = 256
CRD_GATE_BYTES = 64
GRAIN_SIZE = (40, 33)                      # FUJI400, HP5
GRAIN_FREQUENCY = 65


def lightroom_grain(style, strength):
    if style not in (host.STYLE_FUJI400, host.STYLE_HP5) or not 1 <= strength <= host.STRENGTHS:
        raise ValueError('No Lightroom grain for this setting')
    amount = 8 * (strength + 1) if style == host.STYLE_FUJI400 else (28 * (strength + 1) + 1) // 3
    return amount, GRAIN_SIZE[style - 1], GRAIN_FREQUENCY


def _hook(get, state_offset, data, code):
    return (f'push {{r4-r7,lr}};sub sp,#20;mov r4,r0;mov r5,r1;mov r6,r2;'
            f'{n(get)}cmp r0,#0;beq out;'
            + c('r1', state_offset) + 'add r7,r0,r1;ldr r0,[r7];cmp r0,#0;beq out;'
            'str r4,[sp];str r5,[sp,#4];str r6,[sp,#8];str r7,[sp,#12];'
            + c('r0', data) + 'str r0,[sp,#16];mov r0,sp;'
            + c('r12', code | 1) + 'blx r12;'
            'out:add sp,#20;pop {r4-r7,pc};')


def gate_call(hook):
    return f'ldr r0,[sp];mov r1,r4;mov r2,r5;{n(hook)}'


def _gate(hooks):
    sites = ''.join(c('r1', site + 5) + 'cmp r5,r1;beq gate_hit;' for site in date_stamp.CALL_SITES)
    calls = ''.join(gate_call(h) for h in hooks)
    return (f'push {{r0-r3,r5,lr}};mov r5,lr;{sites}b gate_out;'
            f'gate_hit:{calls}'
            f'gate_out:pop {{r0-r3,r5,lr}};push.w {{r4-r8,lr}};movs r6,#1;mov r5,r0;movs r1,#0;'
            f'.balign 4;ldr.w pc,[pc,#0];.word {date_stamp.RESUME | 1};')


def _crd_hook(get, state_offset, amounts, names, fmt):
    def put(name, value):
        return f'mov r0,r5;{c("r1", names[name])}{c("r2", fmt)}{value}{n(CRD_ELEMENT)}'
    return (f'push {{r3-r7,lr}};mov r5,r7;'
            f'{n(get)}cmp r0,#0;beq out;' + c('r1', state_offset) + 'add r6,r0,r1;'
            'ldr r4,[r6];subs r4,#1;cmp r4,#1;bhi out;'
            f'ldr r0,[r6,#{NEF_FIELD}];cmp r0,#0;beq out;'
            f'ldr r2,[r6,#{STRENGTH_FIELD}];cmp r2,#{host.STRENGTHS - 1};bhi out;'
            f'movs r3,#{host.STRENGTHS};mla r2,r4,r3,r2;' + c('r3', amounts) + 'ldrb r7,[r3,r2];'
            'ldr r0,[r5,#8];cmp r0,#0;bne skipped;'
            f'ldr r0,[r5,#4];str r0,[r6,#{CRD_LEFT}];cmp r0,#{CRD_ROOM};blo skipped;'
            + put('amount', 'mov r3,r7;')
            + put('size', f'movs r3,#{GRAIN_SIZE[0]};cmp r4,#0;it ne;movne r3,#{GRAIN_SIZE[1]};')
            + put('frequency', f'movs r3,#{GRAIN_FREQUENCY};')
            + f'ldr r0,[r6,#{CRD_WRITTEN}];adds r0,#1;str r0,[r6,#{CRD_WRITTEN}];b out;'
            f'skipped:ldr r0,[r6,#{CRD_SKIPPED}];adds r0,#1;str r0,[r6,#{CRD_SKIPPED}];'
            'out:pop {r3-r7,pc};')


def _crd_gate(hook):
    """Replaces 12 bytes at 0x101B806E (including ldr.w r0,[r4,#0x844]): hook, closer, reload r0, resume."""
    return (f'{n(hook)}mov r0,r7;{c("r1", CRD_CLOSE)}{n(CRD_APPEND)}'
            f'ldr.w r0,[r4,#0x844];{c("r12", CRD_RESUME | 1)}bx r12;')


def add_crd(plan, control, get):
    image = plan.image
    if image.read(CRD_SITE, len(CRD_EXPECTED)) != CRD_EXPECTED:
        raise ValueError('Unexpected stock Z fc NEF crd block end')
    if image.read(CRD_CLOSE, 19) != b'</rdf:Description>\0':
        raise ValueError('Unexpected Z fc crd closing string')
    if (image.read(CRD_ELEMENT, 4) != bytes.fromhex('0fb40a46')
            or image.read(CRD_APPEND, 4) != bytes.fromhex('0fb410b5')):
        raise ValueError('Unexpected Z fc crd writer functions')
    amounts = plan.alloc(bytes(lightroom_grain(style, strength)[0]
                               for style in (host.STYLE_FUJI400, host.STYLE_HP5)
                               for strength in host.STRENGTH_ORDER))
    names = {key: plan.alloc(text.encode('ascii') + b'\0') for key, text in
             (('amount', 'GrainAmount'), ('size', 'GrainSize'), ('frequency', 'GrainFrequency'))}
    fmt = plan.alloc(b'%u\0')
    shared = plan.features['menu_framework']['functions'].get('grain_crd')
    hook = int(shared, 16) & ~1 if shared else plan.alloc(bytes(CRD_HOOK_BYTES))
    plan.put(hook, assemble(_crd_hook(get, control['state_offset'], amounts, names, fmt), hook, CRD_HOOK_BYTES))
    if shared:
        gate = 'shared with aspect-profiles (grain first, then the closer and the crs: crop)'
    else:
        entry = plan.alloc(bytes(CRD_GATE_BYTES))
        plan.put(entry, assemble(_crd_gate(hook), entry, CRD_GATE_BYTES))
        plan.edit(CRD_SITE, jump(CRD_SITE, entry, len(CRD_EXPECTED)),
                  'Film grain: Lightroom grain in the NEF crd block', CRD_EXPECTED)
        gate = hex(entry | 1)
    return dict(
        site=hex(CRD_SITE), expected=CRD_EXPECTED.hex(), resume=hex(CRD_RESUME | 1),
        gate=gate, hook=hex(hook | 1), element_writer=hex(CRD_ELEMENT | 1),
        append=hex(CRD_APPEND | 1), room=CRD_ROOM, amounts=hex(amounts),
        record=dict(written=control['crd_record_offset'], skipped=control['crd_record_offset'] + 4,
                    bytes_left=control['crd_record_offset'] + 8),
        camera_verified=False,
    )


def add(plan, stamp=False):
    if len(CODE) != SIZE:
        raise ValueError('film grain payload is truncated')
    control = plan.features['film_grain_control']
    get = int(plan.features['menu_framework']['functions']['get'], 16)
    for site in date_stamp.CALL_SITES:
        if plan.image.read(site, 4) != date_stamp._thumb_bl(site, date_stamp.ENCODE_GATEWAY):
            raise ValueError(f'Unexpected stock Z fc encode call at {site:#x}')
    data = plan.alloc(host.data_blob())
    code = plan.alloc(CODE)
    hook = plan.alloc(bytes(HOOK_BYTES))
    plan.put(hook, assemble(_hook(get, control['state_offset'], data, code), hook, HOOK_BYTES))
    report = dict(
        hook=hex(hook | 1), payload=hex(code | 1), payload_bytes=SIZE, payload_sha256=SHA256,
        data=hex(data), data_bytes=host.DATA_BYTES, styles=list(host.STYLES[1:]),
        strengths=host.STRENGTHS, call_sites=[hex(site) for site in date_stamp.CALL_SITES],
        camera_verified=False,
    )
    plan.jpeg_encode_hooks = list(getattr(plan, 'jpeg_encode_hooks', ())) + [hook]
    if stamp:
        report['gate'] = 'shared with date-stamp (grain first)'
    else:
        entry = plan.alloc(bytes(GATE_BYTES))
        plan.put(entry, assemble(_gate(plan.jpeg_encode_hooks), entry, GATE_BYTES))
        address, expected, _ = date_stamp.GATE
        plan.edit(address, jump(address, entry, len(expected)),
                  'Film grain gate at the stock Z fc JPEG encode gateway', expected)
        report.update(gate=hex(address), gate_entry=hex(entry | 1), resume=hex(date_stamp.RESUME | 1))
    report['nef_crd'] = add_crd(plan, control, get)
    plan.features['film_grain'] = report
    return report
