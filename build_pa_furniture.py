"""Builds PowerArmorFurniture.esp: lets the player use furniture while in power armor - sit on chairs,
benches, couches and stools, sleep in beds and sleeping bags, use workbenches, cooking stations and
desk terminals with a chair.

How: the engine lets a race use a piece of furniture only if the race's Subgraph Data has an entry
whose target keyword (STKD) is on the furniture: PlayerCharacter::ActivateReference ->
InteractionUtils::CollectInteractionData finds no entry for the power armor race -> the HUD shows
sPADisallowed "You can't do that while in Power Armor" (traced in the running game, OG 1.10.163).
Power armor has no animations of its own for this furniture, so the plugin copies the vanilla human
entries: from HumanRaceSubGraphData (00166729) every entry without actor keywords (SAKD), role 2
(furniture), 3rd and 1st person, whose target keywords include one of KEYWORDS below, and appends
them to the vanilla PowerArmorRace (0001D31E) Subgraph Data.

Everything comes from Fallout4.esm. PowerArmorRace is the same in OG 1.10.163, NG 1.10.984 and
AE 1.11.191 (only the order of its 28 attacks differs), so one plugin fits all three.
The plugin is ESL-flagged (ESPFE) and not localized (FULL = "PowerArmor", the master's English text).

usage: python build_pa_furniture.py [--esm <Fallout4.esm>] [--ba2 <Fallout4 - Animations.ba2>] [--out <esp>]
"""
import argparse
import os
import struct
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_DATA = r'D:\Games\Fallout 4\data'
PLUGIN = 'PowerArmorFurniture.esp'
PA_RACE = 0x0001D31E
HUMAN_SUBGRAPHS = 0x00166729
RACE_FULL = 'PowerArmor'          # Fallout4_en.STRINGS 00028C27

# furniture keywords (EDID) whose human entries are copied, by group
KEYWORDS = {
    'sit': [
        'AnimFurnChairSitAnims',      # most chairs and benches
        'AnimFurnPraying',            # church benches
        'AnimFurnPicnicTable',        # picnic table benches
        'AnimFurnChairWithTable',
        'AnimFurnChairWithRadio',
        'AnimFurnCouch',
        'AnimFurnBarStool',
        'AnimFurnStoolWithBar',
        'AnimFurnEatingNoodles',
        'AnimFurnGroundSitAnims',
        'AnimFurnGroundSitSadAnims',
        'AnimFurnNewspaperSitting',
    ],
    'sleep': [
        'AnimFurnBedAnims',           # beds
        'AnimFurnFloorBedAnims',      # sleeping bags, mattresses on the floor
    ],
    'work': [
        'AnimFurnWorkbenchWeapons',
        'AnimFurnWorkbenchArmorA',
        'AnimFurnWorkbenchChemistryA',
        'AnimFurnWoodCookingFire',
        'AnimFurnWorkbenchCookingSpit',
        'AnimFurnWorkbenchCookingStove',
        'AnimFurnCookingGroundPot',
        'AnimFurnDeskTerminalWithChair',
    ],
}
SUBGRAPH_SIGS = {b'SAKD', b'STKD', b'SGNM', b'SAPT', b'SRAF'}


# --- reading -----------------------------------------------------------------

def iter_records(data, off=0, end=None, want=None):
    end = len(data) if end is None else end
    while off < end:
        sig, size = data[off:off + 4], struct.unpack_from('<I', data, off + 4)[0]
        if sig == b'GRUP':
            label, gtype = data[off + 8:off + 12], struct.unpack_from('<i', data, off + 12)[0]
            if not (gtype == 0 and want is not None and label not in want):
                yield from iter_records(data, off + 24, off + size, want)
            off += size
        else:
            yield sig, data[off:off + 24], data[off + 24:off + 24 + size]
            off += 24 + size


def body_of(header, body):
    flags = struct.unpack_from('<I', header, 8)[0]
    return zlib.decompress(body[4:]) if flags & 0x40000 else body


def split_subs(body):
    res, off = [], 0
    while off < len(body):
        sig, size = body[off:off + 4], struct.unpack_from('<H', body, off + 4)[0]
        if sig == b'XXXX':
            raise SystemExit('XXXX subrecord: not handled')
        res.append((sig, body[off + 6:off + 6 + size]))
        off += 6 + size
    return res


def entries(subs):
    """Subgraph Data entries as lists of (sig, payload), each ending with SRAF."""
    out, cur = [], []
    for sig, d in subs:
        if sig in SUBGRAPH_SIGS:
            cur.append((sig, d))
            if sig == b'SRAF':
                out.append(cur)
                cur = []
    return out


def zstr(d):
    return d.rstrip(b'\0').decode('cp1252')


# --- building ----------------------------------------------------------------

def sub(sig, payload):
    assert len(payload) < 0x10000
    return sig + struct.pack('<H', len(payload)) + payload


