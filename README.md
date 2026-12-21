# Use Furniture in Power Armor (Sit - Sleep - Craft)

A Fallout 4 mod: use furniture without leaving your power armor. Sit on chairs, benches (church pews and picnic
tables too), couches and stools; sleep in beds and sleeping bags; work at the weapons, armor and chemistry
workbenches; cook (campfire, spit, stove, ground pot); use a desk terminal with a chair; lie in the Memory Den
loungers (the quest memories included); drink from water pumps.

[Русская версия](README.ru.md)

- One ESL-flagged plugin (`UseFurnitureInPowerArmor.esp`, takes no load order slot) and its archive
  (`UseFurnitureInPowerArmor - Main.ba2`). Master: `Fallout4.esm` only.
- Works on the original game (1.10.163), Next-Gen (1.10.984) and Anniversary (1.11.x): the `PowerArmorRace`
  record is the same in all three (only the order of its 28 attacks differs).
- Not compatible with other mods that edit `PowerArmorRace` (the one lower in the load order wins).
- Power armor from mods works too: `PowerArmor::SwitchToPowerArmor` always gives the wearer the race of the
  `PowerArmorRace` default object, whatever pieces are on the frame. Furniture from mods works if it uses the
  vanilla furniture keywords (the table below).

## How it works

The engine lets a race use a piece of furniture only if the race's Subgraph Data has an entry with the furniture's
keyword (`STKD`). With no such entry `PlayerCharacter::ActivateReference` -> `InteractionUtils::CollectInteractionData`
finds nothing for the power armor race, tries the human race and shows `sPADisallowed` "You can't do that while in
Power Armor" (traced in the 1.10.163 code and live with Frida). Power armor has no animations of its own for this
furniture, so the plugin copies the vanilla human entries: every `HumanRaceSubGraphData` (00166729) entry without
actor keywords, role 2 (furniture), 3rd and 1st person, whose target keywords include one of `KEYWORDS` in
`build.py`, appended to the vanilla `PowerArmorRace` (0001D31E): 127 -> 164 entries.

| Group | Keywords |
|---|---|
| sit (21 entries) | `AnimFurnChairSitAnims`, `AnimFurnPraying`, `AnimFurnPicnicTable`, `AnimFurnChairWithTable`, `AnimFurnChairWithRadio`, `AnimFurnCouch`, `AnimFurnBarStool`, `AnimFurnStoolWithBar`, `AnimFurnEatingNoodles`, `AnimFurnGroundSitAnims`, `AnimFurnGroundSitSadAnims`, `AnimFurnNewspaperSitting` |
| sleep (2) | `AnimFurnBedAnims`, `AnimFurnFloorBedAnims` (sleeping bags) |
| lounge (3) | `AnimFurnMemoryLounge`, `AnimFurnMemoryLoungeInstantEnter` (Memory Den) |
| work (11) | `AnimFurnWorkbenchWeapons`, `AnimFurnWorkbenchArmorA`, `AnimFurnWorkbenchChemistryA`, `AnimFurnWoodCookingFire`, `AnimFurnWorkbenchCookingSpit`, `AnimFurnWorkbenchCookingStove`, `AnimFurnCookingGroundPot`, `AnimFurnDeskTerminalWithChair`, `AnimFurnWaterPump` (drinking) |

All 168 kinds of furniture a human can sit on in the base game and the six DLCs are covered. Notes (checked in
the game 2026-12-21, in power armor, with a Frida trace of `PlayerCharacter::ActivateReference`):

- Memory Den: the quests let the player activate the lounger and then put the player into it by script
  (`Activate(player, True)`, `MQ202`, `FFGoodneighbor01`); the way back is the "instant enter" lounger (`MQ203Script`,
  fixed waits). With the entries the memories can be visited in power armor. Getting out of the armor inside a memory
  leaves the frame in the memory cell.
- Water pumps: drinking works in power armor (`AnimFurnWaterPump`, 1st and 3rd person).
- Not usable by the player even without power armor, so left out: Cait's chair in Vault 95 (`AnimFurnExtractorChair`:
  no activation reaches the engine; the Hubologists' Zeta ray chair has the same keyword, not checked), the Vault 111 cryo pods after the prologue
  (the frozen ones block activation in `CryopodPostWarScript`, the player's own pod refuses it too).
- The Creation Club VR pods use the Memory Den keyword, but their script refuses the player in power armor by itself
  (`VRWorkshopLoungerTravelScript.CanPlayerEnterPod`, `IsInPowerArmor()`).
- Left out: the barber and surgeon chairs (`AnimFurnBarberChair`): they open the face editor while the player's race is
  the power armor race; NPC-only markers and scene furniture.

### Animations

The human clips played on the power armor rig move the wrong bones: both rigs share bones 0..91 by index, but the
human 92..94 (`L_RibHelper`, `R_RibHelper`, `CamTarget`) are the power armor's `Back_Armor`, `Tank_Armor` and
`Pauldron_Armor` (the shoulder plates flew 90 units off with the camera target), the clips carry human bone lengths
(shins 32 units instead of 52) and the bind orientations of the rigs differ (thigh 72 degrees, foot 89). So for the
3rd-person entries the build retargets the clips to the power armor rig (`tools/pa_retarget.py`), editing the
spline control points of the vanilla `hkaSplineCompressedAnimation` data (`tools/hkanim.py`), no resampling:

- rotation: each power armor bone points where the human bone points and keeps its own roll (the twist part of the
  bind offset, `L_pa = T_parent^-1 * L_human * T_bone`, exact on the control points);
- translation: power armor bone lengths; the hips, the camera and the camera target lifted by the power armor's
  extra hip height (20.5 units), so the feet stay on the floor and the 3rd-person camera is not inside the helmet;
- the rib helper tracks hold the back plate and tank at rest; the camera target track is rebound to the power
  armor's `CamTarget`.

The copies go to `Actors\PowerArmor\Animations\UseFurniture\...` and the entries' animation folders (`SAPT`) point
there, so humans keep the vanilla clips. Each moved subgraph gets its `Meshes\AnimTextData` files
(`tools/animtext.py`): the subgraph id is `BSCRC32(SAPT) << 32 | BSCRC32(lower(SGNM))`, with several folders joined
by `|` and lower-cased (`BSSubBehaviorUtils::CreateID`; checked on all 2601 human entries). 1st-person entries keep
the human clips.

Power armor is bigger than a human: on some chairs it sinks into armrests or sits a little above the seat.

Beds: the game never lays the player down in a bed, in power armor or not. For the player `TESFurniture::Activate`
opens the sleep menu at once (`SleepWaitMenu::ToggleOpenSleepWaitMenu`), and sleeping (`PlayerCharacter::Sleep`)
does not use the furniture. The bed entries are needed so that the menu opens instead of the "can't do that" message.

## Building

```
python build.py [--data "<game>\Data"] [--out build]
```

Reads `Fallout4.esm` and `Fallout4 - Animations.ba2` from the game's `Data` folder and writes
`build\UseFurnitureInPowerArmor.esp` and `build\UseFurnitureInPowerArmor - Main.ba2` (version 1 general archive,
`tools/ba2.py`). Nothing from the game is stored in this repository: the archive is made from your own game files.
`python tools/package.py 1.0.0` makes the release zip. `tools/make_dev_profile.py` sets up the MO2 test profile, `tools/gen_banner.py` makes the Nexus header from screenshots in `images/`.

## License

[The Unlicense](LICENSE) (the code). The archive the build makes holds data derived from Bethesda's game files.
