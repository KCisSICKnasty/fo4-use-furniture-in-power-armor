# Power Armor Furniture (рабочее название)

Мод для Fallout 4: в силовой броне можно пользоваться мебелью — сидеть на стульях, скамьях (в том числе
церковных и у столов для пикника), диванах и табуретах, спать в кроватях и спальниках, работать за
верстаками (оружие, броня, химия), готовить (костёр, вертел, плита, котелок) и пользоваться терминалом за
столом со стулом.

Один плагин `PowerArmorFurniture.esp`, ESL-флаг (ESPFE, не занимает слот), мастер — только `Fallout4.esm`.
Подходит для OG 1.10.163, NG 1.10.984 и AE 1.11.191: запись `PowerArmorRace` в этих версиях одинакова
(отличается лишь порядок 28 атак). Несовместим с другими модами, которые меняют `PowerArmorRace`
(побеждает тот, что ниже в списке).

## Как устроено

Движок пускает расу к мебели, только если в Subgraph Data расы есть строка с ключевым словом этой мебели
(`STKD`). Нет строки — `PlayerCharacter::ActivateReference` → `InteractionUtils::CollectInteractionData`
ничего не находит для расы силовой брони, пробует человеческую и выводит `sPADisallowed`
«Это действие невозможно совершить в силовой броне» (разобрано по коду 1.10.163 и перехватом Frida
в запущенной игре). Своих анимаций для такой мебели у силовой брони нет, поэтому плагин берёт ванильные
человеческие строки: из `HumanRaceSubGraphData` (00166729) все строки без ключевых слов актёра, роль 2
(мебель), 3-е и 1-е лицо, с ключевыми словами из списка `KEYWORDS` в `build_pa_furniture.py`, и добавляет
их к ванильной `PowerArmorRace` (0001D31E): 127 → 159 строк.

| Группа | Ключевые слова |
|---|---|
| сидение (21 строка) | `AnimFurnChairSitAnims`, `AnimFurnPraying`, `AnimFurnPicnicTable`, `AnimFurnChairWithTable`, `AnimFurnChairWithRadio`, `AnimFurnCouch`, `AnimFurnBarStool`, `AnimFurnStoolWithBar`, `AnimFurnEatingNoodles`, `AnimFurnGroundSitAnims`, `AnimFurnGroundSitSadAnims`, `AnimFurnNewspaperSitting` |
| сон (2) | `AnimFurnBedAnims`, `AnimFurnFloorBedAnims` (спальники) |
| работа (9) | `AnimFurnWorkbenchWeapons`, `AnimFurnWorkbenchArmorA`, `AnimFurnWorkbenchChemistryA`, `AnimFurnWoodCookingFire`, `AnimFurnWorkbenchCookingSpit`, `AnimFurnWorkbenchCookingStove`, `AnimFurnCookingGroundPot`, `AnimFurnDeskTerminalWithChair` |

Всё, на чём в базовой игре и шести дополнениях может сидеть человек (168 видов мебели), теперь доступно и в
силовой броне. Намеренно не добавлены: кресла парикмахера и хирурга (смена внешности), лежак Памяти и
капсулы виртуальной реальности (сюжетные сцены), криокапсулы, кресла-экстракторы Института и кресло с
дзета-лучом (Nuka-World), маркеры сцен для NPC.

Анимации человеческие, броня крупнее человека, поэтому возможны провалы в сиденье и руки в стороне от тела.

## Сборка и установка

```
python build_pa_furniture.py
```

Читает `D:\Games\Fallout 4\data\Fallout4.esm`, пишет `build\PowerArmorFurniture.esp` и проверяет, что все
графы и папки анимаций есть в `Fallout4 - Animations.ba2` (ключи `--esm`, `--ba2`, `--out`).
Установка — скопировать плагин в `Data` и включить; при закрытой игре.

## История

- 2026-12-20: собран и поставлен в основную игру (`D:\Games\Fallout 4`) вместо `UnrestrictivePowerArmor.esp`
  (тот выключен в Plugins.txt и возвращён к оригиналу, копии списков — `*.bak-<дата>`). Предшественник —
  личный патч чужого мода в `..\fo4-upa-sit` (на Nexus его выкладывать нельзя: автор не дал разрешений).
  Этот плагин собран только из `Fallout4.esm`.
- 2026-12-20: проверен в dev-игре (профиль MO2 «PA Furniture Test», UPA выключен, `tools\make_dev_profile.py`), отель «Рексфорд»: в силовой броне сел на шезлонг `NPCChaiseMemoryLoungeSit01` и диван `NpcCouchFederalistSit01` — перехват: для расы силовой брони найдено по 5 взаимодействий. Виктор: «всё работает». Предмет, поставленный `placeatme`, встаёт под игрока (расстояние и направление консоль не берёт) и уходит в землю — без подсказки «Сесть»; проверять на настоящей мебели.
