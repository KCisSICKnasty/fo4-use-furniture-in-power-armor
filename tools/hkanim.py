"""Havok 2014 animation data in FO4 packfiles: skeletons, bindings, hkaSplineCompressedAnimation blocks.

Layouts (x64; member offsets from the Havok reflection inside Fallout4.exe 1.10.163):
  hkaSkeleton           +10 name, +18 parentIndices hkArray<i16>, +28 bones hkArray<hkaBone 16 B: name, lockTranslation>,
                        +38 referencePose hkArray<hkQsTransform 48 B: translation 4f, rotation 4f (x y z w), scale 4f>
  hkaAnimationBinding   +10 originalSkeletonName, +18 animation, +20 transformTrackToBoneIndices hkArray<i16>
  hkaAnimation          +10 type, +14 duration, +18 numberOfTransformTracks, +1C numberOfFloatTracks
  hkaSplineCompressedAnimation  +38 numFrames, +3C numBlocks, +40 maxFramesPerBlock, +44 maskAndQuantizationSize,
                        +48 blockDuration, +4C blockInverseDuration, +50 frameDuration, +58 blockOffsets hkArray<u32>,
                        +68 floatBlockOffsets, +78 transformOffsets, +88 floatOffsets, +98 data hkArray<u8>, +A8 endian

Spline block (alignment is absolute within the data array): a 4-byte mask per transform track (quantization types,
position types, rotation types, scale types) and one byte per float track, pad 4; then per track position, rotation,
scale. Vector part with any spline component: u16 numItems, u8 degree, knots (numItems + degree + 2 bytes), pad 4,
per component min/max floats (spline) or one float (static), control points (numItems + 1) x spline components x
1 or 2 bytes, pad 4; without spline components: the static components' floats. Rotation: spline -> u16, u8, knots,
pad to the quaternion's alignment, numItems + 1 quaternions; static -> pad, one quaternion; then pad 4.
Position types: bit c = static, bit 4 + c = spline (c = x, y, z); rotation types: 0x0F static, 0xF0 spline.
Quaternions: 1 = THREECOMP40 (3 x 12 bits, 2 bits index of the dropped largest component, sign bit),
2 = THREECOMP48, 5 = uncompressed. Clamped knots: the first control point is the value at frame 0.
Checked 2026-12-21: parse + serialize reproduces vanilla clips byte for byte.
"""
import math
import struct

QSIZE = {0: 4, 1: 5, 2: 6, 3: 3, 4: 2, 5: 16}
QALIGN = {0: 4, 1: 1, 2: 2, 3: 1, 4: 2, 5: 4}
F40 = 0.70710678118 / 2047
F48 = 0.70710678118 / 16383


# --- quaternions (x, y, z, w) ---

def qmul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return [aw * bx + ax * bw + ay * bz - az * by,
            aw * by - ax * bz + ay * bw + az * bx,
            aw * bz + ax * by - ay * bx + az * bw,
            aw * bw - ax * bx - ay * by - az * bz]


def qinv(a):
    return [-a[0], -a[1], -a[2], a[3]]


def qnorm(a):
    n = math.sqrt(sum(c * c for c in a)) or 1.0
    return [c / n for c in a]


def qrot(q, v):
    return qmul(qmul(q, [v[0], v[1], v[2], 0.0]), qinv(q))[:3]


def qangle(a):
    return math.degrees(2 * math.acos(min(1.0, abs(qnorm(a)[3]))))


def dec_quat(q, b):
    if q == 5:
        return list(struct.unpack('<4f', b))
    if q == 1:
        v = int.from_bytes(b[:5], 'little')
        comps = [(((v >> (12 * i)) & 0xFFF) - 2047) * F40 for i in range(3)]
        shift, neg = (v >> 36) & 3, (v >> 38) & 1
    elif q == 2:
        x, y, z = struct.unpack('<3H', b[:6])
        shift, neg = ((y >> 14) & 2) | ((x >> 15) & 1), z >> 15
        comps = [((c & 0x7FFF) - 16383) * F48 for c in (x, y, z)]
    else:
        raise NotImplementedError('rotation quantization %d' % q)
    w = math.sqrt(max(0.0, 1.0 - sum(c * c for c in comps)))
    return comps[:shift] + [-w if neg else w] + comps[shift:]


def enc_quat(q, quat):
    quat = qnorm(quat)
    if q == 5:
        return struct.pack('<4f', *quat)
    shift = max(range(4), key=lambda i: abs(quat[i]))
    neg = quat[shift] < 0
    rest = [quat[i] for i in range(4) if i != shift]
    if q == 1:
        vals = [max(0, min(4095, int(round(c / F40)) + 2047)) for c in rest]
        v = vals[0] | (vals[1] << 12) | (vals[2] << 24) | (shift << 36) | (int(neg) << 38)
        return v.to_bytes(5, 'little')
    if q == 2:
        vals = [max(0, min(0x7FFF, int(round(c / F48)) + 16383)) for c in rest]
        return struct.pack('<3H', vals[0] | ((shift & 1) << 15), vals[1] | ((shift >> 1) << 15),
                           vals[2] | (int(neg) << 15))
    raise NotImplementedError('rotation quantization %d' % q)


