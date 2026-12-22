# ww_patcher — feature-toggle patcher (prototype)

Prototype for the standalone patcher planned in [../27-patcher-tool-plan.md](../27-patcher-tool-plan.md).
This first cut does exactly one thing well: **apply our own fixes, each independently on/off, onto a
most-recent-GOG `deep6.exe` (1.0b hotfix2), with backup-and-replace.**

Deliberately *not* in this prototype (see the plan): the 1.0b overlay for retail installs, the
Ross/Ludmeister download-and-place modals, base normalization for non-hotfix2 exes, and the native
Win98/XP GUI client. This is the **dev-side Python engine**; the eventual end-user client is native
and will consume a pre-baked manifest emitted from this same fixed layout.

## The fixed-slot idea

Every feature occupies a **constant offset** inside the appended `D6PATCH` section, so turning one on
or off never moves another. A disabled feature's slot stays zero. The slots, checkbox labels and descriptions are one
table in [layout.py](layout.py); every import checks that it covers all features and dispatchers without overlap.

[build.py](build.py) calls `apply-merged.py`'s own `build()` and only hands each feature its fixed slot, so a feature
added there needs one `SLOTS` and one `TEXT` entry here. The four shared dispatchers (present, render, voice, tick)
have slots too, so the hooks that jump to them are stable.

Keep these offsets **stable across releases** — a shipped patcher's manifest will bake them in.

## Usage

```
python -m ww_patcher --list
python -m ww_patcher "C:/Games/Wizards and Warriors/deep6.exe"                 # all features, in place
python -m ww_patcher "C:/Games/.../deep6.exe" --only quicksave,skillscroll     # just these
python -m ww_patcher "C:/Games/.../deep6.exe" --off refocus,cutscene-anim      # all except these
python -m ww_patcher exe_variants/deep6-gog-1.0b-hotfix2.exe --output out.exe --dry-run
```

- **Base gate:** refuses anything that isn't GOG 1.0b hotfix2 (`bff2964a…`).
- **Backup-and-replace:** first in-place run snapshots the pristine exe to `deep6.exe.bak`; every run
  rebuilds **from that backup**, so re-running with a different selection is safe and idempotent.
- `--output` writes elsewhere (reads the given file as the base) instead of touching an install.

## Verified (2026-12-22)

- **Toggle-independence** (`selftest.py`): a feature's slot is byte-identical in solo, pair, combo and full builds, and
  zero when it is off. All of them pass `scripts/verify-build.py`.
- **Manifest** (`python -m ww_patcher.apply_manifest --validate`): same bytes as the engine over 51 selections.
- **Native client**: `d6apply.exe` gives the same bytes as the engine for each feature alone and two combinations; a
  silent install of `ww_patcher.exe` on a copy of the game exe gives the full build and a pristine backup.
- **Not verified**: none of this has been tried in the game since the July features were replaced, nor on XP or 98.

Run it: `python -m ww_patcher.selftest` (skips cleanly if `exe_variants/` isn't present).

## TODO (next steps toward the shipping tool)

- OpenWatcom build and a test on XP and 98 (plan task V7). The client in [client/](client/) is Win7+ so far.
- The installer does not ship the four `config/{skills,traits}_{up,down}.bmp` button pictures; without them the scroll
  lists draw plain triangles.
- 1.0b overlay for retail; Ross/Ludmeister modals; normalization for non-hotfix2 bases.
- Wire `tests/golden.py` for the fixed-slot layout; per-feature screenshots for the GUI.