def collect(esm_path):
    data = open(esm_path, 'rb').read()
    kw = {}
    for sig, head, body in iter_records(data, want={b'KYWD'}):
        for s, d in split_subs(body_of(head, body)):
            if s == b'EDID':
                kw[zstr(d)] = struct.unpack_from('<I', head, 12)[0]
                break
    race_head = race_subs = human = None
    for sig, head, body in iter_records(data, want={b'RACE'}):
        fid = struct.unpack_from('<I', head, 12)[0]
        if fid == PA_RACE:
            race_head, race_subs = head, split_subs(body_of(head, body))
        elif fid == HUMAN_SUBGRAPHS:
            human = entries(split_subs(body_of(head, body)))
    if race_subs is None or human is None:
        raise SystemExit('PowerArmorRace or HumanRaceSubGraphData not found')
    return kw, race_head, race_subs, human


def pick(kw, human, pa_entries):
    wanted = {}
    for group, names in KEYWORDS.items():
        for n in names:
            if n not in kw:
                raise SystemExit(f'keyword {n} not in the master')
            wanted[kw[n]] = (group, n)
    have = {tuple(e) for e in pa_entries}
    chosen = []
    for e in human:
        stkd = [struct.unpack('<I', d)[0] for s, d in e if s == b'STKD']
        sraf = next(d for s, d in e if s == b'SRAF')
        if any(s == b'SAKD' for s, _ in e) or struct.unpack_from('<H', sraf)[0] != 2:
            continue
        hit = [wanted[k] for k in stkd if k in wanted]
        if not hit or tuple(e) in have:
            continue
        chosen.append((hit[0], e))
    return chosen


def build(esm_path):
    kw, race_head, race_subs, human = collect(esm_path)
    pa_entries = entries(race_subs)
    chosen = pick(kw, human, pa_entries)
    idx = [i for i, (s, _) in enumerate(race_subs) if s in SUBGRAPH_SIGS]
    if idx != list(range(idx[0], idx[-1] + 1)) or race_subs[idx[-1]][0] != b'SRAF':
        raise SystemExit('PowerArmorRace Subgraph Data is not one contiguous block')
    new = []
    for i, (s, d) in enumerate(race_subs):
        if s == b'FULL':
            d = RACE_FULL.encode('cp1252') + b'\0'       # master is localized, this plugin is not
        elif s == b'DESC':
            d = b'\0'
        new.append(sub(s, d))
        if i == idx[-1]:
            new.extend(sub(s2, d2) for _, e in chosen for s2, d2 in e)
    body = b''.join(new)
    # record header: same form version as the master, not compressed
    _, _, flags, fid, vc, fver, vc2 = struct.unpack('<4sIIIIHH', race_head)
    rec = struct.pack('<4sIIIIHH', b'RACE', len(body), flags & ~0x40000, fid, 0, fver, 0) + body
    grup = struct.pack('<4sI4sIIHH', b'GRUP', len(rec) + 24, b'RACE', 0, 0, 0, 0) + rec
    hedr = struct.pack('<fiI', 0.95, 2, 0x800)        # 1 record + 1 group; ESL: object ids from 0x800
    tes4_body = (sub(b'HEDR', hedr) + sub(b'CNAM', b'victor-ai-mods\0') +
                 sub(b'SNAM', b'Use furniture in power armor: sit, sleep, workbenches.\0') +
                 sub(b'MAST', b'Fallout4.esm\0') + sub(b'DATA', struct.pack('<Q', 0)))
    tes4 = struct.pack('<4sIIIIHH', b'TES4', len(tes4_body), 0x200, 0, 0, 131, 0) + tes4_body
    return tes4 + grup, chosen, len(pa_entries)


def check_ba2(path, chosen):
    with open(path, 'rb') as f:
        magic, ver, typ, count, nameoff = struct.unpack('<4sI4sIQ', f.read(24))
        f.seek(nameoff)
        names = []
        for _ in range(count):
            n = struct.unpack('<H', f.read(2))[0]
            names.append(f.read(n).decode('cp1252').lower())
    files = set(names)
    folders = {n.rsplit('\\', 1)[0] for n in names}
    bad = 0
    for _, e in chosen:
        for s, d in e:
            p = 'meshes\\' + zstr(d).lower()
            if s == b'SGNM' and p not in files or s == b'SAPT' and p not in folders:
                print('MISSING', zstr(d)); bad += 1
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--esm', default=os.path.join(GAME_DATA, 'Fallout4.esm'))
    ap.add_argument('--ba2', default=os.path.join(GAME_DATA, 'Fallout4 - Animations.ba2'))
    ap.add_argument('--out', default=os.path.join(HERE, 'build', PLUGIN))
    a = ap.parse_args()
    plugin, chosen, before = build(a.esm)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, 'wb') as f:
        f.write(plugin)
    by = {}
    for (group, name), e in chosen:
        persp = '1st' if next(d for s, d in e if s == b'SRAF')[2] == 1 else '3rd'
        by.setdefault(group, []).append(f'{name} ({persp})')
    for g, items in by.items():
        print(f'{g}: {len(items)} entries: ' + ', '.join(items))
    print(f'PowerArmorRace Subgraph Data: {before} -> {before + len(chosen)}; {len(plugin)} bytes -> {a.out}')
    bad = check_ba2(a.ba2, chosen)
    print('animations archive check:', 'all graphs and folders present' if not bad else f'{bad} missing')
    if bad:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
