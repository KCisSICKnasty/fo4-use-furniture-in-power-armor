"""Havok 2014 binary packfiles (Fallout 4 .hkx): read objects and fixups, replace an hkArray's data in place.

Reader: the same layout as fo4-winter-coats tools/hkx_cloth.py (Packfile) - sections __classnames__, __types__,
__data__; __data__ carries local fixups (pointer -> data offset), global fixups (pointer -> object) and virtual
fixups (object -> class name). Writer: replace_array() swaps an array's data for new bytes of another size and
shifts everything after it (all fixups, the section's fixup tables), so the file does not grow with dead data.
"""
import struct

ARRAY_FLAGS = 0x80000000           # hkArray capacity flag: DONT_DEALLOCATE


class Packfile:
    def __init__(self, blob):
        self.blob = d = bytes(blob)
        h = struct.unpack_from('<IIii4biiii', d, 0)
        self.version = h[3]
        nsec = h[8]
        p = 64
        if self.version >= 11:
            p += struct.unpack_from('<h', d, 62)[0]
        self.sections = {}
        for _ in range(nsec):
            tag = d[p:p + 19].split(b'\0')[0].decode()
            start, loc, glob, virt, exp, imp, end = struct.unpack_from('<7i', d, p + 20)
            self.sections[tag] = dict(start=start, loc=loc, glob=glob, virt=virt, exp=exp, imp=imp, end=end, header=p)
            p += 64 if self.version >= 11 else 48
        sec = self.sections['__data__']
        if sec['start'] + sec['end'] != len(d):
            raise ValueError('__data__ is not the last section')
        self.data = sec['start']
        cn = self.sections['__classnames__']

        def rows(a, b, fmt, size):
            return [r for r in struct.iter_unpack(fmt, d[a:a + (b - a) // size * size]) if r[0] >= 0]
        s0 = sec['start']
        self.local = [list(r) for r in rows(s0 + sec['loc'], s0 + sec['glob'], '<ii', 8)]
        self.glob = [list(r) for r in rows(s0 + sec['glob'], s0 + sec['virt'], '<iii', 12)]
        self.virt = [list(r) for r in rows(s0 + sec['virt'], s0 + sec['exp'], '<iii', 12)]
        self.body = bytearray(d[s0:s0 + sec['loc']])
        self.objects = []
        for src, _s, name in self.virt:
            a = cn['start'] + name
            self.objects.append((src, d[a:d.index(b'\0', a)].decode()))
        self.local_map = {s: t for s, t in self.local}

    # --- reading (offsets relative to __data__) ---
    def u32(self, off):
        return struct.unpack_from('<I', self.body, off)[0]

    def cstr(self, off):
        return self.body[off:self.body.index(b'\0', off)].decode('ascii', 'replace')

    def strptr(self, field):
        t = self.local_map.get(field)
        return None if t is None else self.cstr(t)

    def array(self, field):
        """-> (data offset or None, count) of the hkArray at data offset field"""
        n = struct.unpack_from('<i', self.body, field + 8)[0]
        return self.local_map.get(field), n

    def first(self, cls):
        return next(o for o, c in self.objects if c == cls)

    # --- writing ---
    def replace_array(self, field, data, count, elem=1):
        """the hkArray at data offset field -> new data (count elements of elem bytes); the bytes after the old data
        shift so that 16-byte alignment holds"""
        start, n = self.array(field)
        if start is None:
            raise ValueError('empty array: not handled')
        old_end = start + n * elem
        region_end = old_end + (-old_end % 16)
        new = bytes(data) + bytes(-len(data) % 16)
        delta = (start + len(new)) - region_end
        for s, t in self.local:
            if start < s < region_end or start < t < region_end:
                raise ValueError('a pointer into the replaced array')
        self.body[start:region_end] = new

        def mv(x):
            return x + delta if x >= region_end else x
        self.local = [[mv(s), mv(t)] for s, t in self.local]
        self.glob = [[mv(s), sec, mv(t)] for s, sec, t in self.glob]
        self.virt = [[mv(s), sec, c] for s, sec, c in self.virt]
        self.objects = [(mv(o), c) for o, c in self.objects]
        self.local_map = {s: t for s, t in self.local}
        field = mv(field)
        struct.pack_into('<iI', self.body, field + 8, count, count | ARRAY_FLAGS)
        return delta

    def bytes(self):
        sec = self.sections['__data__']

        def table(rows, fmt):
            t = b''.join(struct.pack(fmt, *r) for r in rows)
            return t + b'\xff' * (-len(t) % 16)
        body = bytes(self.body) + bytes(-len(self.body) % 16)
        loc, glob, virt = table(self.local, '<ii'), table(self.glob, '<iii'), table(self.virt, '<iii')
        s0 = sec['start']
        rest = self.blob[s0 + sec['exp']:s0 + sec['end']]          # exports, imports
        out = bytearray(self.blob[:s0]) + body + loc + glob + virt + rest
        o = len(body)
        offsets = [o, o + len(loc), o + len(loc) + len(glob), o + len(loc) + len(glob) + len(virt)]
        offsets += [offsets[3] + sec['imp'] - sec['exp'], offsets[3] + sec['end'] - sec['exp']]
        struct.pack_into('<6i', out, sec['header'] + 24, *offsets)
        return bytes(out)
