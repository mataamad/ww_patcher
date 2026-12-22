# 30: review of the spell, skip, quest and alt-tab patches; merged v12 (2026-12-22)

Status: this describes the current versions of these patches. Two later fixes to the skill and trait lists are in doc 26.
Everything passes the offline tests; **not yet played**.
Offline: `tests/caves/run.bat <exe>` runs the real patched code with the engine around it simulated.

## Spell memory -> `scripts/apply-spell-keep.py`
The old version kept its own copy of one spell. It put a stale spell over the history just read from the save,
missed spells picked with the history arrows, and lost the other four entries. The game already saves a five-spell
history per character (`0x6B3DC8`, 0x14 bytes each); only the map unload wipes it. The new version keeps it (minus
spells the character does not know) and fills an empty quick-cast slot (`0x6B4448`, not saved) from its newest entry.
Order when loading: the unload wipes first, then the save is read.

## Skip buttons -> `scripts/apply-dialogue-skip.py`
| | fault in the old version |
|---|---|
| wild | click only read while a clip was playing: dead button on lines without a voice; cut whichever sound came first |
| shop | SKIP LINE could drop a line before it was printed (text and journal lost); SKIP ALL stayed on past a question and into the next conversation; held button counted as a click; 3x speed also rushed quest text |
| Gareth | forced exit fired between two lines, so the scene ended after one skipped line and later journal entries were lost |

Now one state machine on the dialogue tick (0x589A84), driven by the display timer `[0x5F0C60]`: 0 = line about to be
printed (never touched), 0x989680 = waiting for the player's answer (not "waiting for the voice", as older notes
say; never skipped, ends SKIP ALL), > 0 = on screen (set to -1 to finish it). Message types `[0xB074B0]`: 3 wild NPC,
4 narrator, 5 script (shops and Gareth). SPACE skips a line in shops and the wild while nothing is typed.
Not addressed: only one line plays at a time and it holds the reply lock, so you still cannot address another
character while someone is talking. That appears to be the original design.

## Quests -> [analysis/quests/quest-order-fix.md](analysis/quests/quest-order-fix.md)
Both earlier edits were wrong and are withdrawn.

## Alt-tab -> doc 24, update 3
