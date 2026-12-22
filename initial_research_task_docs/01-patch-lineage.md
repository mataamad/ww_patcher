# Patch and version lineage

## 1. Original retail release (2000)

The retail CD executable predates all fixes discussed here. It retains the original ability to click away from a guild while a guildmaster is processing dialogue, but also retains the original crashes and quest-state problems.

The retail executable is present in the local Disc 1 CloneCD image at `/D6RUN/DEEP6.EXE;1` and can be extracted without installing the game. It is 2,299,815 bytes, has SHA-256 `43e9d16ccbba7d617c5484b32cbf7f25e047882860d081e792e9033a7f5de708`, PE timestamp `0x39a7efe6`, image base `0x00400000`, and entry-point RVA `0x001ab468`. Its exact function-aware differences from Patch 1.00 still need to be mapped.

## 2. Heuristic Park unofficial/beta Patch 1.00 (8 December 2000)

Although made by Heuristic Park, this was explicitly described as unofficial, beta, and unsupported by Activision. The archive is normally named `wwpatchv1_0.zip`.

Contents inspected:

| File | Size |
|---|---:|
| `deep6.exe` | 2,304,147 bytes |
| `D6ITEM.DAT` | 243,672 bytes |
| `GMDATA.PAK` | 175,514 bytes |
| `ttoada.l2n` | 4,090 bytes |
| `ttoada.nvs` | 4,140 bytes |
| `WWPATCH-README.doc` | 27,648 bytes |
| `WWTechHelp.doc` | 37,376 bytes |

This is the patch that introduces the guild input suppression. See [02-heuristic-patch-notes.md](02-heuristic-patch-notes.md).

No later Heuristic Park supplemental patch was found.

## 3. Ross Ridge's Unofficial W&W Graphics Patch 1.0 (2005; mirror dated 4 January 2006)

This is a separate executable patcher, currently mirrored as `W&WGraphicsPatch.zip`. It:

- fixes Direct3D capability detection, particularly for ATI Radeon hardware;
- fixes access to a DirectDraw Z buffer while it is unlocked;
- adds 1280×960 and 1280×1024 modes;
- uses exact 2× scaling of the 640×480 interface at those modes.

It requires the Heuristic Park Patch 1.00 `deep6.exe`. Its embedded description explicitly says it will not work with the original version.

It changes no quest or guild logic. See [07-ross-ridge-patcher-analysis.md](07-ross-ridge-patcher-analysis.md).

## 4. Town AVI XP fix (Ludmeister, 2012)

This is a six-file replacement set for the town hub and mask videos, re-rendered using VirtualDub 1.6.15. Its purpose is to restore town interaction on Windows XP and later when the original AVI codec/rendering path fails.

The inspected archive contains six AVIs, each exactly 33,571,348 bytes:

- `townhub1.avi`, `townhub2.avi`, `townhub3.avi`
- `townmsk1.avi`, `townmsk2.avi`, `townmsk3.avi`

This fix should not be needed in a genuine Windows 98 environment unless a separate AVI problem is observed.

## 5. Ludmeister's Mod 1.0 and 1.1 revision 1

This is a gameplay modification, not a conservative compatibility patch. It alters class skill access, magic disciplines, skill points per level, items, enchantability, monster equipment, spawn rates, experience curves, and some monster attacks. It also removes the CD check in its modified executable.

It is outside the initial reverse-engineering goal and should be kept separate from the bug-fix lineage.

## 6. GOG 1.0b (2018)

GOG's initial build was labelled **1.0b**. Multiple GOG users compared its files and readmes and reported that it contains the Heuristic Park Patch 1.00. The label “1.0b” appears to mean the beta-patched base release, rather than a separate patch numbered 1.0b by Heuristic Park.

## 7. GOG 1.0b hotfix1 (10 September 2018)

Published changes:

- reduced mouse cursor lag;
- fixed inability to enter certain buildings.

## 8. GOG 1.0b hotfix2 (19 September 2018)

Published changes:

- reduced mouse cursor lag again;
- fixed the Gareth encounter not appearing.

The current known GOG offline installer/build listing is `1.0b hotfix2`. No subsequent public gameplay hotfix was found.

## Compatibility matrix

| Installation | Original guild clicking | Original bug fixes | GOG hotfixes | 1280 modes via Ross patch |
|---|---:|---:|---:|---:|
| Retail CD, unpatched | Yes | No | No | No; Ross patch refuses it |
| Retail + Heuristic 1.00 | No during protected sequences | Yes | No | Yes |
| Retail + Heuristic 1.00 + Ross | No during protected sequences | Yes | No | Yes |
| GOG 1.0b | No during protected sequences | Yes | No | Possibly, if exact expected bytes match |
| GOG hotfix2 | No during protected sequences | Yes | Yes | Reported problematic; verify exact bytes before writing |

“No” in the guild column means input is suppressed only while the guildmaster performs the protected quest/role sequence, not that the player can never leave the guild.
