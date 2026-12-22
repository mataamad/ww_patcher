# Static analysis of Ross Ridge's graphics patcher

## Artifact identity

- File: later build stored locally as `wwpatch10.exe`
- Size: `12,288` bytes
- SHA-256: `8ede3fc667c6e0d6132dcbc28e9b8fe146b765c1ab449123b625a3a06d577d67`
- PE image base: `0x00400000`
- Entry-point RVA: `0x00001220`
- PE timestamp: `0x42d6a9dc`

The archive itself was downloaded from Jeff Ludwig's mirror.

The local collection also contains an earlier 11,776-byte build named `W&WGraphicsPatch.exe` (SHA-256 `80480066f73dd639dd6ad88cb991738badb94a404890bba9f9e895e6f6159c15`, PE timestamp `0x3bb3917f`). The two patcher executables are different builds, but direct inspection confirms that their 12 always-on, 15 1280×960, and 15 1280×1024 target entries are identical. Table locations inside the patcher quoted below refer to the later 12,288-byte build; the target file offsets are common to both.

## Verified operating model

The patcher:

1. reads the entire target executable into memory;
2. expects an input length of exactly `0x232893` bytes (`2,304,147`), the size of the Heuristic Park Patch 1.00 `deep6.exe`;
3. allocates `0x232894` bytes;
4. validates three byte tables;
5. rejects mixed or unknown table states as an incorrect/corrupt executable or failed sanity check;
6. applies the always-on Direct3D fix table;
7. applies one high-resolution table or restores the normal-resolution bytes;
8. writes the entire executable back.

Each table entry is eight bytes in the patcher:

```text
uint32 target_file_offset
uint8  original_byte
uint8  patched_byte
uint16 zero_padding
```

The offsets below are **file offsets**, not RVAs or virtual addresses.

All “original” bytes were verified to match the inspected Heuristic Park Patch 1.00 executable.

## 1280×1024 table

The patcher's internal table begins at its VA `0x4012a0`. It is selected by dialog control ID 106 (`0x6a`), corresponding to 1280×1024.

| File offset | Original | Patched |
|---:|---:|---:|
| `0x0015e640` | `a0` | `00` |
| `0x0015e641` | `3f` | `40` |
| `0x0015e643` | `20` | `00` |
| `0x0015e644` | `03` | `05` |
| `0x0015e648` | `58` | `00` |
| `0x0015e649` | `02` | `04` |
| `0x0015e64e` | `e0` | `f0` |
| `0x0015e64f` | `47` | `9f` |
| `0x0015e65a` | `15` | `6f` |
| `0x00180908` | `04` | `05` |
| `0x00180911` | `03` | `04` |
| `0x00180a18` | `58` | `00` |
| `0x00180a19` | `02` | `04` |
| `0x00180a1d` | `20` | `00` |
| `0x00180a1e` | `03` | `05` |

The little-endian pairs `00 04` represent 1024; `00 05` represent 1280.

## 1280×960 table

The internal table begins at VA `0x401320`. It is selected by dialog control ID 105 (`0x69`), corresponding to 1280×960.

| File offset | Original | Patched |
|---:|---:|---:|
| `0x0015e640` | `a0` | `00` |
| `0x0015e641` | `3f` | `40` |
| `0x0015e643` | `20` | `00` |
| `0x0015e644` | `03` | `05` |
| `0x0015e648` | `58` | `c0` |
| `0x0015e649` | `02` | `03` |
| `0x0015e64e` | `e0` | `f0` |
| `0x0015e64f` | `47` | `9f` |
| `0x0015e65a` | `15` | `6f` |
| `0x00180908` | `04` | `05` |
| `0x00180911` | `03` | `04` |
| `0x00180a18` | `58` | `c0` |
| `0x00180a19` | `02` | `03` |
| `0x00180a1d` | `20` | `00` |
| `0x00180a1e` | `03` | `05` |

The little-endian pair `c0 03` represents 960.

## Always-applied Direct3D fixes

The internal table begins at VA `0x4013a0` and is applied for every resolution selection, including normal 800×600.

| File offset | Original | Patched |
|---:|---:|---:|
| `0x0017cb57` | `01` | `8b` |
| `0x0017cb58` | `fe` | `34` |
| `0x0017cb59` | `ff` | `3e` |
| `0x0017cb5a` | `92` | `ff` |
| `0x0017cb5b` | `80` | `92` |
| `0x0017cb5c` | `00` | `80` |
| `0x0017cb5f` | `89` | `00` |
| `0x0017cb60` | `f0` | `96` |
| `0x0017e387` | `85` | `0c` |
| `0x0017e388` | `c0` | `01` |
| `0x0017e393` | `02` | `c2` |
| `0x0018066f` | `75` | `eb` |

These 12 bytes implement the two described graphics corrections: Direct3D capability detection and safe DirectDraw Z-buffer handling. Mapping individual byte runs to the two bugs still requires disassembly of the target executable.

## Normal-resolution behavior

When 800×600 is chosen, the patcher:

- applies the always-on Direct3D table;
- restores the high-resolution locations to their original bytes.

The patcher can therefore switch an already-patched executable among normal, 1280×960, and 1280×1024 states, provided every tested table is internally consistent.

## Implications for this project

- Ross's work can be reproduced without treating the patcher as a black box.
- A future guild patcher can recognize and preserve all three Ross resolution states.
- Do not blindly write these offsets into a GOG hotfix executable. First verify the file size, layout, and every expected source byte.
- If GOG hotfix2 differs elsewhere but retains these table bytes at these offsets, the graphics changes may still be portable even when Ross's original GUI patcher rejects the file for another reason.
- None of Ross's offsets should be assumed related to guild logic.

## Suggested safe implementation

A replacement patch utility should model each entry as `(offset, accepted_values, output_value)`, verify the complete input state, create a backup, and only then write to a temporary output followed by an atomic rename. It should support a dry-run report and restoration.
