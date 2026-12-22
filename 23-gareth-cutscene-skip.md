# 23: The "Gareth's Dream" opening

Every new game, and every "reset adventures", opens with a 27-line speech by Gareth and the unpatched game has no
button to skip it. There are two ways round it:

- **Remove it:** [`scripts/apply-intro-skip.py`](scripts/apply-intro-skip.py) changes 3 bytes in `GMDATA.PAK`. It works
  with any exe.
- **Skip it while it plays:** the SKIP ALL button from
  [`scripts/apply-dialogue-skip.py`](scripts/apply-dialogue-skip.py), part of the merged build.

The functions involved are listed in [analysis/gareth-cutscene/README.md](analysis/gareth-cutscene/README.md).

## What it is

It is a guildmaster script, not code in the exe, and it runs on the same script engine as shops and guilds
([doc 15](15-gm-script-engine-and-gmdata-format.md)).

- Text: strings block `dir[54]` of `GMDATA.PAK`, at `0x2a0e7`. Entry 0 is the title, 1 to 27 are the lines.
- Script: code block `dir[22]` at `0x80d7`, 117 bytes.

```
+0x0000  IF <8B>                 first visit?
+0x0008  GOTO +0x000e            no: set an index and end
+0x000b  GOTO +0x0017            yes:
+0x0017  op_2f 1
+0x001a  JOURNAL 0               the only lasting change
+0x001d  RESPONSE 1
   ...
+0x006b  RESPONSE 27             the 27 lines
+0x006e  op_2b
+0x006f  op_2f 0
+0x0072  op_26 1                 ends the scene
+0x0075  end
```

`python scripts/dump-scripts.py --pak GMDATA --block 22` prints it from your own game files.

## How it starts

`_gGarethFlag` (`0x5D2088`) decides whether the scene plays. It is stored in the config file and is on by default;
"reset adventures" turns it on again. When you leave the inn with a party, `PlayDeep6_` sees the flag and sets
`_gInitGarethFlag` (`0x5D208C`), and the town then calls `Deep6GarethTown_` (`0x4FF15C`).

That function loads the scene through `InitGareth_` (`0x4FEA10`): the talking head, the script (`GMInitGM_(0x15)`), and
the starting world, which is written to disk. Then it runs its own loop until the game state `0x5D21CC` becomes 2, frees
everything and turns `_gGarethFlag` off.

Opcode `0x26` at the end of the script sets that state. By the code, Esc does too, even in the unpatched game, but it
would lose the remaining lines. That hasn't been tried.

## Removing it

```
GMDATA.PAK, offset 0x80f4
  before:  08 01 00   RESPONSE 1
  after:   07 6e 00   GOTO +0x006e
```

The jump comes after the journal entry and lands right after line 27, so only the lines themselves are skipped. The file
size and all other offsets stay the same.

```powershell
python scripts/apply-intro-skip.py --help
```

It writes a changed copy, and `--restore` undoes it. The quest fix ([doc 20](20-late-game-quest-bugs.md)) edits the same
file, so apply one to the output of the other.

## Skipping it while it plays

The lines are ordinary script lines (type 5, see [doc 16](16-dialogue-skip-patch-and-wild-npc-handoff.md)) and are
queued one at a time. SKIP ALL finishes each line as soon as it has been printed and doesn't start its voice clip, until
the script ends the scene itself. That way every journal entry is still made.

What went wrong in earlier versions:

- **Emptying the message queue directly** froze the game: the script and the display no longer agreed.
- **Setting the game state to 2 when no line was showing** cut the scene short. There is a one-frame gap between lines,
  so it ended after the first one.
- **Drawing the button** from the town screen's loop or from the exploration panel showed nothing, because neither runs
  during this scene. The one thing every screen calls is `Card_CompleteScene_` (`0x58E3CC`).
- **Drawing in the middle** doesn't work either: the 3D view covers it. Use the border.

`0x90A2A0 == 0x18` is a reliable test for "Gareth's scene is on screen". That number is the talking-head model, and only
this scene uses `0x18`.
