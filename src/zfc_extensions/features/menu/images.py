"""Custom PNG icons served as new image IDs after Z fc C 1.81's 5,774 stock images."""
import struct

from ...assembly import assemble, jump

RESOURCES = 0xC18101BC          # Z fc image resource globals; +0x28 = image table
IMAGE_LOOKUP = 0x104B64B6       # sole reader of the image table (halfword-aligned, 10 B jump)
IMAGE_CLAMP = 0x104B63EC        # stock ID clamp
IMAGE_TABLE = 0x10F71FB0        # 5,774 x 20-byte PNG entries (0..0x168D)
FIRST_IMAGE = 0x168E            # first custom ID after stock images
PNG_SIGNATURE = bytes.fromhex('89504e470d0a1a0a')
PALETTE, MASK = b'\0\0\0\0', bytes.fromhex('00010000')


def register(plan, images):
    registered = plan.__dict__.setdefault('extra_images', [])
    for data, kind in images:
        if data[:8] != PNG_SIGNATURE or kind not in (PALETTE, MASK):
            raise ValueError('Images must be PNGs with a known format')
    first = FIRST_IMAGE + len(registered)
    registered.extend(images)
    return first


def install(plan):
    images = getattr(plan, 'extra_images', [])
    if not images:
        return
    im = plan.image
    last = im.read(IMAGE_TABLE + (FIRST_IMAGE - 1) * 20, 20)
    if im.read(struct.unpack_from('<I', last, 16)[0], 8) != PNG_SIGNATURE:
        raise ValueError('Unexpected stock Z fc image table')
    entries = b''.join(kind + struct.pack('<I8xI', len(data), plan.alloc(data)) for data, kind in images)
    table = plan.alloc(entries)
    stub = plan.alloc(bytes(96))
    plan.put(stub, assemble(f'''
        push {{r4,r5,r6,lr}}; mov r4,r1; mov r5,r0; movs r1,#0;
        ldr.w r12,={IMAGE_CLAMP | 1}; blx r12;
        ldr r1,[r5]; ldr r2,={RESOURCES}; ldr r2,[r2,#0x28];
        movw r3,#{FIRST_IMAGE}; subs r0,r1,r3; blo lookup; cmp r0,#{len(images)}; bhs lookup;
        mov r1,r0; ldr r2,={table};
        lookup: add.w r1,r1,r1,lsl #2; add.w r2,r2,r1,lsl #2;
        ldrb r1,[r2]; strb r1,[r4]; ldrb r1,[r2,#1]; strb r1,[r4,#1];
        ldr r1,[r2,#4]; str r1,[r4,#4]; ldr r1,[r2,#16]; str r1,[r4,#16];
        pop {{r4,r5,r6,pc}};
    ''', stub, 96))
    stock_lookup = im.read(IMAGE_LOOKUP, 10)
    plan.edit(IMAGE_LOOKUP, jump(IMAGE_LOOKUP, stub, 10), 'Images: lookup with custom Z fc images',
              expected=stock_lookup)
    plan.features['images'] = dict(
        first_image=hex(FIRST_IMAGE), count=len(images), table=hex(table), image_lookup=hex(stub),
    )
