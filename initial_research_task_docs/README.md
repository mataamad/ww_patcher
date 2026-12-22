# Wizards & Warriors (2000) research dossier

This folder records research performed on 17–18 July 2026 about the Windows game *Wizards & Warriors* by Heuristic Park. The immediate project goal is to preserve the useful fixes and higher-resolution Direct3D support while reversing the Patch 1.00 change that suppresses town/guild button input during quest processing.

## Documents

- [01-patch-lineage.md](01-patch-lineage.md) — retail, Heuristic Park, Ross Ridge, Ludmeister, and GOG version lineage.
- [02-heuristic-patch-notes.md](02-heuristic-patch-notes.md) — detailed Patch 1.00 notes, including the exact scope of the guild change.
- [03-gog-builds-and-files.md](03-gog-builds-and-files.md) — GOG build chronology and observed manifest differences.
- [04-graphics-and-virtualization.md](04-graphics-and-virtualization.md) — renderer facts and Windows 98 VM recommendations.
- [05-ironworks-archive-map.md](05-ironworks-archive-map.md) — useful Ironworks forum entry points in the Wayback Machine.
- [07-ross-ridge-patcher-analysis.md](07-ross-ridge-patcher-analysis.md) — static analysis of `W&WGraphicsPatch.exe`, including all patch offsets and bytes.
- [08-source-index.md](08-source-index.md) — consolidated live, archived, and direct-download links.
- [11-ludmeister-mod-changes.md](11-ludmeister-mod-changes.md) — characterization of exactly what the Ludmeister gameplay mod changes, from the author's patch notes, with provenance hashes and diff baselines.

The dossier was written before the reverse engineering started. The numbered docs in the main folder are the result of it.

## Most important findings

1. The disliked behavior was introduced by Heuristic Park's developer-made but unofficial/beta **Patch 1.00**, dated 8 December 2000. It is not a distinct “1.02b community patch.”
2. GOG's base label **1.0b** represents a distribution containing that Patch 1.00. The current known GOG build is **1.0b hotfix2**.
3. Patch 1.00 intentionally ignores player button clicks while a guildmaster is checking quest completion, assigning quests, or processing Role Ascension.
4. Ross Ridge's graphics patch requires the Heuristic Park Patch 1.00 executable. It explicitly refuses the original retail executable.
5. Ross Ridge's patcher is unusually easy to inspect: it contains three plain byte-patch tables. All offsets and values are recorded in [07-ross-ridge-patcher-analysis.md](07-ross-ridge-patcher-analysis.md).
6. The Patch 1.00 `deep6.exe` still contains extensive compiler/debug strings, including the original source path `D:\d6\work\guild.c` and many guild function names. This should materially improve the reverse-engineering process.
7. The original retail `deep6.exe` is present in the local Disc 1 CloneCD image at `/D6RUN/DEEP6.EXE;1`; it can be extracted without installing the game.
8. The local collection contains both Ross Ridge Version 1.0 patcher builds. Their executable hashes differ, but their 42 target patch entries are identical.
9. The Ludmeister mod ships **three** data files (`D6ITEM.dat`, `D6MONS.DAT`, and the previously unlisted `D6TRLIST.DAT`) plus a modded `deep6.exe`. Per its own patch notes it is almost entirely balance/content, has no purely cosmetic changes, and bundles SoftBeard's No-CD fix. All pre-mod diff baselines are held locally. See [11-ludmeister-mod-changes.md](11-ludmeister-mod-changes.md).

## Reusable scripts

Investigation scripts live in [scripts](../scripts), separate from the Markdown dossier.

## Evidence policy

- “Verified” means observed in an original downloaded archive, executable, GOG manifest, or the publisher/distributor release notes.
- “Reported” means supported by forum comparisons but not independently reproduced against a locally owned GOG installer.
- “Hypothesis” marks a proposed reverse-engineering direction that still requires retail and/or GOG binaries.

Do not distribute modified game executables. Prefer a small patcher that verifies the input hash or exact original bytes before writing changes.
