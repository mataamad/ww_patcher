# GOG builds and observed file changes

## Build chronology

| Label | Build ID | Published |
|---|---:|---|
| `1.0b` | `51382361886470396` | 11 July 2018 |
| `1.0b hotfix1` | `51559237528377030` | 10 September 2018 |
| `1.0b hotfix2` | `51584734082619840` | 19 September 2018 |

The current GOG Database listing identifies the offline installer as `1.0b hotfix2`.

## Published hotfix notes

### Hotfix 1

- reduced mouse cursor lag;
- fixed a problem where certain buildings could not be entered.

### Hotfix 2

- reduced mouse cursor lag again;
- fixed the Gareth encounter not appearing.

## Manifest-tree comparison

The GOG Database public manifest renderer gives paths and rounded sizes, not byte hashes. Comparing the three rendered trees showed:

### Base `1.0b` → hotfix1

- added a zero-byte `introoff.dat`;
- `townmsk1.avi`, `townmsk2.avi`, and `townmsk3.avi` changed from approximately 1.6 MB each to approximately 34 MB each.

### hotfix1 → hotfix2

- added `default.kbd` at 989 bytes.

The manifest renderer does not expose all installer-script or depot-level differences, so these should not be treated as the complete implementation of the published fixes.

## Relationship to community/developer patches

Reported file comparisons on the GOG forum establish that:

- GOG contains the Heuristic Park Patch 1.00 files and readmes;
- GOG does not include Ludmeister's gameplay mod;
- GOG does not include Ludmeister's complete six-AVI Town AVI replacement archive.

The GOG hotfix patch installer can reject an already modified `deep6.exe`. Conversely, a 2025 GOG forum report says the then-current executable made Ross Ridge's graphics patch unusable. Treat both as compatibility warnings, not proof that the actual graphics changes cannot be ported.

## Files to capture from an owned GOG installation

Before reverse engineering, copy and hash:

- `deep6.exe`
- `GMDATA.PAK`
- `D6ITEM.DAT`
- `default.kbd`
- `introoff.dat`
- the six files under `townavi`
- the Heuristic Park patch readmes shipped by GOG

Record the offline installer version and, if Galaxy is used, the build ID. Do not assume two installations labelled `hotfix2` are byte-identical without hashes.
