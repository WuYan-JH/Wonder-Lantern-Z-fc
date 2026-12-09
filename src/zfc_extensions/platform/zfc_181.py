"""Nikon Z fc C 1.81 stock container decoder and EG image validator."""
import binascii
import hashlib
import json
import struct
from pathlib import Path

BASE = 0x10020000
CONTAINER_SHA256 = 'e4cd838a215c113659416983b31dbdba8896591caacf7309170d4cc3c60bd1b6'
CONTAINER_SIZE = 35578974
STOCK_SHA256 = 'cd47efc126ce5e4ce98fe95bcfe30089a07e86d7f256a4eb0df2f6bc6e9233e3'
STOCK_SIZE = 35021690
CAPACITY = 0x2940000
SCATTER = (0x120893D4, 0xC1800000, 0xF8E58, 0x1002006C)
SCATTER_TABLE = BASE + 0x14000
EG_MODULE_NAME = b'eg1985_018100.bi'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def _load_xor_tables():
    path = Path(__file__).with_name('tables.json')
    raw = json.loads(path.read_text(encoding='utf-8'))
    return bytes(raw['Xor_Ord1']), bytes(raw['Xor_Ord2']), bytes(raw['Xor_Ord3'])


def decode_body(encoded_body):
    """Fast XOR decode of legacy Nikon Z fc container body (body[0x20:] encrypted)."""
    t1, t2, t3 = _load_xor_tables()
    try:
        import numpy as np
        arr = np.frombuffer(encoded_body, dtype=np.uint8).copy()
        n = arr.size
        idx = np.arange(32, n, dtype=np.uint32)
        nt1 = np.frombuffer(t1, dtype=np.uint8)
        nt2 = np.frombuffer(t2, dtype=np.uint8)
        nt3 = np.frombuffer(t3, dtype=np.uint8)
        arr[32:] ^= nt1[idx & 0xFF] ^ nt2[(idx >> 8) & 0xFF] ^ nt3[(idx >> 16) & 0xFF]
        return arr.tobytes()
    except ImportError:
        pattern = b''.join(t1.translate(bytes(v ^ row for v in range(256))) for row in t2)
        body = bytearray(encoded_body)
        for start in range(0, len(body), 65536):
            high = t3[(start >> 16) & 255]
            stop = min(start + 65536, len(body))
            low = max(start, 32)
            body[low:stop] = bytes(v ^ pattern[i - start] ^ high
                                   for i, v in enumerate(encoded_body[low:stop], low))
        return bytes(body)


def extract_eg(encoded):
    """Verify official Z_fc_0181.bin SHA-256, decode container, verify all CRCs, return stock EG bytes."""
    encoded = bytes(encoded)
    if len(encoded) != CONTAINER_SIZE or sha256(encoded) != CONTAINER_SHA256:
        raise ValueError('Original Z_fc_0181.bin SHA-256 mismatch; only stock Nikon Z fc C 1.81 is supported')
    body = decode_body(encoded[32:])
    if body[:32] != b' ' * 32 or struct.unpack_from('>4I', body, 32) != (3, 144, 0, 0):
        raise ValueError('Unexpected decoded Z fc stock header')
    if body[-14:] != bytes(14) or binascii.crc_hqx(body[:-16], 0) != int.from_bytes(body[-16:-14], 'big'):
        raise ValueError('Decoded Z fc container CRC mismatch')
    cursor = 144
    main = None
    names = set()
    for index in range(3):
        raw_name, start, size, reserved0, reserved1 = struct.unpack_from('>16s4I', body, 48 + index * 32)
        name = raw_name.rstrip(b'\0')
        if name in names or reserved0 or reserved1 or start != cursor or size < 2 or start + size > len(body) - 16:
            raise ValueError('Unexpected decoded Z fc module bounds')
        names.add(name)
        module = body[start:start + size]
        if binascii.crc_hqx(module, 0):
            raise ValueError(f'Decoded Z fc module CRC mismatch: {name!r}')
        if name == EG_MODULE_NAME:
            main = module
        cursor += size
    if cursor != len(body) - 16 or main is None:
        raise ValueError('Missing Z fc EG module or incomplete body coverage')
    return StockImage(main).data


def load_source(source):
    """Accept a Path/str to Z_fc_0181.bin or raw bytes of either the container or decoded EG."""
    data = Path(source).read_bytes() if isinstance(source, (str, Path)) else bytes(source)
    if len(data) == CONTAINER_SIZE and sha256(data) == CONTAINER_SHA256:
        return extract_eg(data)
    return StockImage(data).data


class StockImage:
    def __init__(self, data):
        self.data = bytes(data)
        if len(self.data) != STOCK_SIZE or sha256(self.data) != STOCK_SHA256:
            raise ValueError('Requires the unmodified Nikon Z fc C 1.81 EG module')
        if binascii.crc_hqx(self.data, 0):
            raise ValueError('Invalid Z fc stock EG CRC')
        if self.words(SCATTER_TABLE, 4) != SCATTER:
            raise ValueError('Unexpected Z fc initialized-data mapping')

    def rom(self, address, size=1):
        if size < 0:
            raise ValueError('Negative read size')
        source, destination, length, _ = SCATTER
        if destination <= address < destination + length:
            if address + size > destination + length:
                raise ValueError('Read crosses initialized-data mapping')
            return source + address - destination
        if BASE <= address and address + size <= BASE + len(self.data) - 2:
            return address
        raise ValueError(f'Address {address:#x} is outside Z fc stock payload or initialized data')

    def read(self, address, size):
        offset = self.rom(address, size) - BASE
        if offset < 0 or offset + size > len(self.data) - 2:
            raise ValueError(f'Read at {address:#x} is outside Z fc stock payload')
        return self.data[offset:offset + size]

    def words(self, address, count):
        if count < 0:
            raise ValueError('Negative word count')
        return struct.unpack('<' + 'I' * count, self.read(address, count * 4))
