# Wizards & Warriors — writing lines to debug.log (a reusable RE tool)

The game writes `debug.log` in the game dir (the `WinMain(): Begin` / `InitSystem(): Begin`
… lines). We can append our own lines from a code cave to confirm a hook fires or dump a
value — invaluable when a change has no visible effect. Verified on `deep6.exe`
(HP-1.00 VAs; GOG hotfix2 identical).

## The logger — `LogPrintf(fmt, …)` @ **0x005A9A30**  (cdecl, varargs)
Reverse-engineered from `_WinMain@16` (`push "WinMain(): Begin"; call 0x5A9A30`):
```
LogPrintf(const char *fmt, ...):
    vsprintf(localbuf, fmt, &args)         # vsprintf_ 0x5AD0F5
    FILE *f = _fsopen("debug.log", "at")   # 0x5CAC.. "at" = append+text; ptr stored at [0xD78B84]
    fprintf(f, "%s\n", localbuf)           # 0x5D1210 = "%s\n"  -> appends a NEWLINE for us
    fclose(f)                              # (re-opened + closed EACH call => flushes immediately)
```
Key properties:
- **Appends its own `\n`** — pass a bare string, no trailing newline needed.
- **Re-opens + closes every call** → each line is flushed to disk immediately and survives a
  crash/exit. Great for "did we reach here before the hang?".
- **`debug.log` is TRUNCATED once at program startup** (the game's first `WinMain(): Begin`
  opens it fresh), then `LogPrintf` appends for the rest of that session. So after a run the
  file contains ONLY that run's output — no need to diff against a pre-run baseline; just read
  the whole file (or `grep` your marker). It ends on the previous session's last line (e.g.
  `WndProc(): WINDOW DESTROY`) until the next launch overwrites it. (Owner-confirmed 20 Jul.)
- **`fmt` is a printf format** → a literal message must contain **no `%`** (or use `%%`).
- **Slow** (fopen/fwrite/fclose per line) → **do NOT log every frame.** Log one-shot events
  (arm a flag on the trigger, clear it after logging once), or a bounded count.
- **ALWAYS emit one unique, UNCONDITIONAL version marker** from a hook that always runs (e.g.
  `d6sc v19 hook live`), separate from your feature-gated lines. Because the game runs under any
  exe name and there are dozens of `deep6-*.exe` variants in the folder, this is the only way to be
  SURE the game actually loaded *your* build and you're reading the current log — not a stale file or
  the wrong exe. If the unconditional marker is absent, stop: the running exe isn't the one you built.
  (Owner guidance 20 Jul.) Use `%d`/`%x` to dump a live VALUE (cdecl varargs: `push val; push fmt;
  call; add esp,8`) — invaluable for "what does this counter actually hold?".

## Calling it from a code cave (x86)
```
    push  offset MYSTR          ; 68 <abs32 of the C-string>
    call  0x005A9A30            ; E8 <rel32>   (LogPrintf)
    add   esp, 4                ; 83 C4 04     (cdecl: caller pops the 1 arg)
```
Register-safe if you wrap it in `pushad`/`popad` (it clobbers eax/ecx/edx). The string can
live in the same cave (BEGTEXT); it's only read, so it doesn't need the section writable.

Helper in `scripts/apply-quicksave-quickload.py`: `Asm.log("LABEL")` emits exactly the above;
the `--log` flag inserts a one-shot line on F8 quick-save (and, with `--savemsg`, one when the
render hook first draws). To try it, build with `--log`, press F8,
then check `debug.log` for `WWQS: F8 quicksave fired`.

## Gotchas
- `debug.log` must be openable in the game dir (it is by default — the startup lines prove it).
  If logging is compiled/ toggled off in some build, `[0xD78B84]` stays null and lines are
  dropped — check that the stock startup lines appear first.
- Don't confuse with `D6Debug_` (0x59D1B0) — that's a Yes/No-request wrapper,
  NOT the logger.
- Related I/O: `LogFile_` (0x5A9A60) opens debug.log at startup; the atexit handler closes it.

## Why this mattered here
Used to diagnose why an on-screen "QUICK SAVED" toast never appeared. Confirmed the quick-save
hook fires; the real issue was rendering/visibility (draws sit in the back buffer until the
display-dirty flag `[0x617974]` forces a present — see `hud-mode-op-buttons.md` / the toast
work in doc 21).
