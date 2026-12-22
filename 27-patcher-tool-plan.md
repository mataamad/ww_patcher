# 27 — Standalone patcher tool (`ww_patcher.exe`) — plan

Status: **the core works**. [ww_patcher/](ww_patcher/README.md) lets you pick features one by one, on the GOG 1.0b hotfix2 exe,
with a backup. There is a Python version and a small Windows installer without Python. Still only planned: other game
versions, applying 1.0b, and Ross's and Ludmeister's patches. What follows is the original plan from July 2026, kept for
those parts.

---

## 1. Product summary

A single `ww_patcher.exe` (Windows GUI) that:

1. points at a user's installed W&W folder and **identifies** their `deep6.exe` state;
2. **applies the 1.0b patch** if the user is still on unpatched retail (bundled, see §5 — it is a
   5-file overlay, not exe-only);
3. lets the user **tick which of our fixes** to include (quicksave, spell-memory, wild-NPC skip,
   Gareth skip, cutscene-anim restore, shop skip, skill-scroll; the current list is in `ww_patcher/layout.py`);
4. optionally guides the user through **Ross's resolution patch** and **Ludmeister's mod** via a
   download-and-place modal (their files are *not* bundled — see §7);
5. **backs up** the original `deep6.exe` and **writes the patched exe in place**.

Target users: not just the owner's GOG/no-CD setup — anyone on a 1.0b-family install (retail+1.0b,
GOG 1.0b/hotfix1/hotfix2, Ross, or Ludmeister variants).

