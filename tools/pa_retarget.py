"""Retarget vanilla human clips (Actors\\Character rig) to the power armor rig (Actors\\PowerArmor).

Why: the human furniture clips played on power armor move the wrong bones. Both rigs share bones 0..91 by index,
but human 92/93 are L/R_RibHelper and 94 CamTarget, where the PA rig has Back_Armor, Tank_Armor and Pauldron_Armor:
the shoulder plates flew off with the camera target's transform (90 units to the side). The clips also carry
human bone lengths (shins 32 instead of 52) and the rigs' bind orientations differ (thigh 72 deg, foot 89 deg).

What (edits the spline control points, no resampling):
- rotation: W_pa(t) = W_h(t) * T_b, T_b = the twist about the bone axis (X) of W_h_bind^-1 * W_pa_bind: a PA bone
  points where the human bone points and keeps its own roll. Local: L_pa = T_parent^-1 * L_h * T_b, exact on the
  spline's control points (the spline is linear in them). PA Hand / Pip-Boy bone hang on ForeArm1, not ForeArm3:
  the two forearm twists are dropped for the hand.
- translation: PA reference bone lengths; animated offsets carried over; COM (hips) lifted by the PA's extra hip
  height (89.4 - 68.9), so the feet stay on the floor; Camera and CamTarget lifted the same way (the 3rd-person
  camera was inside the helmet).
- tracks 92/93 -> constant PA reference pose of Back_Armor / Tank_Armor; track 94 (CamTarget) rebound to PA CamTarget.
- weapon, prop (AnimObject*), Camera Control bones untouched (the clips already use the PA-style weapon frames).
"""
import struct

import hkanim as A
from hkpack import Packfile

HUMAN_RIG = r'Meshes\Actors\Character\CharacterAssets\skeleton.hkx'
PA_RIG = r'Meshes\Actors\PowerArmor\CharacterAssets\skeleton.hkx'
IDENT = [0.0, 0.0, 0.0, 1.0]


def world_rots(sk):
    w = []
    for i, par in enumerate(sk['parents']):
        q = list(sk['pose'][i][4:8])
        w.append(q if par < 0 else A.qnorm(A.qmul(w[par], q)))
    return w


class Rigs:
    def __init__(self, ba2_reader):
        self.h = A.skeletons(Packfile(ba2_reader.read(HUMAN_RIG)))[0]
        self.p = A.skeletons(Packfile(ba2_reader.read(PA_RIG)))[0]
        h, p = self.h, self.p
        if h['bones'][92:95] != ['L_RibHelper', 'R_RibHelper', 'CamTarget'] or len(h['bones']) != 95:
            raise SystemExit('unexpected human rig')
        if h['bones'][:92] != p['bones'][:92]:
            raise SystemExit('human and PA rigs no longer share bones 0..91')
        self.pidx = {b: i for i, b in enumerate(p['bones'])}
        wh, wp = world_rots(h), world_rots(p)
        self.twist = {}
        for i in range(92):
            o = A.qmul(A.qinv(wh[i]), wp[i])
            t = [o[0], 0.0, 0.0, o[3]]
            self.twist[i] = A.qnorm(t) if abs(o[0]) + abs(o[3]) > 1e-6 else IDENT
        self.twist[94] = IDENT
        self.keep = {i for i, b in enumerate(h['bones'][:92])
                     if b.startswith('Weapon') or b.startswith('AnimObject') or b == 'Camera Control'}
        self.const_pa = {h['bones'].index('PipboyBone')}

    def pa_index(self, i):
        return self.pidx['CamTarget'] if i == 94 else i

    def pa_parent(self, i):
        par = self.p['parents'][self.pa_index(i)]
        return par if 0 <= par < 92 else None


