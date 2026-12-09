"""Checked Keystone Thumb-2 / ARM assembly helpers."""
import re
import struct


def constant(register, value):
    return f'movw {register}, #{value & 65535}; movt {register}, #{(value >> 16) & 65535};'


def invoke(address, thumb=True):
    return constant('r12', address | 1 if thumb else address & ~1) + ' blx r12;'


def jump(site, target, length=8):
    if site % 4 == 0:
        code = bytes.fromhex('dff800f0') + struct.pack('<I', target | 1)
    else:
        code = bytes.fromhex('dff804f0 00bf') + struct.pack('<I', target | 1)
    if length < len(code) or (length - len(code)) % 2:
        raise ValueError(f'Jump ({len(code)}B at {site:#x}) does not fit {length}B window')
    return code + bytes.fromhex('00bf') * ((length - len(code)) // 2)


def keystone_assemble(source, address):
    from keystone import KS_ARCH_ARM, KS_MODE_THUMB, KS_MODE_V8, Ks
    raw, _ = Ks(KS_ARCH_ARM, KS_MODE_THUMB | KS_MODE_V8).asm(source, addr=address, as_bytes=True)
    return None if raw is None else bytes(raw)


def check_short_branches(source, address):
    found = re.findall(r'\bcbn?z\s+r\d+\s*,\s*(\w+)', source)
    if not found:
        return
    labels = list(dict.fromkeys(found))
    marked = source
    for number, label in enumerate(labels):
        marked = re.sub(rf'(?<![\w.]){label}:', f'{label}:udf #{number};', marked, count=1)
    raw = keystone_assemble(marked, address)
    if raw is None:
        return
    starts, offset = [], 0
    while offset + 2 <= len(raw):
        starts.append(offset)
        half, = struct.unpack_from('<H', raw, offset)
        offset += 4 if half >> 11 in (0b11101, 0b11110, 0b11111) else 2
    markers, targets = {}, []
    for start in starts:
        half, = struct.unpack_from('<H', raw, start)
        if half & 0xFF00 == 0xDE00:
            markers.setdefault(half & 0xFF, start)
        elif half & 0xF500 == 0xB100:
            targets.append((start, start + 4 + (((half >> 9) & 1) << 6 | ((half >> 3) & 31) << 1)))
    for (start, target), label in zip(targets, found):
        if markers.get(labels.index(label)) != target:
            raise ValueError(f'cbz/cbnz at {address + start:#x} cannot reach {label}; use cmp and b<cond>')


def assemble(source, address, capacity):
    raw = keystone_assemble(source, address)
    if raw is not None:
        check_short_branches(source, address)
    if raw is None or len(raw) > capacity:
        got = 0 if raw is None else len(raw)
        raise ValueError(f'Assembled function ({got}B) exceeds its {capacity}-byte slot')
    return raw