**Platform target (owner requirement, 2026-07-21):** the patcher *itself* must run on **Windows XP
(firm floor)** and, if feasible, **Windows 98 (best-effort)**, on era hardware — owner's words:
*"i want it to be able to run on winows xp and maybe even windows 98 os and era hardware probably if
possible."* This is a hard constraint on the **client** toolchain and **rules out the
modern-Python / PyInstaller / keystone stack** (Python 3.6+ dropped XP; Python 3 never supported 98;
keystone won't load there). It splits the tool into a modern **dev-side manifest compiler** and a
dependency-free **native client patcher** — see the reworked §11.

> Filename note: the user calls it `w&w_patcher.exe`. `&` is legal in a Windows filename but is a
> pain in PowerShell/paths. Recommend shipping it as **`ww_patcher.exe`** (source `ww_patcher.py`)
> and, if desired, a display name "W&W Patcher" in the window title / installer metadata.

---

## 2. Key finding — the version landscape (read this first)

I initially assumed the scary version of this problem ("every base has a different code layout").
It's **mostly not that**, but there are two real complications the plan has to handle. From
[01-patch-lineage.md](initial_research_task_docs/01-patch-lineage.md),
[02-heuristic-patch-notes.md](initial_research_task_docs/02-heuristic-patch-notes.md),
[07-ross-ridge-patcher-analysis.md](initial_research_task_docs/07-ross-ridge-patcher-analysis.md),
[11-ludmeister-mod-changes.md](initial_research_task_docs/11-ludmeister-mod-changes.md) and
[exe_variants/README.md](exe_variants/README.md):

| Base exe | Bytes | SHA-256 (short) | PE ts | Notes |
|---|---:|---|---|---|
| retail disc1 (**1.0a**) | 2,299,815 | `43e9d16c…` | `0x39a7efe6` | **different file** — Ross refuses it; needs 1.0b first |
| HP Patch 1.00 (**retail + 1.0b**) | 2,304,147 | `0bd07696…` | `0x3a30f7f3` | has CD check; pre-GOG-hotfix |
| GOG 1.0b **hotfix2** (**our canonical base**) | 2,304,147 | `bff2964a…` | `0x3a30f7f3` | No-CD; what `apply-merged` targets |
| HP 1.00 + Ross (800/960/1024) | 2,304,147 | `06ca4d2e…` / `20040f45…` / `0c1a4dc0…` | `0x3a30f7f3` | HP + 42 D3D/resolution byte-edits |
| Ludmeister 1.1 + Ross (960/1024) | 2,304,147 | `497525af…` / `49bfcf3e…` | `0x3a30f7f3` | HP-derived + gameplay rules + No-CD |
| cracked HP 1.00 | 2,304,147 | `16538dd6…` | `0x3a30f7f3` | HP + No-CD only |

**The good news:** every 1.0b-family exe is the same 2,304,147-byte image with the same link
timestamp. The community patches (Ross, Ludmeister, cracked) are *small* byte deltas on top. Our
D6PATCH caves live in an appended RWX section at VA `0xdd0000` and our BEGTEXT hook sites are in
game-logic/render/dialogue code — regions the resolution/No-CD deltas don't touch. So our fixes
should apply at identical offsets across the whole family.

**The two complications the plan must handle:**

1. **"Most recent GOG" ≠ "retail + 1.0b".** GOG hotfix1 (enter-buildings, cursor lag) and hotfix2
   (Gareth encounter, cursor lag) changed **code**, and hotfix2's "Gareth encounter" fix in
   particular is *near code our Gareth/cutscene features hook*. HP-1.00 (retail+1.0b) is therefore
   **not byte-identical** to our canonical GOG-hotfix2 base. We cannot assume our hooks assert-pass
   on HP-1.00 without checking. → **normalize to the canonical code image first** (§6), and
   **verification task V1 (§12) must run before any code is written.**
2. **"Applying 1.0b" is a 5-file overlay, not an exe patch.** The HP Patch 1.00 archive
   (`wwpatchv1_0.zip`) ships `deep6.exe` + `GMDATA.PAK` + `D6ITEM.DAT` + `ttoada.l2n` + `ttoada.nvs`
   (plus readmes). Several quest fixes live in the data files, not the exe. Patching only the exe
   would leave a half-patched install. → §5.

---

## 3. What already exists (we reuse, not rebuild)

| Need | Existing asset |
|---|---|
| Feature toggles | [apply-merged.py](scripts/apply-merged.py) `FEATURES` list + `--only a,b,c` — already modular per feature, shared render/voice/present dispatchers, bump allocator, hard SHA gate + per-hook original-byte asserts that abort on collision/double-patch |
| Base fingerprinting | the table in §2 and `deep6lib/files.py` |
| Ross resolution | all 42 patch entries are listed in [07-ross-ridge-patcher-analysis.md](initial_research_task_docs/07-ross-ridge-patcher-analysis.md) |
| Section append + PE plumbing | `deep6lib` (`pe`, `patch`, `asm`, `primitives`) + `deep6lib/pe.py` |
| Verification | `scripts/verify-build.py` (structure) + `tests/golden.py --check` (byte-identity) + the per-hook asserts |
| Safe write | `apply-merged.py` `_atomic_write` (temp + fsync + rename) |

These Python assets stay **dev-side**: they compile a patch **manifest** on a modern machine (§11a).
The program end users run is a **separate, dependency-free native client** (§11b) that applies that
manifest with deterministic byte I/O — no Python, no keystone. So the work splits into a shared
design (detect / normalize / orchestrate), a dev-side manifest compiler (reuses the Python above),
and a portable client.

---

## 4. Architecture — a verified transform pipeline

Same discipline as our golden/verify workflow: fingerprint → transform in a fixed order → verify →
write, with loud aborts on any surprise.

```
INPUT: <game folder>\deep6.exe  (+ data files)
  │
  1. DETECT      fingerprint deep6.exe (SHA + PE meta + probe bytes) → classify:
  │              retail-1.0a | HP-1.00 | GOG(-hotfix1/2) | +Ross{res} | +Ludmeister
  │              | cracked | already-D6PATCH'd | UNKNOWN
  │
  2. PREREQ 1.0b if retail-1.0a: apply the bundled HP-1.00 overlay (§5), backing up the 5 files
  │              → now HP-1.00 (retail + 1.0b, CD check still present)
  │
  3. NORMALIZE   bring the exe CODE to the canonical GOG-hotfix2 image our features target (§6):
  │              GOG-hotfix2 → no-op; HP-1.00/Ross/Ludmeister → apply hotfix1+2 code deltas
  │              (list produced by V1). Leaves CD-check / gameplay-rule bytes alone.
  │
  4. RESOLUTION  [optional] modal → user downloads Ross patcher, drops it in folder → we read its
  │              tables and apply the chosen mode (none / 800×600 / 1280×960 / 1280×1024) (§7)
  │
  5. FEATURES    apply-merged.build(base, only=<ticked set>) → caves + hooks in the D6PATCH section
  │
  6. VERIFY      verify-build structure + per-hook asserts (always) + golden --check when the
  │              selected set matches a known merged build
  │
  7. WRITE       backup deep6.exe → deep6.exe.bak (once, never clobber an existing .bak),
                 atomic-write the patched deep6.exe in place
```

Ludmeister is handled as an **alternative base**, not a post-step (its modded exe replaces
`deep6.exe` wholesale), so choosing it happens *before* step 3 — see §8.

Ordering safety net: because every feature hook and the Ross table both assert their expected
original bytes, any accidental overlap between steps 3/4/5 aborts the build loudly rather than
producing a silently-corrupt exe.

---

## 5. Applying the 1.0b patch (prerequisite; bundled)

The user asked to bundle 1.0b so it can be applied for users who don't have it. Reality from
[01-patch-lineage.md](initial_research_task_docs/01-patch-lineage.md) §2 /
[02-heuristic-patch-notes.md](initial_research_task_docs/02-heuristic-patch-notes.md): HP Patch 1.00
is a **5-file overlay**:

| File | Bytes | Carries |
|---|---:|---|
| `deep6.exe` | 2,304,147 | guild input-lock, graphics/light, exe-side quest/crash fixes |
| `GMDATA.PAK` | 175,514 | quest-script corrections |
| `D6ITEM.DAT` | 243,672 | item/equipment corrections |
| `ttoada.l2n` | 4,090 | Toad Village area/script |
| `ttoada.nvs` | 4,140 | Toad Village map |

**Recommended implementation:** bundle these 5 files (freely distributed by Heuristic Park via
jeffludwig.com, `?tag=ww-hp-patch-v1.0`; the archive is `wwpatchv1_0.zip`) inside the patcher. When
detection finds retail-1.0a, back up the user's existing copies of those 5 files (`*.bak`) and
overlay the HP versions, exactly as the HP readme's "extract over the installed game directory"
instructs. Verify each written file's SHA against the manifest.

- Only retail-1.0a users need this. GOG installs already **contain** HP Patch 1.00.
- **Redistribution courtesy:** we'd be shipping Heuristic Park's freely-distributed patch. Credit
  Heuristic Park in the About/readme and link jeffludwig.com. If we'd rather not redistribute, the
  fallback is the same download-and-place modal used for Ross/Ludmeister (§7) — but the user's
  stated preference is to bundle 1.0b so it "just works." **Decision point D1 (§13).**
- **Out of scope:** the retail→1.0b step does not add a No-CD crack; a retail+1.0b user still plays
  from their CD. Users wanting No-CD should use the GOG build. We do not bundle or apply any crack
  (keeps us clear of DRM-circumvention distribution).

---

## 6. Normalizing to the canonical code image

`apply-merged.py` hard-asserts base SHA `bff2964a…` (GOG 1.0b hotfix2) and asserts original bytes at
every hook site. To let the tool accept HP-1.00 / Ross / Ludmeister bases, we normalize their
**code** to the hotfix2 image before feature application:

- **GOG-hotfix2:** no-op (already canonical).
- **HP-1.00 / HP+Ross / Ludmeister / cracked:** apply the **hotfix1 + hotfix2 code deltas** so the
  feature hook sites present their expected bytes. This delta is derived by diffing HP-1.00
  (`0bd07696…`) against GOG-hotfix2 (`bff2964a…`) and **subtracting the No-CD bytes** (localizable
  via the crack payload, per [11-ludmeister-mod-changes.md](initial_research_task_docs/11-ludmeister-mod-changes.md)),
  so we apply the compatibility/behavior hotfixes without touching CD-check or gameplay-rule bytes.

Whether this is "a handful of byte-edits" (easy) or something hairier depends entirely on **V1**
(§12). If V1 shows every feature hook site is *already identical* across HP-1.00 and GOG-hotfix2,
normalization for the code the features touch is a no-op and this section collapses to almost
nothing. If not, V1 gives the exact edit list.

**We hold only the two endpoints, not the intermediates (confirmed 2026-07-21).** `exe_variants` has
GOG **hotfix2** (`bff2964a…`, build `51584734082619840`) and retail+1.0b / HP-1.00 (`0bd07696…`) — but
**not** GOG **base 1.0b** (build `51382361886470396`) nor **hotfix1** (build `51559237528377030`). The
hotfix1/hotfix2 change attributions come from GOG's *published notes* ([03-gog-builds-and-files.md](initial_research_task_docs/03-gog-builds-and-files.md)),
not from binaries we can diff. Consequences:
- V1 can only measure the **combined** HP-1.00 → hotfix2 delta (hotfix1 code + hotfix2 code + No-CD +
  any GOG repack). That's fine — we normalize to the hotfix2 end-state regardless, and isolate the
  No-CD bytes using the cracked HP-1.00 (`16538dd6…`) we *do* hold.
- GOG users on a pre-hotfix2 build simply **update** (GOG's current offline installer *is* hotfix2,
  updates are free), so v1 need not reverse-engineer the intermediates — detect + advise "update GOG."
- **Caveat V1 also tests:** we *assume* HP-1.00 == GOG's base-1.0b exe (forum-reported, not
  hash-confirmed here). If GOG repacked the exe, the diff will be large/messy rather than a handful of
  surgical edits — the signal to use **per-family hook variants** instead of delta-normalization.

