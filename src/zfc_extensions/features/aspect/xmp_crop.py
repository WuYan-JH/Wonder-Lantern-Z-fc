"""Record the selected photo aspect as an Adobe crs: crop in the NEF XMP packet on Nikon Z fc C 1.81."""
import struct

from ...assembly import constant as c, invoke as n, jump

# Z fc C 1.81 XMP crd: writer closer site (2-byte aligned -> 12B window including ldr.w r0,[r4,#0x844])
CLOSE_SITE = 0x101B806E
CLOSE_EXPECTED = '57a1384600f009f8d4f84408'
CLOSE_TEXT = 0x101B81CC  # '</rdf:Description>'
APPEND = 0x101B8088
CONTINUE = 0x101B807A
GET_SETTING = 0x1045D964
AREA_KEY = 0x403         # Z fc C 1.81 image area key (Z30 0x501)
CRS = 'http://ns.adobe.com/camera-raw-settings/1.0/'

DEFAULT_CROP = {(5600, 3728): (5568, 3712), (5600, 3144): (5568, 3128)}


def crop_box(profile):
    width, height = DEFAULT_CROP[tuple(profile['raw_plane_wh'])]
    jpeg_w, jpeg_h = profile['jpeg_wh'][0]
    left = (width - jpeg_w) / 2 / width
    top = (height - jpeg_h) / 2 / height
    return left, top, 1 - left, 1 - top


def crop_xml(profile):
    left, top, right, bottom = crop_box(profile)
    values = (('HasCrop', 'True'), ('CropTop', f'{top:.6f}'), ('CropLeft', f'{left:.6f}'),
              ('CropBottom', f'{bottom:.6f}'), ('CropRight', f'{right:.6f}'),
              ('CropAngle', '0'), ('CropConstrainToWarp', '0'))
    body = ''.join(f'<crs:{k}>{v}</crs:{k}>' for k, v in values)
    text = f'<rdf:Description rdf:about="" xmlns:crs="{CRS}">{body}</rdf:Description>'
    assert '%' not in text
    return text


def install(plan, functions, codes, sizes, profiles):
    texts = [crop_xml(p) for p in profiles]
    length = len(texts[0])
    assert all(len(t) == length for t in texts)
    pointers = [plan.alloc(t.encode('ascii') + b'\0') for t in texts]
    table = plan.alloc(struct.pack('<6I', *pointers))
    sizes['aspect_xmp_crop'] = 224
    functions['aspect_xmp_crop'] = plan.alloc(bytes(224))
    grain = n(functions['grain_crd']) if 'grain_crd' in functions else ''
    codes['aspect_xmp_crop'] = f'''{grain}mov r0,r7;{c('r1', CLOSE_TEXT)}{n(APPEND)}
        push {{r4-r7}};
        {n(functions['aspect_get'])}cmp r0,#0;beq out;ldr r5,[r0];subs r5,#1;cmp r5,#5;bhi out;
        {c('r0', AREA_KEY)}{n(GET_SETTING)}cmp r0,#2;bne out;
        ldr r0,[r7,#8];cmp r0,#0;bne out;
        ldr r0,[r7,#4];{c('r1', length + 1)}cmp r0,r1;bls out;
        {c('r1', table)}ldr r1,[r1,r5,lsl #2];mov r0,r7;{n(APPEND)}
        out:pop {{r4-r7}};ldr.w r0,[r4,#0x844];{c('r12', CONTINUE | 1)}bx r12;'''
    plan.edit(CLOSE_SITE, jump(CLOSE_SITE, functions['aspect_xmp_crop'], 12),
              'Aspect crop as Adobe crs: settings in the NEF XMP packet', bytes.fromhex(CLOSE_EXPECTED))
    return dict(version=1, site=hex(CLOSE_SITE), append=hex(APPEND),
                namespace=CRS, text_bytes=length, area_key=hex(AREA_KEY),
                crops={p['name']: [round(v, 6) for v in crop_box(p)] for p in profiles},
                camera_verified=False)
