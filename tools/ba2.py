"""Fallout 4 general (GNRL) BA2 archives: read files by name, write a version 1 archive (read by OG, NG and AE).

Header 24 B: 'BTDX', version, 'GNRL', file count, name table offset (u64). Record 36 B per file: name hash, ext
(4 chars), directory hash, flags 0x00100100, data offset (u64), packed size (0 = stored), unpacked size, 0xBAADF00D.
Name table: u16 length + name per file. Hashes: BSCRC32 (CRC-32 table, start 0, no final xor) of the lower-case
file stem and of the lower-case directory with backslashes (checked against the vanilla archives by check_hashes).
"""
import os
import struct
import zlib


def crc(data, c=0):
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
    return c


_TABLE = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        _c = (_c >> 1) ^ (0xEDB88320 if _c & 1 else 0)
    _TABLE.append(_c)


def bscrc(s):
    c = 0
    for b in s.encode('cp1252'):
        c = _TABLE[(c ^ b) & 0xFF] ^ (c >> 8)
    return c


def hashes(name):
    n = name.replace('/', '\\').lower()
    d, _, f = n.rpartition('\\')
    stem, dot, ext = f.rpartition('.')
    if not dot:
        stem, ext = f, ''
    return bscrc(stem), ext.encode('cp1252')[:4].ljust(4, b'\0'), bscrc(d)


class Reader:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            magic, ver, typ, count, nameoff = struct.unpack('<4sI4sIQ', f.read(24))
            if magic != b'BTDX' or typ != b'GNRL':
                raise ValueError('%s: not a general BA2' % path)
            recs = [struct.unpack('<I4sIIQIII', f.read(36)) for _ in range(count)]
            f.seek(nameoff)
            names = []
            for _ in range(count):
                n = struct.unpack('<H', f.read(2))[0]
                names.append(f.read(n).decode('cp1252'))
        self.records = recs
        self.names = names
        self.index = {n.lower(): i for i, n in enumerate(names)}

    def read(self, name):
        i = self.index[name.lower()]
        _h, _e, _d, _fl, off, packed, unpacked, _a = self.records[i]
        with open(self.path, 'rb') as f:
            f.seek(off)
            raw = f.read(packed or unpacked)
        return zlib.decompress(raw) if packed else raw

    def check_hashes(self, n=200):
        bad = 0
        for name, r in list(zip(self.names, self.records))[:n]:
            nh, ext, dh = hashes(name)
            if (nh, ext, dh) != (r[0], r[1], r[2]):
                bad += 1
        return bad


def write(path, files):
    """files: [(archive name like 'Meshes\\...', bytes)] -> a GNRL v1 archive, zlib-compressed"""
    files = sorted(files, key=lambda x: x[0].lower())
    blobs = []
    for name, data in files:
        z = zlib.compress(data, 9)
        blobs.append((name, data, z if len(z) < len(data) else None))
    off = 24 + 36 * len(blobs)
    recs, chunks = [], []
    for name, data, z in blobs:
        nh, ext, dh = hashes(name)
        stored = z if z is not None else data
        recs.append(struct.pack('<I4sIIQIII', nh, ext, dh, 0x00100100, off, len(z) if z is not None else 0,
                                len(data), 0xBAADF00D))
        chunks.append(stored)
        off += len(stored)
    names = b''.join(struct.pack('<H', len(n.encode('cp1252'))) + n.encode('cp1252') for n, _d, _z in blobs)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sI4sIQ', b'BTDX', 1, b'GNRL', len(blobs), off))
        for r in recs:
            f.write(r)
        for c in chunks:
            f.write(c)
        f.write(names)
    return off + len(names)


if __name__ == '__main__':
    import sys
    r = Reader(sys.argv[1])
    print(len(r.names), 'files; hash mismatches in the first 2000:', r.check_hashes(2000))
