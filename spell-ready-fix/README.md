# Remembering the readied spell

In the unpatched game the magic button forgets your spell when you enter a town, change map or load a save, and opens
the spell list instead. [`scripts/apply-spell-keep.py`](../scripts/apply-spell-keep.py) fixes that, as part of the merged
build. **It has not been tried in the game yet.**

The game already keeps a history of five spells per character and stores it in the save. It just clears the history
whenever a map closes, along with the slot the magic button uses. The patch does two things:

1. When a map closes, the history is kept, minus spells the character doesn't know.
2. When the magic button has nothing readied, it uses the newest spell in the history. If there is none, the list opens
   as before.

A save is read after the old map has closed, so the history stored in the save wins. That also means it survives closing
the game.

[notes/01](notes/01-state-model-and-root-cause.md) describes the globals involved and how the button works.
