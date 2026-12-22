# D6WORLD.DAT — world save state (NOT a static data table)

Despite the `D6`-prefixed name, `D6WORLD.DAT` is a **serialized snapshot of live world globals**, not
a static lookup table. `segwrite_c/LoadWorldGameData_` reads it back sequentially into engine globals; the block sizes sum to exactly the
file size (5416 bytes), which is the proof:

| off | size | global | notes |
|--:|--:|--|--|
| 0x0000 | 4 | gWorldClock | world time |
| 0x0004 | 4 | gLexiconKeyX | |
| 0x0008 | 0x140 | gNpcStopTime[] | per-NPC timers |
| 0x0148 | 0x280 | gMsgIDNPC[] | |
| 0x03C8 | 0x1000 | WOccupied[] | occupancy grid |
| 0x13C8 | 0x40 | gPortalHome[] | |
| 0x1408 | 0xC0 | pc[] | |
| 0x14C8 | 0x18 | (0x66E208) | |
| 0x14E0 | 0x48 | gPartyI[] | |
| **0x1528** | | | **= 5416 B total ✓** |

So it is edition/playthrough-variable and classified `runtime-save` in the census (alongside
`D6ARCHIV.DAT`, `ROSTER.DAT`, `game0N.SAV`) — never committed as game data. Complements
`analysis/save-load/notes/save-file-format.md`.