def frame0_world(blob, rigs):
    """world positions of the PA rig's bones at frame 0 of a (retargeted) clip"""
    pf = Packfile(blob)
    bind = A.binding(pf)
    anim = A.SplineAnim(pf)
    p = rigs.p
    n = len(p['bones'])
    lt = [list(p['pose'][i][:3]) for i in range(n)]
    lq = [list(p['pose'][i][4:8]) for i in range(n)]
    for ti, t in enumerate(anim.blocks[0].tracks):
        b = bind['tracks'][ti]
        lt[b], lq[b] = t.pos.first(), A.qnorm(t.rot.first())
    wq, wt = [None] * n, [None] * n
    for i in range(n):
        par = p['parents'][i]
        if par < 0:
            wq[i], wt[i] = lq[i], lt[i]
        else:
            wq[i] = A.qnorm(A.qmul(wq[par], lq[i]))
            v = A.qrot(wq[par], lt[i])
            wt[i] = [wt[par][c] + v[c] for c in range(3)]
    return wt


def verify(blob, rigs):
    """re-parse (block sizes vs floatBlockOffsets) and look for bones far from the body: -> max distance from COM"""
    wt = frame0_world(blob, rigs)
    names = rigs.p['bones']
    com = wt[names.index('COM')]
    body = [i for i, b in enumerate(names) if not (b.startswith('Weapon') or b.startswith('AnimObject')
                                                    or b.startswith('Camera') or b == 'CamTarget' or b == 'Root')]
    return max(sum((wt[i][c] - com[c]) ** 2 for c in range(3)) ** 0.5 for i in body)


def retarget(blob, rigs, com_lift=1.0):
    """human clip bytes -> PA clip bytes"""
    pf = Packfile(blob)
    bind = A.binding(pf)
    tracks = bind['tracks']
    if any(not 0 <= b < 95 for b in tracks) or len(set(tracks)) != len(tracks):
        raise ValueError('unexpected binding')
    anim = A.SplineAnim(pf)
    h, p = rigs.h, rigs.p
    for blk in anim.blocks:
        for ti, t in enumerate(blk.tracks):
            i = tracks[ti]
            if i in (92, 93):                 # rib helpers -> PA back plate / tank at rest
                t.pos.set_constant(p['pose'][i][:3])
                t.rot.set_constant(p['pose'][i][4:8])
                continue
            if i in rigs.keep:
                continue
            j = rigs.pa_index(i)
            if i in rigs.const_pa:
                t.pos.set_constant(p['pose'][j][:3])
                t.rot.set_constant(p['pose'][j][4:8])
                continue
            par = rigs.pa_parent(i)
            tp = rigs.twist[par] if par is not None else IDENT
            tc = rigs.twist[i]
            if A.qangle(tp) > 0.5 or A.qangle(tc) > 0.5:
                tpi = A.qinv(tp)
                t.rot.map(lambda q, tpi=tpi, tc=tc: A.qnorm(A.qmul(A.qmul(tpi, q), tc)))
            href, pref = h['pose'][i][:3], p['pose'][j][:3]
            if i == 0:
                continue                      # root motion stays
            if i in (1, 78, 94):              # parent Root: same frame
                delta = [pref[c] - href[c] for c in range(3)]
                if i == 1:
                    delta = [d * com_lift for d in delta]
                t.pos.add(delta)
                continue
            if t.pos.spline is None:
                v = t.pos.first()
                off = [v[c] - href[c] for c in range(3)]
                if max(abs(x) for x in off) < 0.05:
                    t.pos.set_constant(pref)
                else:
                    off = A.qrot(A.qinv(tp), off)
                    t.pos.set_constant([pref[c] + off[c] for c in range(3)])
            else:
                t.pos.add([pref[c] - href[c] for c in range(3)])
    anim.store()
    if 94 in tracks:                          # (the binding may have moved with the new data: read it again)
        at = A.binding(pf)['tracks_at']
        struct.pack_into('<h', pf.body, at + 2 * tracks.index(94), rigs.pidx['CamTarget'])
    return pf.bytes()
