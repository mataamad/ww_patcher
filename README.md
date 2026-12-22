# Wizards & Warriors (2000) reverse engineering

Notes, tools and patches for the PC game *Wizards & Warriors* (Heuristic Park, 2000), aimed at the GOG version on
Windows 11. The game's exe is called `deep6.exe`, so "deep6" turns up everywhere.

This is a working repo, not a polished one. Most of the code and docs were written with AI agents, so
check anything important against the exe.

**No game files are included**, and neither are the disassembly, the Ghidra output or the data dumps. You supply the
exe from your own copy and the scripts regenerate the rest.

## Setup

You need Windows and Python 3.10 or newer.

1. Copy your unpatched GOG `deep6.exe` to `exe_variants/deep6-gog-1.0b-hotfix2.exe`.
   [exe_variants/README.md](exe_variants/README.md) has the hash to check it against.
2. Install the Python libraries:

   ```powershell
   pip install capstone==5.0.9 pefile==2024.8.26 keystone-engine==0.9.2 pytest
   ```

3. Check that it works. This rebuilds the patched exes and compares their hashes:

   ```powershell
   python tests/golden.py --check
   ```

## Patch the game

```powershell
python scripts/apply-merged.py exe_variants/deep6-gog-1.0b-hotfix2.exe --output deep6-merged.exe
```

Copy the result into your game folder next to `deep6.exe` and run it. The original is not touched.

| feature | what it does |
|---|---|
| `quicksave` | F8 saves to the last slot, F9 loads it (not in towns) |
| `spell-keep` | each character's recent spells survive entering towns, changing maps and loading |
| `dialogue-skip` | SKIP buttons for wild NPCs, shops, guilds and Gareth's Dream; SPACE also skips in shops and in the wild |
| `cutscene-anim` | Gareth gestures as often as in the retail game |
| `skillscroll` | scroll buttons on the level-up skill list and the character sheet |
| `serpent-height` | the party can climb out of the flooded tunnel at the bottom of the Serpent Temple |
| `refocus` | repaints the screen when you switch back to the game |

Use `--only quicksave,skillscroll` to pick some of them. The scroll buttons are plain triangles unless you copy the
four files in `skill-scroll/assets/config/` to the game's `config` folder.

**Not fully tested.** The current combined build passes the offline tests but has not been played through. Back up your saves.

Two more patches change your `GMDATA.PAK` instead of the exe: [intro-skip/](intro-skip/README.md), and
`scripts/apply-quest-fix.py`, which fixes two guild quests you can't otherwise get.

## Regenerate the disassembly and decompiled C

```powershell
python tools/fetch-tools.py
python scripts/ghidra_dump.py
```

The first command downloads about 780 MB (Ghidra, a JDK and NSIS) into `tools/`. The second writes one `.asm` and one
`.c` file per function, about 4,900 of each (it took 2.5 minutes here), sorted by original source file:

| output | contents |
|---|---|
| `analysis/disasm/<module>/<name>.asm` | annotated disassembly |
| `analysis/decompiled/auto/<module>/<name>.c` | Ghidra's C |
| `analysis/auto-corpus-INDEX.tsv` | list of all functions |
| `analysis/symbols.sqlite` | functions, calls and global references |

Names come from the debug info left in the game's exe, plus the hand-written types, prototypes and comments in
`analysis/ghidra/`. Docs often point into these folders, so generate them before you start reading.

The rest of the generated files:

```powershell
python scripts/dump-borland-overlay.py       # symbol tables
python scripts/dump-analysis-artifacts.py    # annotated listings for the guild and reward code
python scripts/dump-levelup-tables.py        # XP, hit dice and skill tables
python scripts/dump-scripts.py --dump        # dialogue scripts (needs the game installed)
python scripts/dump-data.py census           # list of the game's data files (needs the game installed)
```

The last two look for the game in `C:/Games/Wizards and Warriors`. For a single function, use
`python scripts/disasm.py dis CheckBlockInput_` or `tools/decompile.ps1 CheckBlockInput_`.

## Where things are

| path | contents |
|---|---|
| `14-*.md` to `30-*.md` | one doc per topic, roughly in the order the work was done |
| `FUTURE-PLANS.md` | what is done, what isn't, and ideas |
| `initial_research_task_docs/` | background: patch history, GOG builds, other people's mods |
| `analysis/data/key-functions.md` | the most useful functions, with addresses. **Start here** |
| `analysis/decompiled/*.c`, `globals.h` | hand-written C for the input lock and reward code, and the map of globals |
| `analysis/*/decompiled/*.c` | hand-written C for other topics: level-up, cutscenes, action modes |
| `analysis/*/` | notes per topic: save files, quests, dialogue scripts, rendering, traits |
| `deep6lib/` | shared Python: exe parsing, debug info, assembler wrapper, dialogue script decoder |
| `scripts/` | `apply-*` are patches, `dump-*` extract things, the rest are analysis tools |
| `ww_patcher/` | a patcher with on/off features, and a Windows installer for it (prototype) |
| `teleport/`, `serpent-idol-fix/`, `skill-scroll/`, `spell-ready-fix/`, `intro-skip/` | notes and code for single patches |
| `tests/` | build hashes, symbol checks, and a harness that runs the patched code outside the game |

"The owner" in the notes is the person who plays and tests the patches. Version numbers such as "v14" are old test builds,
which are not included.

## Licence

[MIT](LICENSE) for the code and docs in this repo. The game belongs to its owners, and this project has nothing to do
with them.
