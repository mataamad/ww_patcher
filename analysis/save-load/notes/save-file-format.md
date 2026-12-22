# Wizards & Warriors — save/load file format & in-memory slot cache

Reverse-engineered from `deep6.exe` (HP-1.00 VAs; GOG hotfix2 identical). Companion to
`21-save-load-system-and-quicksave-load.md`. All directions verified by the `fopen_`
mode string.

## On-disk files (in the game dir)
- **Working / "current game" files** — the live game, rewritten during play:
  - `D6WORLD.DAT` — world globals block. Written by `SaveWorldGameData_` (0x528CE0,
    "wb"); read by `LoadWorldGameData_` (0x528E10, "rb"). Fields streamed (see
    SaveWorldGameData_/LoadWorldGameData_): globals at 0x5D9134/0x5D9138 (4,0x140),
    0x907D60 (0x280), 0x9692A0 (0x1000), 0x65F1E0 (0x40), 0x65F0C0 (0xC0)… (world
    clock via SetWorldTime_ 0x4FE984).
  - other working files (per-PC, journals, maps) bundled by the archive layer.
- **Slot archives** — `save\game%02d.sav` (printf fmt @ **0x5CF494**). Packed from the
  working files by `SaveCurrentGame_` (0x526F08, "wb"); unpacked back to the working
  files by `RestoreArchive_` (0x5269E0, "rb"). `SaveCurrentGame_` internally calls
  `SaveWorldGameData_` first (flush live world → D6WORLD.DAT) then writes segments.

## Slots: 7, ZERO-indexed  (`game00.sav` … `game06.sav`)
`Load_GameData_` (0x58240C) enumerates them at load-screen open:
```
for slot in 0..6:                      # cmp ecx,7; jl
    sprintf(buf, "save\game%02d.sav", slot)      # sprintf_ == sprintf
    meta[slot].occupied = 0
    if SegWrite_ReadSaveGameIHDI_(buf):      # header+thumbnail readable?
        meta[slot].occupied = 1
        load_slot_meta(meta[slot])               # sub_582328
```
The selected slot is the global **`[0x5EFDBC]`**. **No slot NUMBER is drawn** — the
load screen identifies slots by thumbnail + location + date + party (`SR_Draw_GameText_`
0x58288C), laid out at per-slot screen coords `[slot*8 + 0x5EFD54]` (x) / `+0x5EFD58` (y).
So "slot 1" is ambiguous by label; the merged build's quicksave uses index 6
(`game06.sav`), the last row. The standalone script defaults to index 1, and `--slot` changes it.

## In-memory slot cache — `meta[slot]`  (base **0xACBF74**, stride **0x8284** = 33412 B)
`meta[slot] = 0xACBF74 + slot*0x8284`. Layout (from SR_Draw_GameText_ / sub_582328 /
SR_HandleSave_):
| off | size | field | notes |
|---|---|---|---|
| +0x0000 | 4 | `occupied` | 0 empty / 1 has-save |
| +0x0004 | 0x50 | `location[]` | display line 1 (place name). Populated on save by `SR_GetDescription_`(0x5821E0, ebx=meta+4). Written into the archive header (SaveCurrentGame_ EDX=meta+4). |
| +0x0054 | 0x40 | `date[]` | display line 2 (date/time). Populated on save by `sub_582758`(eax=meta+0x54) via GetLocalTime `[0xD8020C]`. Written into the archive (SaveCurrentGame_ EBX=meta+0x54). |
| +0x0094 | 0x75F0 | `thumbnail[]` | world-view picture cache (0x6F rows × 0x110). Copied by sub_582328. |
| +0x7684 | 0xB28 | `partyPortraits[]` | 0x22 × 0x54 (load-screen party icons). |
| +0x81AC | 0xD8 | `partyNames[6][0x24]` | party member names shown under the slot. |
Total 0x8284 (0x81AC+0xD8 == 0x8284). The thumbnail + party blocks are a *display cache*
rebuilt from the archive on the load screen; the archive's own payload is the working
files. So a save written with a stale/blank `location`/`date` still LOADS correctly — only
its load-list caption is wrong. (Quick-save v2 populates `date` via sub_582758; see doc 21.)

## Save-commit sequence (what the floppy→save-screen does) — `SR_HandleSave_` 0x582E5C
```
slot = [0x5EFDBC]
sprintf(buf,"save\game%02d.sav",slot)
if meta[slot].occupied: if !YNReqSpoke_("overwrite?"): return    # confirm
SR_GetDescription_(ctx, 0xB05984, meta+4)        # fill location
sub_582758(meta+0x54)                       # fill date (GetLocalTime)
SaveCurrentGame_(buf, meta+4, meta+0x54)     # pack working files -> slot (flushes world)
SegWrite_ReadSaveGameIHDI_(buf)         # write thumbnail into the slot
meta[slot].occupied = 1
```
Quick-Save replicates this (minus the confirm) for a fixed slot; see doc 21 §2.1.

## Load sequence (what menu-Restore / the new in-game button does)
Hub state `[0x5D21CC]=9` → `PlayDeep6_` state-9 branch (0x413957): `SaveRestore_Display_`
in load mode ([0x5EFD50]=1) writes the chosen `save\gameNN.sav` into buffer **0x6B7248**,
then `Deep6Spoke_(0x6B7248)` (0x494454) unpacks it (RestoreArchive_→working files, via
RestoreCurrentGame_ 0x527D68) and (re)enters the world. See doc 21 §1.5.