> Note: `apply-merged` currently gates on the single canonical SHA (with `--force` to override). The
> patcher replaces that gate with the fingerprint+normalize front-end, so by the time
> `build()` runs, the in-memory image is the canonical one and the asserts pass honestly.

---

## 7. Ross resolution patch (download-and-place modal)

Per the user's instruction, Ross's patch is **not bundled** — a modal directs the user to download
it and drop it in the game folder. Ross is a pure graphics/resolution byte patch (42 file-offset
edits, fully catalogued) that changes no quest/guild logic, and its offsets sit in the D3D/mode
region (`0x15e6xx`, `0x17cbxx`, `0x17e3xx`, `0x1806xx`, `0x180axx`) — expected disjoint from our
hooks and the D6PATCH section (confirm in **V2**, §12).

Flow:

1. User ticks a resolution (none / 800×600 / 1280×960 / 1280×1024).
2. Modal: "Download Ross Ridge's Graphics Patch and place `wwpatch10.exe` in this folder," with a
   link (jeffludwig.com `?tag=ww-ross-ridge`) and the expected hash
   (`8ede3fc6…`, the verified 2005 build).
3. Patcher **reads the 42-entry tables from the user-placed patcher** and applies the chosen mode
   itself, so ordering vs our caves stays under our control. (Alternative: just tell the user to run
   Ross's own patcher — also fine since it's disjoint, but reading+applying gives one-click UX.)

