"""Independent two-layer reverse-restore check for Nikon Z fc builds.

Layer 1 (resident): Stock Z_fc_0181.bin EG -> EG198581.BIN
Layer 2 (card):     Resident EG code (DRAM alias) & scatter RAM -> after loading ZFC/WL.PATCH
"""
from dataclasses import dataclass, field

from . import card
from .platform import profile as camera_profile


@dataclass
class Range:
    start: int
    expected: bytes
    owner: str = ''


@dataclass
class Result:
    layer: str
    ranges: int = 0
    changed: int = 0
    problems: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.problems

    def describe(self):
        state = 'OK' if self.ok else f'{len(self.problems)} problem(s)'
        return f'{self.layer}: {self.ranges} declared edits, {self.changed} bytes changed: {state}'


def check_layer(layer, original, modified, ranges, start=0, limit=20):
    result = Result(layer, ranges=len(ranges))
    if len(original) != len(modified):
        result.problems.append(f'{layer}: sizes differ ({len(original)} / {len(modified)})')
        return result
    covered = bytearray(len(original))
    restored = bytearray(modified)
    end = start + len(original)
    for r in sorted(ranges, key=lambda r: r.start):
        lo, hi = r.start - start, r.start - start + len(r.expected)
        if r.start < start or r.start + len(r.expected) > end:
            result.problems.append(f'{r.owner} edit at {r.start:#x} is outside checked window')
            continue
        if any(covered[lo:hi]):
            result.problems.append(f'{r.owner} edit at {r.start:#x} overlaps another declared edit')
        if original[lo:hi] != r.expected:
            result.problems.append(f'{r.owner} edit at {r.start:#x} expects bytes the layer below does not hold')
        covered[lo:hi] = b'\1' * (hi - lo)
        restored[lo:hi] = r.expected
    undeclared = 0
    for i, (a, b) in enumerate(zip(original, modified)):
        if a != b:
            result.changed += 1
            if not covered[i]:
                if undeclared < limit:
                    result.problems.append(f'undeclared write at {start + i:#x}: {a:#04x} -> {b:#04x}')
                undeclared += 1
    if undeclared > limit:
        result.problems.append(f'... {undeclared - limit} more undeclared bytes')
    if bytes(restored) != bytes(original):
        bad = next(i for i, (a, b) in enumerate(zip(restored, original)) if a != b)
        result.problems.append(f'restoring declared edits does not match layer below (first at {start + bad:#x})')
    return result


def check_resident(stock, resident_image, report):
    import hashlib
    ranges = [Range(int(e['offset'], 16), bytes.fromhex(e['expected_hex']), f"resident {e['name']}")
              for e in report.get('edits', [])]
    problems = []
    for e in report.get('reclaimed_writes', []):
        offset, size = int(e['offset'], 16), e['size']
        expected = stock[offset:offset + size]
        if hashlib.sha256(expected).hexdigest() != e['expected_sha256']:
            problems.append(f"resident {e['name']}: stock bytes at {offset:#x} do not match recorded hash")
        ranges.append(Range(offset, expected, f"resident {e['name']}"))
    for z in report.get('zeroed_ranges', []):
        offset, size = int(z['offset'], 16), z['size']
        ranges.append(Range(offset, stock[offset:offset + size], f"resident {z['name']} (zeroed)"))
    size = len(stock) - 2
    res = check_layer('resident', stock[:size], resident_image[:size], ranges)
    res.problems[:0] = problems
    return res


class Memory:
    def __init__(self, resident_image, tail_bases=(), profile=None):
        prof = profile or camera_profile.get()
        self.code_lo = prof.base + prof.alias
        self.code = bytearray(resident_image[:prof.code[1] - prof.base])
        source, destination, length, _ = prof.scatter
        self.ram_lo = destination
        self.ram = bytearray(resident_image[source - prof.base:source - prof.base + length])
        self.tails = {base: bytearray() for base in tail_bases}

    def _where(self, address, size):
        if self.code_lo <= address and address + size <= self.code_lo + len(self.code):
            return self.code, address - self.code_lo
        if self.ram_lo <= address and address + size <= self.ram_lo + len(self.ram):
            return self.ram, address - self.ram_lo
        raise ValueError(f'Access at {address:#x}..{address + size:#x} outside resident memory')

    def read(self, address, size):
        buf, off = self._where(address, size)
        return bytes(buf[off:off + size])

    def write(self, address, data):
        if address in self.tails:
            self.tails[address] = bytearray(data)
            return
        buf, off = self._where(address, len(data))
        buf[off:off + len(data)] = data


def verify_kit(stock, resident_image, resident_report, patch_blob, resident_id):
    prof = camera_profile.get()
    res_check = check_resident(stock, resident_image, resident_report)
    tail_base = 0xD0000000
    mem = Memory(resident_image, tail_bases=(tail_base,), profile=prof)
    orig_code = bytes(mem.code)
    orig_ram = bytes(mem.ram)
    patch, _ = card.load(patch_blob, resident_id, tail_base, mem.read, mem.write)
    code_ranges, ram_ranges = [], []
    for edit in patch.edits:
        if prof.code[0] <= edit.address < prof.code[1]:
            code_ranges.append(Range(edit.address, edit.expected, edit.name))
        else:
            ram_ranges.append(Range(edit.address, edit.expected, edit.name))
    code_check = check_layer('card:code', orig_code, bytes(mem.code), code_ranges, start=prof.base)
    ram_check = check_layer('card:ram', orig_ram, bytes(mem.ram), ram_ranges, start=prof.scatter[1])
    return [res_check, code_check, ram_check]
