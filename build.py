"""Builds UseFurnitureInPowerArmor.esp (Use Furniture in Power Armor): lets the player use furniture while in power armor - sit on chairs,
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

Animations: the human clips move the wrong bones of the power armor rig (shoulder plates flew off, legs folded,
arms inside the torso). For the 3rd-person entries the plugin points the animation folders (SAPT) to copies under
Actors\\PowerArmor\\Animations\\UseFurniture\\, retargeted to the power armor rig (tools/pa_retarget.py), with the
matching Meshes\\AnimTextData (tools/animtext.py), all in "UseFurnitureInPowerArmor - Main.ba2" (made from the
player's own Fallout4 - Animations.ba2). 1st-person entries keep the human clips (they look right in 1st person).

usage: python build.py [--data <game Data folder>] [--out <folder>] [--esp-only]
"""
import argparse
import os
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'tools'))
GAME_DATA = r'D:\Games\Fallout 4\data'
PLUGIN = 'UseFurnitureInPowerArmor.esp'
ARCHIVE = 'UseFurnitureInPowerArmor - Main.ba2'
OLD_ROOT = 'Actors\\Character\\Animations\\'
NEW_ROOT = 'Actors\\PowerArmor\\Animations\\UseFurniture\\'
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
        'AnimFurnExtractorChair',     # Cait's chair in Vault 95, the Hubologists' Zeta ray chairs (Nuka-World)
    ],
    'lounge': [
        'AnimFurnMemoryLounge',              # Memory Den loungers (also the CC VR pods: their script refuses PA)
        'AnimFurnMemoryLoungeInstantEnter',  # the lounger the memory sequences put the player back into
        'AnimFurnCryoPodFurniture',          # Vault 111 cryo pods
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


def is_first_person(e):
    return next(d for s, d in e if s == b'SRAF')[2] == 1


def relocate(chosen):
    """3rd-person entries: animation folders -> the PA copies. -> (chosen with new SAPT, [(graph, old, new paths)])"""
    out, moves = [], []
    for key, e in chosen:
        if is_first_person(e):
            out.append((key, e))
            continue
        graph = zstr(next(d for s, d in e if s == b'SGNM'))
        old = [zstr(d) for s, d in e if s == b'SAPT']
        new = [NEW_ROOT + p[len(OLD_ROOT):] if p.lower().startswith(OLD_ROOT.lower()) else p for p in old]
        it = iter(new)
        e = [(s, (next(it).encode('cp1252') + b'\0') if s == b'SAPT' else d) for s, d in e]
        out.append((key, e))
        moves.append((graph, old, new))
    return out, moves


def build(esm_path, move_anims=True):
    kw, race_head, race_subs, human = collect(esm_path)
    pa_entries = entries(race_subs)
    chosen = pick(kw, human, pa_entries)
    moves = []
    if move_anims:
        chosen, moves = relocate(chosen)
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
    return tes4 + grup, chosen, len(pa_entries), moves


def build_animations(reader, moves):
    """retargeted clips + AnimTextData for the moved subgraphs -> ([(archive name, bytes)], report lines)"""
    import animtext
    import pa_retarget
    rigs = pa_retarget.Rigs(reader)
    clips, atd, notes = {}, [], []
    for graph, old, new in moves:
        pairs = [(o, n) for o, n in zip(old, new) if o != n]
        oid, nid = animtext.subgraph_id(graph, old), animtext.subgraph_id(graph, new)
        files = animtext.clip_files(reader, oid)
        if not files:
            notes.append(f'no AnimTextData for {graph} {old}: all clips of the folders')
            folders = {('meshes\\' + o).lower() for o in old}
            files = [n for n in reader.names if n.lower().rsplit('\\', 1)[0] in folders and n.lower().endswith('.hkx')]
        for f in files:
            rel = f[len('Meshes\\'):]
            for o, n in pairs:
                if rel.lower().startswith(o.lower() + '\\'):
                    clips['Meshes\\' + n + rel[len(o):]] = f
                    break
        atd += animtext.copy_for(reader, oid, nid, pairs)
    out, failed, worst = [], 0, (0.0, '')
    for dst, src in sorted(clips.items()):
        blob = reader.read(src)
        try:
            blob = pa_retarget.retarget(blob, rigs)
        except Exception as e:      # an unusual clip: ship it as it is
            failed += 1
            notes.append(f'not retargeted ({e}): {src}')
        else:
            reach = pa_retarget.verify(blob, rigs)       # raises if the result does not parse back
            if reach > 160:
                raise SystemExit(f'{src}: a bone {reach:.0f} units from the hips at frame 0')
            worst = max(worst, (reach, src))
        out.append((dst, blob))
    notes.append(f'farthest bone from the hips at frame 0: {worst[0]:.0f} ({worst[1]})')
    seen = set()
    for name, data in atd:
        if name.lower() not in seen:
            seen.add(name.lower())
            out.append((name, data))
    notes.append(f'{len(clips)} clips ({failed} copied unchanged), {len(seen)} AnimTextData files, '
                 f'{len(moves)} subgraphs')
    return out, notes


def check_folders(chosen, vanilla, ours):
    """every graph file and animation folder exists (vanilla archive or ours)"""
    files = {n.lower() for n in vanilla.names} | {n.lower() for n in ours}
    folders = {n.rsplit('\\', 1)[0] for n in files}
    bad = 0
    for _, e in chosen:
        for s, d in e:
            p = 'meshes\\' + zstr(d).lower()
            if s == b'SGNM' and p not in files or s == b'SAPT' and p not in folders:
                print('MISSING', zstr(d))
                bad += 1
    return bad


def main():
    import ba2
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default=GAME_DATA, help='the game Data folder (Fallout4.esm, Fallout4 - Animations.ba2)')
    ap.add_argument('--out', default=os.path.join(HERE, 'build'))
    ap.add_argument('--esp-only', action='store_true', help='human clips for all entries, no archive (old build)')
    a = ap.parse_args()
    t0 = time.time()
    plugin, chosen, before, moves = build(os.path.join(a.data, 'Fallout4.esm'), not a.esp_only)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, PLUGIN), 'wb') as f:
        f.write(plugin)
    by = {}
    for (group, name), e in chosen:
        by.setdefault(group, []).append(f'{name} ({"1st" if is_first_person(e) else "3rd"})')
    for g, items in by.items():
        print(f'{g}: {len(items)} entries: ' + ', '.join(items))
    print(f'PowerArmorRace Subgraph Data: {before} -> {before + len(chosen)}; {len(plugin)} bytes -> {PLUGIN}')
    vanilla = ba2.Reader(os.path.join(a.data, 'Fallout4 - Animations.ba2'))
    files = []
    if moves:
        files, notes = build_animations(vanilla, moves)
        for n in notes:
            print(n)
        size = ba2.write(os.path.join(a.out, ARCHIVE), files)
        print(f'{ARCHIVE}: {len(files)} files, {size / 1e6:.1f} MB')
    bad = check_folders(chosen, vanilla, [n for n, _ in files])
    print('graphs and animation folders:', 'all present' if not bad else f'{bad} missing')
    print(f'done in {time.time() - t0:.0f} s')
    if bad:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