def pad(p, a):
    return p + (-p % a)


# --- skeletons and bindings ---

def skeletons(pf):
    out = []
    for o, c in pf.objects:
        if c != 'hkaSkeleton':
            continue
        p, n = pf.array(o + 0x18)
        parents = list(struct.unpack_from('<%dh' % n, pf.body, p)) if n else []
        p, nb = pf.array(o + 0x28)
        bones = [pf.strptr(p + 16 * i) for i in range(nb)]
        p, nr = pf.array(o + 0x38)
        pose = [struct.unpack_from('<12f', pf.body, p + 48 * i) for i in range(nr)]
        out.append(dict(name=pf.strptr(o + 0x10), parents=parents, bones=bones, pose=pose))
    return out


def binding(pf):
    o = pf.first('hkaAnimationBinding')
    p, n = pf.array(o + 0x20)
    return dict(obj=o, tracks=list(struct.unpack_from('<%dh' % n, pf.body, p)) if n else [], tracks_at=p)


# --- spline compressed animation ---

class Vec:
    """position or scale part of one track"""

    def __init__(self, types, quant):
        self.types, self.quant = types, quant
        self.static = [None, None, None]
        self.spline = None

    def kind(self, c):
        if self.types & (0x10 << c):
            return 'spline'
        return 'static' if self.types & (1 << c) else 'identity'

    def parse(self, d, p):
        kinds = [self.kind(c) for c in range(3)]
        if 'spline' in kinds:
            num, deg = struct.unpack_from('<HB', d, p)
            p += 3
            knots = bytes(d[p:p + num + deg + 2])
            p = pad(p + num + deg + 2, 4)
            ranges = {}
            for c in range(3):
                if kinds[c] == 'spline':
                    ranges[c] = struct.unpack_from('<2f', d, p)
                    p += 8
                elif kinds[c] == 'static':
                    self.static[c] = struct.unpack_from('<f', d, p)[0]
                    p += 4
            ns, w = kinds.count('spline'), 1 if self.quant == 0 else 2
            cps = []
            for _ in range(num + 1):
                cps.append([d[p + w * k] if w == 1 else struct.unpack_from('<H', d, p + w * k)[0] for k in range(ns)])
                p += w * ns
            p = pad(p, 4)
            self.spline = dict(num=num, degree=deg, knots=knots, ranges=ranges, cps=cps)
        else:
            for c in range(3):
                if kinds[c] == 'static':
                    self.static[c] = struct.unpack_from('<f', d, p)[0]
                    p += 4
        return p

    def write(self, out):
        kinds = [self.kind(c) for c in range(3)]
        if 'spline' in kinds:
            s = self.spline
            out += struct.pack('<HB', s['num'], s['degree']) + s['knots']
            out += bytes(-len(out) % 4)
            for c in range(3):
                if kinds[c] == 'spline':
                    out += struct.pack('<2f', *s['ranges'][c])
                elif kinds[c] == 'static':
                    out += struct.pack('<f', self.static[c])
            for row in s['cps']:
                for v in row:
                    out += bytes([v]) if self.quant == 0 else struct.pack('<H', v)
            out += bytes(-len(out) % 4)
        else:
            for c in range(3):
                if kinds[c] == 'static':
                    out += struct.pack('<f', self.static[c])

    def set_constant(self, value):
        self.spline = None
        self.types = 0x07
        self.static = [float(v) for v in value[:3]]

    def add(self, delta):
        """shift by a constant; identity components become static"""
        for c in range(3):
            if abs(delta[c]) < 1e-6:
                continue
            k = self.kind(c)
            if k == 'spline':
                lo, hi = self.spline['ranges'][c]
                self.spline['ranges'][c] = (lo + delta[c], hi + delta[c])
            elif k == 'static':
                self.static[c] += delta[c]
            else:
                self.types |= 1 << c
                self.static[c] = float(delta[c])

    def first(self):
        """value at frame 0"""
        out = []
        sp = [c for c in range(3) if self.kind(c) == 'spline']
        for c in range(3):
            k = self.kind(c)
            if k == 'spline':
                lo, hi = self.spline['ranges'][c]
                q = self.spline['cps'][0][sp.index(c)]
                out.append(lo + (hi - lo) * q / (255.0 if self.quant == 0 else 65535.0))
            else:
                out.append(self.static[c] if k == 'static' else 0.0)
        return out


