# Teleport hotkeys (testing aid)

`F7` picks the next destination (name shown at the bottom of the screen), `F11` goes there.
`F12` removes enemies and corpses within 800 dungeon units (testing only: it gives no experience or
loot and also removes quest enemies). Talking NPCs are left alone. Built by [`scripts/apply-teleport.py`](../scripts/apply-teleport.py): the full merged feature set
plus teleport and the Serpent Temple height fix ([notes](../serpent-idol-fix/README.md)) in one exe. The normal build has the height fix too,
without teleport or logging.

Status: teleport, F12 and the height fix have been used in the game (December 2026).

```powershell
python scripts/apply-teleport.py --list
python scripts/apply-teleport.py --output teleport.exe
python scripts/apply-teleport.py --log-moves --output teleport-log.exe
```

Works outdoors and in dungeons, single-player only, not in town screens, and not while the selected
character is in Talk/Disarm mode. Everyone lands on the same spot (as the game does when a party
joins up). Add destinations in `DESTINATIONS` (dungeon spots are BSP-local, **y up**).

`--no-height-fix` builds the comparison version: same keys and logging,
Serpent Temple height fix off. Its log starts with `D6T NO HEIGHT FIX live`. In the cave test it fails the two
marker checks and "movement sees 1280"; that is expected.

## How it works

| step | where | what |
|---|---|---|
| poll | call at `0x49492A` (in-world loop -> `CheckPartyWipe_`) | keys; other map = write `_gSegLoadSeg`; the loop then runs `NewSpokeSegment_` in the same iteration |
| arrive | call at `0x49416E` (`NewSpokeSegment_` -> `LoadSpokeSegment_`, which LOADS the world) | writes valid party positions before the engine's own `AddOList_` loop |
| finish | next poll | entrance: `AssignPartyCamera_` `0x489EF8`; dungeon spot: `0x4DF578` |

The arrive step matters: `AddOList_`/`RemOList_` end the game if a position is outside the 0x60 x 0x60
grid, and the party still has coordinates relative to the old dungeon at that point.

## Engine facts

- `0x4DF578` (`TeleportMonsterToBase_`): **teleport an entity**. EAX = entity, EDX = &pos.
  Used by the Portal spell (`TeleportToPortal_` `0x4AF748`). Remove from grid, set position, insert.
- `GetEntryPosition_` `0x489D20`: sets the entrance for the current map, by gate (`_gSpokeEntryNum` `0x5D792C`):
  world x `0x6B72CC`, **height `0x6B72D0`**, z `0x6B72C8`, yaw `0x6B72B0`.
- `MonsterClear_` `0x4A4138` (EAX = slot): frees a creature slot; the game's own encounter code calls it.
- `_gCreaturesN` `0x5D280C`: number of creature slots in use.
- Joined party members share the leader's exact position (`GroupTheParty_`).
- Maps: 0 Valeia side, 1 crypt, 2 Serpent Temple, 3 Ishad N'ha/Brimloch land side, 4 Shurugeon, 5 mines,
  6 ogres, 7 dragons, 8 lich, 9 sunken city, 10 shrine, 11 Brimloch port side, 12 pyramid. Town names for
  maps 0/3/11 are inferred from `SetSpokeEntry_`.

- `.BOL`/`.TOL` placements are read only on the **first visit** to a map; later visits use the copy in the
  save (`SegRead_Segment_` in `LoadSpokeSegment_`; -1 = no copy).

## Test

`test/run.bat <exe> <render VA> <region VA + 0x30>` runs the real cave bytes in a 32-bit process with the
engine calls stubbed: key edges, registers/stack, coordinates, both travel paths, refusals, enemy removal, the height limit and its logging. `apply-teleport.py` prints the addresses when it builds. It does not prove the engine routines behave as read; that needs the game.
