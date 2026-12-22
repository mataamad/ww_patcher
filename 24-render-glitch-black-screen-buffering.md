# 24: Black screens and flickering sections

Two different problems look alike:

| symptom | cause | fix |
|---|---|---|
| Menus and dialogs stay black after alt-tab until you move over a button | the game restores its video surfaces but never repaints | [`scripts/apply-refocus.py`](scripts/apply-refocus.py), in the merged build. **Not tried in the game yet** |
| Parts of the screen show old or black content during play | the game's drawing assumes real DirectDraw with two buffers | replace the DirectDraw wrapper, see below |

Evidence: [root-cause.md](analysis/render-glitch/notes/root-cause.md). Addresses and structures:
[render-module-reference.md](analysis/render-glitch/notes/render-module-reference.md). Drawing rules:
[render-present-pipeline.md](analysis/save-load/notes/render-present-pipeline.md).

## How a frame reaches the screen

1. `Card_CompleteScene_` (`0x58E3CC`) redraws the 3D view completely, then copies the changed rectangles of the 640x480
   2D picture over it.
2. `Card_RenderScene_` (`0x58BC5C`) shows the result. In a window (`0x61D824` = 0) it copies the whole frame. In full
   screen it swaps two buffers.
3. Menus, shops, guilds and dialogs only do this when the "something changed" flag `0x617974` is set. The exploration
   view does it every frame.

A changed rectangle is normally copied to one buffer, or to two while a message window is open. That is only right if
there are exactly two buffers.

## Why it shows up on modern Windows

The GOG version ships its own `ddraw.dll`, which translates DirectDraw and Direct3D to Direct3D 9. Its buffers don't
behave exactly like the hardware the game was written for, so a part that wasn't repainted can show whatever was left in
the other buffer. Any full redraw, such as opening a menu, clears it up again. This is the best explanation from reading
the code; it has not been proven by swapping the wrapper and comparing.

After alt-tab the surfaces are lost. `Card_RenderScene_` restores them, but they come back empty. The game has no code at
all for getting the focus back, and a menu only draws again once the flag is set, for example by hovering a button.

## The alt-tab fix

`apply-refocus.py` watches for the window gaining or losing focus, changing size or display mode, and for lost
surfaces. For the next 3 seconds it asks for a full repaint every frame. It hooks the message pump, which every screen
calls, so it covers menus, pickers, the save screen, the character sheet, the journal and the map.

Setting the flag from the exploration loop or from the dialogue tick alone was tried first. It missed most screens,
because each one has its own loop.

It does not remove the resolution change itself, so switching away and back is still slow.

## Replacing the wrapper

This changes no exe and is easy to undo.

1. In the game folder, rename `ddraw.dll` to `ddraw.dll.gogbak`.
2. Get **dgVoodoo2**. Copy `ddraw.dll` and `D3DImm.dll` from its `MS\x86` folder, plus `dgVoodooCpl.exe` and
   `dgVoodoo.conf`, into the game folder.
3. Run `dgVoodooCpl.exe` and turn on the watermark for the first run, so you can see that it is active.
4. To undo it, delete those files and rename `ddraw.dll.gogbak` back.

DDrawCompat is a simpler alternative. cnc-ddraw is not suitable, because it doesn't handle the 3D part.
