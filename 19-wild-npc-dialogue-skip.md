# 19: Wild NPC dialogue

How conversations outside towns run, and the engine facts found while making them skippable. The patch is
[`scripts/apply-dialogue-skip.py`](scripts/apply-dialogue-skip.py) ([doc 30](30-patch-review-and-rework-v12.md)). Line
timing is in [doc 16](16-dialogue-skip-patch-and-wild-npc-handoff.md). Addresses are for GOG 1.0b hotfix2 / Patch 1.00.

## The frame loop

```
InputKeyStr_            0x485E08   exploration loop
  ClearMouseButtons_    0x485E55   clears the button byte 0x6B7408
  D6ProcessSpoke_       0x485F03   -> 0x48CBD8
    D6ProcessSystem_    0x48CC3D   -> 0x48CB04
      CheckDialogQueue_ 0x48CB83   the dialogue tick
      CheckSFXQueue_    0x48CB88   voice clips
  ProcessMouseIO_       0x4861A7   sets the button byte
  targeting             0x4861FE   a left click moves or attacks
```

The conversation screen, `ScrollDialog_` (`0x4903C8`), has its own loop and also goes through `D6ProcessSpoke_`.
`D6ProcessSystem_` does not run in towns.

Because of this order, **a routine on the dialogue tick always reads the button byte as 0**. Use `GetAsyncKeyState`
through `cs:[0xD8032C]` instead (push the key code; a negative `ax` means it is down). It works anywhere in the frame.
Remember the last state, or holding a key counts as many presses.

## Voice clips

`CheckSFXQueue_` keeps one slot per sound. It loads and starts the clip in one frame, and in later frames asks
`Audio__WaveStatus_` (`0x4DA698`) whether it is still playing. The two calls that matter for dialogue are at
`0x4D9A0D` and `0x4D9ACE`. A result below 0 means finished: the clip is stopped, the speaker's `_gTalkBit` is cleared,
and the dialogue tick ends the line.

Both calls handle every kind of clip, so check the type before cutting one: `0x43` is a wild NPC, `0x4B` a shop or
Gareth, `0x4E` the narrator.

Playback starts at `0x4D9976` (shops, Gareth, narrator) or `0x4D99D5` (NPCs). Cutting a clip a frame after that leaves
a short pop. To keep a shop clip from playing at all, the patch skips the call that queues it, `0x54AB6A`.

## Clickable areas

All 2D buttons use one list that is rebuilt every frame.

- `SetMField_` (`0x43A830`) adds a rectangle: `eax`=x1, `edx`=y1, `ebx`=x2, `ecx`=y2. The count is `0x6B745C`, with a
  limit of 128.
- `ProcessMouseIO_` (`0x43A8DC`) checks the cursor against the list. The cursor is at `0x61D910` (x) and `0x61D914` (y),
  in 640x480 coordinates.
- Adding an area in the middle of a frame shifts the numbers of everything after it. See doc 26 §1a.

For one extra button it is simpler to compare the cursor with a rectangle yourself, which is what the patch does.

## Drawing the button

The 3D view is redrawn over the middle of the screen every frame, so draw in the border, after the game has drawn its
own panel (`SetModeButtons_`, `0x4857DC`), and set the "changed" flag `0x617974`.
[render-present-pipeline.md](analysis/save-load/notes/render-present-pipeline.md) has the details.

The button only shows while the selected character is in Talk mode ([doc 28](28-action-modes-and-skip-button-gating.md)).
Without that check it also appeared for the narrator and for enemies shouting.

## What didn't work

- Shortening the line timer: it does not end a line that has a voice clip.
- Reading the button byte on the dialogue tick: it is always 0 there.
- Drawing from the conversation screen's own loop: the 3D view covered it.
- Only checking for clicks while a clip plays: the button was dead on lines without a voice.