class Rot:
    def __init__(self, types, quant):
        self.types, self.quant = types, quant
        self.static = None
        self.spline = None

    def parse(self, d, p):
        qs, qa = QSIZE[self.quant], QALIGN[self.quant]
        if self.types & 0xF0:
            num, deg = struct.unpack_from('<HB', d, p)
            p += 3
            knots = bytes(d[p:p + num + deg + 2])
            p = pad(p + num + deg + 2, qa)
            cps = [bytes(d[p + qs * k:p + qs * (k + 1)]) for k in range(num + 1)]
            p += qs * (num + 1)
            self.spline = dict(num=num, degree=deg, knots=knots, cps=cps)
        elif self.types & 0x0F:
            p = pad(p, qa)
            self.static = bytes(d[p:p + qs])
            p += qs
        return pad(p, 4)

    def write(self, out):
        qa = QALIGN[self.quant]
        if self.types & 0xF0:
            s = self.spline
            out += struct.pack('<HB', s['num'], s['degree']) + s['knots']
            out += bytes(-len(out) % qa)
            for c in s['cps']:
                out += c
        elif self.types & 0x0F:
            out += bytes(-len(out) % qa)
            out += self.static
        out += bytes(-len(out) % 4)

    def first(self):
        if self.spline:
            return dec_quat(self.quant, self.spline['cps'][0])
        if self.static is not None:
            return dec_quat(self.quant, self.static)
        return [0.0, 0.0, 0.0, 1.0]

    def set_constant(self, quat):
        self.spline = None
        self.types = 0x0F
        self.static = enc_quat(self.quant, quat)

    def map(self, fn):
        """fn(quat) -> quat on every control point (exact: the spline is linear in its control points) / the value"""
        if self.spline:
            self.spline['cps'] = [enc_quat(self.quant, fn(dec_quat(self.quant, c))) for c in self.spline['cps']]
        else:
            q = self.first()
            self.types = 0x0F
            self.static = enc_quat(self.quant, fn(q))


class Track:
    def __init__(self, mask):
        qt, pt, rt, st = mask
        self.pos = Vec(pt, qt & 3)
        self.rot = Rot(rt, (qt >> 2) & 0xF)
        self.scale = Vec(st, (qt >> 6) & 3)

    def mask(self):
        return bytes([self.pos.quant | (self.rot.quant << 2) | (self.scale.quant << 6),
                      self.pos.types, self.rot.types, self.scale.types])


class Block:
    def __init__(self, d, start, ntracks, nfloat):
        masks = [d[start + 4 * i:start + 4 * i + 4] for i in range(ntracks)]
        self.float_masks = bytes(d[start + 4 * ntracks:start + 4 * ntracks + nfloat])
        if any(self.float_masks):
            raise NotImplementedError('float tracks with data')
        p = pad(start + 4 * ntracks + nfloat, 4)
        self.tracks = []
        for m in masks:
            t = Track(m)
            p = t.pos.parse(d, p)
            p = t.rot.parse(d, p)
            p = t.scale.parse(d, p)
            self.tracks.append(t)
        self.end = p

    def write(self, out):
        """append to out (a bytearray holding the data array so far: alignment is absolute)"""
        for t in self.tracks:
            out += t.mask()
        out += self.float_masks
        out += bytes(-len(out) % 4)
        for t in self.tracks:
            t.pos.write(out)
            t.rot.write(out)
            t.scale.write(out)


class SplineAnim:
    def __init__(self, pf):
        self.pf = pf
        self.obj = o = pf.first('hkaSplineCompressedAnimation')
        self.ntracks, self.nfloat = struct.unpack_from('<2i', pf.body, o + 0x18)
        bo, nb = pf.array(o + 0x58)
        self.block_offsets = list(struct.unpack_from('<%dI' % nb, pf.body, bo))
        fo, nf = pf.array(o + 0x68)
        # floatBlockOffsets[b] = where block b's float data starts = the size of its transform data (also when the
        # clip has no float tracks); it must follow the new block sizes
        self.float_offsets = list(struct.unpack_from('<%dI' % nf, pf.body, fo)) if nf else []
        da, dn = pf.array(o + 0x98)
        data = bytes(pf.body[da:da + dn])
        self.data_len = dn
        self.blocks = [Block(data, off, self.ntracks, self.nfloat) for off in self.block_offsets]
        if self.float_offsets and self.float_offsets != [b.end - off for b, off in zip(self.blocks, self.block_offsets)]:
            raise ValueError('floatBlockOffsets are not the blocks\' transform sizes')
        self.original = data

    def build(self):
        """-> (data, block offsets, transform data size per block)"""
        out = bytearray()
        offs, sizes = [], []
        for b in self.blocks:
            out += bytes(-len(out) % 16)
            offs.append(len(out))
            b.write(out)
            sizes.append(len(out) - offs[-1])
        out += bytes(-len(out) % 16)
        return bytes(out), offs, sizes

    def store(self):
        """write the blocks back into the packfile (data, blockOffsets, floatBlockOffsets)"""
        data, offs, sizes = self.build()
        if len(offs) != len(self.block_offsets):
            raise ValueError('block count changed')
        bo, _n = self.pf.array(self.obj + 0x58)
        struct.pack_into('<%dI' % len(offs), self.pf.body, bo, *offs)
        if self.float_offsets:
            if self.nfloat:
                raise NotImplementedError('float tracks')
            fo, nf = self.pf.array(self.obj + 0x68)
            if nf != len(sizes):
                raise ValueError('floatBlockOffsets count')
            struct.pack_into('<%dI' % nf, self.pf.body, fo, *sizes)
        self.pf.replace_array(self.obj + 0x98, data, len(data))