This sidesteps redistributing Ross's work while still giving a smooth experience.

---

## 8. Ludmeister mod (download-and-place; base-level; reconciliation is future work)

Ludmeister 1.1 is a **gameplay mod**, not a compatibility patch: it ships a modded `deep6.exe` +
`D6ITEM.dat` + `D6MONS.DAT` + `D6TRLIST.DAT` (skill access, magic disciplines, skill-points-per-level,
spawn rates, XP curves, item/monster rebalance, and SoftBeard's No-CD) — see
[11-ludmeister-mod-changes.md](initial_research_task_docs/11-ludmeister-mod-changes.md). Its exe is
**HP-1.00-derived, pre-GOG-hotfix**.

For v1 the patcher treats Ludmeister as an **alternative base**:

1. Modal directs the user to download Ludmeister 1.1 (jeffludwig.com
   `?tag=ww-mod-v1.1`; archive `Wizards-and-Warriors_Ludmeister-Mod-v1.1.zip`,
   exe hash `497525af…`/`49bfcf3e…`) and apply it (its 4-file replacement).
2. Patcher detects the Ludmeister exe, **normalizes its code** (§6) and applies the ticked features
   on top. The per-hook asserts will flag any conflict between Ludmeister's rule edits and our
   normalization/hooks.

Fully reconciling Ludmeister with the most-recent GOG build (so GOG users get the mod cleanly) is a
**dedicated future goal** — added to [FUTURE-PLANS.md](FUTURE-PLANS.md) — because Ludmeister is
pre-hotfix and its exe-side rule changes need mapping against the hotfix2 code first (ties into the
"map exactly what each patch changes" task already in FUTURE-PLANS, and the large per-PC record map).

**Disabling parts of third-party patches:** the user asked whether features inside Ross/Ludmeister
could be individually toggled. Our own features decompose cleanly (separate `--only` sections).
Ross is coarse (pick a resolution or none). Ludmeister would need its exe-delta decomposed into
attributable components (skill-points vs spawn-rate vs No-CD …) before any per-change toggle — that
is deferred with the reconciliation work, not in v1.

---

## 9. Feature selection (our fixes)

Direct 1:1 map to `apply-merged.py`'s `FEATURES`. GUI = one checkbox per feature, each with a short
blurb (and a screenshot per the FUTURE-PLANS wish):

The list, with labels and descriptions, is in [ww_patcher/layout.py](ww_patcher/layout.py), which also generates the
installer's checkboxes.

The tool calls `apply-merged.build(base_bytes, only=selected_set)` — the exact code path our dev
builds use, so output is identical to a hand-run merge of the same subset. (`intro-skip` stays out:
it's a GMDATA.PAK data patch, not exe code, and would be offered separately if ever wanted.)

---

## 10. Backup & replace (confirmed)

End-user UX (differs on purpose from the dev "never overwrite, versioned names" convention):

- On first run, back up `deep6.exe` → `deep6.exe.bak` (and each 1.0b-overlaid data file → `*.bak`).
  Never overwrite an existing `.bak` (that would destroy the pristine original).
- Always build **from the backed-up pristine base**, not from a possibly-already-patched
  `deep6.exe`. This makes re-running (to change the ticked set) safe and idempotent — detect an
  already-D6PATCH'd exe and silently re-patch from `.bak`.
- Write the result to `deep6.exe` via temp-file + atomic rename (reuse `_atomic_write`).
- Offer a **Restore** action that copies `.bak` back.

---

## 11. Platform target, GUI, and packaging

**Hard constraint (owner):** the client must run on **Windows XP (firm floor)** and **Windows 98
(best-effort)** on era hardware. That kills the first-draft stack: Python 3.6+ dropped XP, Python 3
never supported 98, keystone won't load on 98 / is flaky on XP (and needs Python anyway), and
PyInstaller one-file exes target modern Windows. So the tool splits in two.

### 11a. Dev-side "manifest compiler" (Python, modern machine only)

Reuses everything we have (`deep6lib`, `apply-merged`, keystone) to
**emit a compact, versioned patch manifest as data** instead of writing an exe. keystone runs here,
at *our* build time — **never on the user's machine**. Per supported base, the manifest holds:

- the normalize delta (§6): `(offset, expected, new)` edits;
- the D6PATCH section header + size;
- per feature: its BEGTEXT hook edits `(offset, expected, new)`, its **pre-assembled cave blob** +
  fixed placement offset, and which shared dispatcher(s) it feeds a sub into (+ the sub's offset);
- the 3 shared-dispatcher templates (prologue/tail bytes + an "emit `E8/E9 rel32` per active sub" rule);
- the Ross resolution tables (already catalogued in doc 07);
- the 1.0b overlay file set (names + SHAs; blobs bundled).

**Required refactor:** today `apply-merged` *bump-allocates* cave VAs, so a feature's bytes depend on
what else is selected — the 2⁷-combination problem. Change the manifest layout to a **fixed slot per
feature** so each feature's blob + hooks are **subset-independent**. Then arbitrary toggles compose by
plain concatenation, and the only subset-dependent piece is each shared dispatcher's jump-chain, which
is mechanical (`E8/E9 rel32` per active sub) and needs **no assembler** on the client. (Dev builds can
keep calling `build()` unchanged; this is a new emit-manifest mode + a fixed layout map — task V6.)

### 11b. Client patcher (native, dependency-free, Win98→Win11)

Reads the manifest and does **pure, deterministic byte I/O**: fingerprint/detect → optional 1.0b file
overlay → normalize edits → append D6PATCH section → place selected feature blobs + hook edits → emit
the 3 dispatcher chains from the active subs → optional Ross edits → verify → backup + atomic replace.
No Python, no .NET, no keystone, no runtime.

Two ways to build it (**decision D4, §13**):

- **Recommended — NSIS shell + a tiny C helper.** NSIS (ANSI build) runs Win98→11 and gives
  component **checkboxes**, wizard pages, `MessageBox`+URL modals (the Ross/Ludmeister download-and-place
  step), file backup/copy, and a single self-contained installer **for free** — it's the de-facto way
  retro-game patchers ship. The only custom part, the PE byte-surgery, is a ~15 KB console C helper
  (old MinGW/MSVC toolset, linked against the `msvcrt.dll` that 98 already has) that consumes the
  manifest. Fast to build; UI already solved.
- **Alternative — hand-rolled Win32 C.** One monolithic ~30–60 KB exe, raw Win32 + comctl32 checkboxes
  — exactly what Ross's own 12 KB, Win98-capable patcher is. Total control, more UI code, no NSIS
  dependency. Best if we want a single hand-crafted exe rather than an installer.

Target **XP firm, 98 best-effort** (98 forces plain non-themed controls + an old toolchain; prove it in
a VM before promising it — task V7).

- **No admin needed** if the game folder is user-writable; under `C:\Program Files`, prompt to elevate
  (XP+) or pick a writable copy.
- The manifest + helper are **auditable and boring** (byte edits from a versioned data file), which is
  reassuring for a tool people point at their own game exe.

> The bundled HP-1.00 1.0b payload, feature screenshots, and the base-hash manifest ride inside the
> shell (NSIS `File` entries, or appended resources on the C exe).

---

## 12. Verification tasks (do these before/with coding)

Ordered; V1 is the gate for the whole design.

- **V1 — hook-site stability across the family. ◑ MOSTLY RUN (2026-07-21).** Diffed HP-1.00
  (`0bd07696…`) vs GOG-hotfix2 (`bff2964a…`): **365 differing bytes in 16 surgical regions, all in
  BEGTEXT — no repack.** So HP-1.00 *is* GOG's base exe (kills the repack worry) and the combined
  hotfix1+2 code delta is small + clean. The delta is dominated by a **mouse cursor-lag rework**
  (detours in _TimerProc@20/TimerProc into a reworked routine near `0x4f9a80` that reads
  **GetCursorPos/SetCursorPos** from USER32 instead of the buffered DirectInput delta; the shim was
  parked in the **dead CD-drive-scan routine at `0x4fe4f4`** — GOG reused it as a code cave, which
  also neutralizes the CD check), a DirectInput **keyboard-init** tweak (matches hotfix2's added
  `default.kbd`), and ~7 one-to-few-byte conditional-forcing edits (InitStuff_, GetMovieFileName_,
  EventMovie_, InitSystem_, _WndProc ×2, ProcessMouseIO_) — the behavioral "buildings/Gareth"
  fixes, not yet individually attributed. **None of the 16 regions overlap our known feature hook
  sites** (first-pass check) → normalization (§6) is effectively a **no-op** for the code we touch.
  **Remaining:** an automated cross-check of the 16 region ranges against *every* feature hook VA
  (incl. all skill-scroll hooks) to close V1 to 100%. Diff scripts in the session scratchpad; fold
  into `scripts/` + an analysis note when we act on this.
- **V2 — Ross disjointness.** Confirm the 42 Ross offsets don't overlap any feature hook site or the
  D6PATCH section (expected true; offsets are in the D3D/mode region).
- **V3 — 1.0b overlay completeness.** Confirm the retail install + HP 5-file overlay reproduces the
  exact HP-1.00 file set (hashes in §2). Confirm whether any *other* retail file needs the overlay (readme says these 5).
- **V4 — `nocd-hotfix2` vs `gog-hotfix2` identity. ✔ CONFIRMED (2026-07-21).** Both files hash to
  `bff2964a…` — byte-identical; `deep6-nocd-hotfix2.exe` is just a second name for the GOG hotfix2
  build (which is inherently No-CD). Unify to one name in the tooling.
- **V5 — fingerprint coverage.** Ensure detection classifies all 12 known variants + "already
  patched" + "unknown," and fails safe (refuse + explain) on anything unrecognized, especially
  retail-1.0a and non-1.0b-family exes.
- **V6 — fixed-slot layout + manifest schema.** Re-lay the features at fixed slots and prove the
  full-set output is **byte-identical** to the current bump-allocated merged build, and that arbitrary
  subsets compose correctly (spot-check several against `apply-merged --only`). Lock the manifest
  format. This is the enabler for a no-assembler client (§11a).
- **V7 — client toolchain reality check.** Build the C helper (+ NSIS ANSI shell) with an old toolset
  and confirm it launches and patches correctly in a **Windows XP VM (firm)** and a **Windows 98 VM
  (best-effort)** before we promise the platform. De-risks §11b.

---

## 13. Decisions for the owner

- **D1 — bundle 1.0b vs modal-download it.** User leaned "bundle & apply." Confirm we're OK
  redistributing Heuristic Park's freely-distributed patch (with credit), vs treating 1.0b like
  Ross/Ludmeister (download-and-place). §5.
- **D2 — Ross apply mechanism.** Read tables from the user-placed Ross patcher and apply ourselves
  (one-click, recommended) vs just instruct the user to run Ross's own patcher. §7.
- **D3 — scope of v1.** Proposed v1 = all 1.0b-family bases + bundled 1.0b for retail + our 7
  features + Ross resolution + Ludmeister-as-base (best-effort). Deferred: 1.0a auto-detect edge
  cases, per-change toggles inside third-party patches, full Ludmeister×GOG reconciliation.
- **D4 — client build + platform.** NSIS shell + tiny C helper (recommended) vs hand-rolled Win32 C
  (§11b), and confirm the **XP-firm / 98-best-effort** target (vs XP-only, which loosens the
  toolchain a lot). This is the biggest new decision from the platform requirement.

---

## 14. Rough build order

1. ~~**V1 + V2** (the diffs)~~ — V1 mostly done: HP-1.00→hotfix2 = 16 clean regions, disjoint from our
   hook sites → normalization ≈ no-op. (V2 Ross-disjointness still to automate.)
2. ~~**Fixed-slot layout**~~ **DONE** — [ww_patcher/](ww_patcher/) gives each feature a private
   allocator over a constant slot ([layout.py](ww_patcher/layout.py)), reusing `apply-merged`'s
   per-feature wiring **unchanged** (no refactor of the dev build tool, so golden stays intact).
   Toggle-independence + `verify-build` proven ([selftest.py](ww_patcher/selftest.py)).
   **V6 emit-manifest DONE** — [emit_manifest.py](ww_patcher/emit_manifest.py) freezes the layout into
   a versioned binary, `ww_patcher/client/manifest.bin`; the reference reader
   [apply_manifest.py](ww_patcher/apply_manifest.py) is asserted **byte-identical to the engine over
   51 subsets**, proving the format + algorithm before any C exists.
3. **Detection/normalize spec** (V1, V5) — prototype + unit-test in Python against the known variants;
   this logic is *ported into* the client, not shipped as Python.
4. **Client patcher (§11b) — BUILT + VERIFIED (MSVC)** ([ww_patcher/client/](ww_patcher/client/)):
   `d6apply.c` (plain C89 transcription of `apply_manifest.py`, incl. SHA-256) + `ww_patcher.nsi`
   (ANSI MUI2 — feature checkboxes → mask → backup-and-replace) + `build.ps1`. NSIS 3.11 vendored to
   `tools/` (wired into `fetch-tools.py`). `build.ps1` compiles via VS 2026 `cl` and runs `makensis`;
   `d6apply.exe` is **byte-identical to the reference** across a set of masks and
   rejects a non-hotfix2 base; the NSIS installer's **silent install is verified** end-to-end
   (backup == pristine, patched == full-set). Helper renamed off "patch" + `asInvoker` manifest to
   dodge Windows installer-detection auto-elevation. **MSVC build is Win7+ only** → next is the
   OpenWatcom release for Win98/XP.
5. **V7** — OpenWatcom release build + Windows XP VM (firm) + Windows 98 VM (best-effort) validation.
6. Bundle HP-1.00 payload + feature screenshots into the shell; wire the Ross/Ludmeister modals.
7. Verify/restore polish; ship.

---

## Cross-references

- Engine: [scripts/apply-merged.py](scripts/apply-merged.py); `deep6lib`.
- Base evidence: [exe_variants/README.md](exe_variants/README.md).
- Patch lineage & footprints: [01-patch-lineage.md](initial_research_task_docs/01-patch-lineage.md),
  [02-heuristic-patch-notes.md](initial_research_task_docs/02-heuristic-patch-notes.md),
  [07-ross-ridge-patcher-analysis.md](initial_research_task_docs/07-ross-ridge-patcher-analysis.md),
  [11-ludmeister-mod-changes.md](initial_research_task_docs/11-ludmeister-mod-changes.md).
- Future goals: [FUTURE-PLANS.md](FUTURE-PLANS.md) (incl. the Ludmeister×GOG reconciliation goal).
