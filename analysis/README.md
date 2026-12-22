# Analysis artifacts

Human-readable reverse-engineering output. It began with the guild/shop input-lock work and has since grown to cover several subsystems (dialogue display, the render/present pipeline, save/load, level-up, quests, …); each has its own subfolder and/or numbered doc. Everything here is derived read-only from `exe_variants/deep6-hp-patch-1.00.exe` (the GOG hotfix2 image is identical across all of this code) and is regenerable.

**Subsystem folders:** `gm-script-vm/` (dialogue bytecode VM), `gareth-cutscene/` (the opening scene), `save-load/`, `levelup/`, `quests/`, `traits/`, `render-glitch/`.

**Central cross-subsystem references (start here for engine-wide facts):**
- [`decompiled/globals.h`](decompiled/globals.h) — the one map of named globals: input-gate state, **and** the cross-subsystem dialogue-display / render-present / input-cursor globals reused by many patches.
- [`data/key-functions.md`](data/key-functions.md) — curated address list of the load-bearing reversed functions (dialogue, render/draw, input, audio) with call conventions.
- [`save-load/notes/render-present-pipeline.md`](save-load/notes/render-present-pipeline.md) — "I drew to the screen but nothing shows": the canvas / 3D-occlusion / dirty-flag rules for a VISIBLE draw.

## Layout

| Folder | Contents | Source |
|---|---|---|
| `disassembly/` | Annotated linear disassembly of the curated functions. Known globals are tagged inline (`; read/write g_name`) and every direct call is resolved to its recovered symbol (`; -> Callee_`). | generated |
| `decompiled/` | Hand-written C reconstructions with named functions/variables and confidence tags. Built by reading the listings in `disassembly/`, which are not in the repo but can be regenerated. | hand-authored |
| `data/` | Machine-readable evidence + curated references: the gate global cross-reference, the 35 gate call sites, the reward call graph, the **GM script opcode table** (`gm-opcodes.md` — see [../15-gm-script-engine-and-gmdata-format.md](../15-gm-script-engine-and-gmdata-format.md)), and **`key-functions.md`** (central address list, cross-subsystem). | generated + curated |

## How to read `decompiled/`

These are **reconstructions for reading, not buildable code**. They name the logic and globals and explain the reasoning; they reference addresses and the raw listings so every claim is checkable. Confidence is tagged throughout:

- `[C]` **confirmed** — follows directly from the disassembly/logic.
- `[I]` **inferred** — follows from the recovered names of the functions that write a global (strong, but not a runtime watch).
- `[G]` **guess** — plausible but unverified; a Phase 3 runtime question. Do not treat `[G]` as settled.

Start with `decompiled/globals.h` (the named state), then `decompiled/input-gate.c` (the gate itself — the core result), then `decompiled/dialogue-lock.c` (how the lock is armed/released). For the reward machinery read `decompiled/reward-engine.c` (the GM action queue, the script engine, and gold-as-inventory) alongside [../14-guild-reward-system-architecture.md](../14-guild-reward-system-architecture.md), then `decompiled/reward-paths.c` (quest turn-in and Role Ascension). The disassembly categories are `gate-`, `dialogue-`, `gmqueue-`, `gold-`, and `reward-`.

## The one-paragraph result

The shared gate `CheckBlockInput_` is a **dialogue/reply lock timed by a 500-unit frame countdown**. It reads only dialogue/UI/timer state — never any reward, XP, gold, journal, rank, or quest global — so it cannot distinguish an ordinary no-reward visit from a reward commit. That is why ordinary guild visits are slow. The patch leaves that lock alone and finishes the lines sooner instead (skip buttons, see [../16-dialogue-skip-patch-and-wild-npc-handoff.md](../16-dialogue-skip-patch-and-wild-npc-handoff.md)); the full reward/quest architecture (and the corrected non-atomicity finding) is in [../14-guild-reward-system-architecture.md](../14-guild-reward-system-architecture.md).

## Regenerating

```
python scripts/dump-analysis-artifacts.py      # rebuilds disassembly/ and data/
```

The disassembly and data files are produced by [../scripts/dump-analysis-artifacts.py](../scripts/dump-analysis-artifacts.py) (auto-locates the bundled Capstone; modifies no executable). The `decompiled/` C files are maintained by hand; if the listings change, update them to match.

## Caveats

- Derived function bodies run from one recovered code-symbol to the next, so a listing may include trailing alignment padding (e.g. a final `lea eax,[eax]` / `nop`).
- Global names in `decompiled/globals.h` carry `[C]/[I]/[G]` tags; the `[G]` ones (e.g. `g_gmTimer`, `g_replyDirty`) are placeholders pending runtime confirmation.
- Per-PC field offsets inside the large character record (base `0x0065F220`, stride `0x27F8`) are only partially mapped; completing that map is Phase 3 work.
