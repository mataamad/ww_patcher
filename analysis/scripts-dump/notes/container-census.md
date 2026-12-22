# Container census — are GMDATA.PAK + NPCDATA.PAK the *only* dialogue-script files?

**Yes.** Verified two ways (`scratchpad` scans, re-runnable):

## 1. Exe filename literals
The only `.PAK` literals anywhere in `deep6-hp-patch-1.00.exe` are `GMDATA.PAK` (×2) and
`NPCDATA.PAK` (×2) — each referenced solely from its loader (`GMLoadCode_` / `NPCLoadCode_`). No
third PAK exists. (`d6string.dat` = general string table; `D6NPC.DAT`, `D6MONS.DAT`, `D6ITEM.DAT`,
the per-guild `D6SMIT00/D6MAGE00/D6TMPL00/D6PAWN00/D6DOJO00…DAT`, etc. are game **data tables**, not
script bytecode.)

## 2. Content scan of both installs (`C:\Games\Wizards and Warriors` and `…- Copy`, ~1560/1678 files)
Detected (a) files that parse as a `{off,len}` PAK directory whose blocks validate, and (b) files
containing the dialogue **preamble** `03 00 00 00 00 00 01 00 07 00` or the 8-byte IF-header
`03 00 00 00 00 00 01 00`.

- **Only GMDATA.PAK and NPCDATA.PAK** parse as real dialogue PAKs (21 / 137 IF-headers at block
  starts, with paired string tables).
- The `.p16` (font/palette) and `.bol` files superficially "parse as PAK" but carry **zero**
  preamble/IF-headers — false positives from a plausible-looking first dword.
- `.bsp` / `.lss` (level geometry / BSP) and a few `.bmp`/`.FNT`/`ROSTER.DAT`/`unins000.*` contain a
  handful of IF-header *byte sequences*, but: none parse as a PAK, none contain the full 10-byte
  preamble at a block boundary, and the matches are aligned-small-integer coincidences in binary
  arrays (e.g. dword runs `{3,0},{0,0},{1,…}`). Not interpreter input.

Conclusion: the corpus in this directory (GMDATA.PAK + NPCDATA.PAK) is the complete set of dialogue
scripts. `*.nvs` and `*.bsp`/`*.lss` are level/area data consumed by the field/renderer, not the VM.
