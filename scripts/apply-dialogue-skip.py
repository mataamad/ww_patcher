"""apply-dialogue-skip.py -- one skip feature for wild NPCs, shops/guilds and Gareth's Dream.

Replaces three separate patches, one for each. What was wrong with them:
  wild    the click was only looked at while a voice clip was playing, so the button was dead on lines
          without one, and it cut whichever sound was polled first
  shop    SKIP LINE could drop a line before it was printed (losing its text and journal entry);
          SKIP ALL stayed on past a question and into the next conversation; a held button counted as a
          click; the 3x speed also rushed quest text
  gareth  the forced exit fired in the one-tick gap between lines, so the scene ended after the first
          skipped line and the remaining lines' journal entries were never written

Everything is decided in one place, the per-frame dialogue tick CheckDialogQueue_ (0x589A84), before
the game's own code runs. The display timer [0x5F0C60] is the state machine:
  0         a line is queued and is about to be printed (text, journal, voice): never touched
  0x989680  the game is waiting for the player's answer: never skipped, and SKIP ALL ends here
  > 0       a line is on screen: skipping sets -1, the game's own "this line is finished"
So every line is still printed and every script step still runs.

SPACE skips one line in shops and in the wild, but only while nothing has been typed, so typed phrases
can contain spaces. A space as the first typed character is dropped (it never matches a keyword).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from deep6lib import asm, primitives as P  # noqa: E402
from deep6lib.patch import call, hook, jmp, place_cave  # noqa: E402

SHOWN_COUNT, TIMER, MSG_TYPE, WAITING = 0x005F0C5C, 0x005F0C60, 0x00B074B0, 0x00989680
SK_BASE, SK_GARETH = 0x0090A2A0, 0x18            # shopkeeper model set; 0x18 only during Gareth's Dream
PC_SELECTED, PC_MODE, MODE_TALK = 0x006B72AC, 0x006B50C0, 0x21
TYPED = 0x00909094                               # what the player has typed so far
IN_JOURNAL = 0x005ED42C                          # nonzero while a script is writing a journal entry
VOICE_TYPE = 0x0092A120                          # word per sound slot (EBP = slot * 2 at the poll sites)
GETASYNC, GETACTIVE = 0x00D8032C, 0x00D8038C
SPEED_SITE, MSG_TIME = 0x00589DB1, 0x0054AB28    # call: how long a shop/guild line stays up
VOICE_SITE, VOICE_START = 0x0054AB6A, 0x004D9474 # call: start that line's voice clip
TYPE_SITE, TYPE_ORIG = 0x0048608A, bytes.fromhex("85d20f8457ffffff")   # test edx,edx; jz loop
TYPE_LOOP, TYPE_CONT = 0x00485FE9, 0x00486092
SPEED = 3
GARETH, SHOP, WILD = 1, 2, 3
R_LINE, R_ALL = (439, 385, 88, 16), (439, 405, 88, 16)
R_GARETH, R_WILD = (428, 426, 84, 16), (465, 424, 46, 15)
FONT, COLOR = 6, 0x0F
GAP = 10                                         # ticks without a line before the conversation counts as over

VARS = ("SHOWN", "EMPTY", "LINE", "ALL", "WAS_CLICK", "WAS_SPACE", "KILL", "KILL_TTL", "DRAW", "DRAW_WILD")
LABELS = {"S_LINE": b"SKIP LINE\0", "S_ALL": b"SKIP ALL\0", "S_WILD": b"SKIP\0"}
DATA = bytes(4 * len(VARS)) + b"".join(LABELS.values())


def addresses(va: int) -> dict[str, int]:
    a = {n: va + 4 * i for i, n in enumerate(VARS)}
    p = va + 4 * len(VARS)
    for n, s in LABELS.items():
        a[n] = p
        p += len(s)
    return a


def _tick(a) -> str:
    v = {k: f"dword ptr [{x}]" for k, x in a.items()}

    def edge(vk, was, reg):                      # reg = 1 when the key went down since the last tick
        return f"""
    push {vk}
    call dword ptr cs:[{GETASYNC}]
    shr eax, 15
    and eax, 1
    mov {reg}, {v[was]}
    mov {v[was]}, eax
    xor {reg}, 1
    and {reg}, eax"""

    return f"""
    pushad
    cmp {v['KILL_TTL']}, 0
    je no_kill
    dec {v['KILL_TTL']}
    jnz no_kill
    mov {v['KILL']}, 0
no_kill:
    call dword ptr cs:[{GETACTIVE}]
    test eax, eax
    jnz focused
    mov {v['WAS_CLICK']}, 1
    mov {v['WAS_SPACE']}, 1
    xor ebx, ebx
    xor ebp, ebp
    jmp context
focused:{edge(1, 'WAS_CLICK', 'ebx')}{edge(0x20, 'WAS_SPACE', 'ebp')}
    cmp byte ptr [{TYPED}], 0
    je context
    xor ebp, ebp

context:
    xor esi, esi
    cmp dword ptr [{SHOWN_COUNT}], 0
    jle have_context
    mov eax, dword ptr [{MSG_TYPE}]
    cmp eax, 5
    jne not_script
    mov esi, {SHOP}
    cmp dword ptr [{SK_BASE}], {SK_GARETH}
    jne have_context
    mov esi, {GARETH}
    jmp have_context
not_script:
    cmp eax, 3
    jne have_context
    mov eax, dword ptr [{PC_SELECTED}]
    cmp dword ptr [eax*4 + {PC_MODE}], {MODE_TALK}
    jne have_context
    mov esi, {WILD}
have_context:
    test esi, esi
    jnz live

    inc {v['EMPTY']}
    cmp {v['EMPTY']}, {GAP}
    jb hits
    mov {v['EMPTY']}, {GAP}
    cmp dword ptr [{SK_BASE}], {SK_GARETH}
    je over
    mov {v['ALL']}, 0
over:
    mov {v['SHOWN']}, 0
    mov {v['LINE']}, 0
    jmp done

live:
    mov {v['EMPTY']}, 0
    cmp esi, {v['SHOWN']}
    je hits
    xor ebx, ebx
    xor ebp, ebp
    mov {v['LINE']}, 0
    cmp esi, {GARETH}
    je keep_all
    mov {v['ALL']}, 0
keep_all:
    mov {v['SHOWN']}, esi

hits:
    mov edi, {v['SHOWN']}
    test edi, edi
    jz apply
    test ebp, ebp
    jz no_space
    cmp edi, {GARETH}
    je no_space
    mov {v['LINE']}, 1
no_space:
    test ebx, ebx
    jz apply
    cmp edi, {GARETH}
    je hit_gareth
    cmp edi, {WILD}
    je hit_wild
{P.rect_test(*R_LINE, "hit_all")}
    jmp set_line
hit_all:
{P.rect_test(*R_ALL, "apply")}
    jmp set_all
hit_gareth:
{P.rect_test(*R_GARETH, "apply")}
set_all:
    mov {v['ALL']}, 1
    jmp apply
hit_wild:
{P.rect_test(*R_WILD, "apply")}
set_line:
    mov {v['LINE']}, 1

apply:
    test esi, esi
    jz drop_line
    mov ecx, 0x4b
    cmp esi, {WILD}
    jne voice_kind
    mov ecx, 0x43
voice_kind:
    mov eax, dword ptr [{TIMER}]
    test eax, eax
    jl draw
    jz about_to_print
    cmp eax, {WAITING}
    jge waiting
    mov eax, {v['LINE']}
    or eax, {v['ALL']}
    jz draw
    mov dword ptr [{TIMER}], 0xFFFFFFFF
    jmp cut_voice
waiting:
    mov {v['ALL']}, 0
    cmp esi, {WILD}
    jne drop_line
    cmp {v['LINE']}, 0
    je draw
cut_voice:
    mov {v['KILL']}, ecx
    mov {v['KILL_TTL']}, 3
    jmp drop_line
about_to_print:
    mov {v['KILL']}, 0
    mov {v['KILL_TTL']}, 0
drop_line:
    mov {v['LINE']}, 0
draw:
    mov {v['DRAW']}, 0
    mov {v['DRAW_WILD']}, 0
    cmp {v['EMPTY']}, 4
    jae done
    cmp {v['SHOWN']}, 0
    je done
    cmp {v['SHOWN']}, {WILD}
    je draw_wild
    mov {v['DRAW']}, 4
    jmp done
draw_wild:
    mov {v['DRAW_WILD']}, 8
done:
    popad
    ret
"""


def _present(a) -> str:                          # shop and Gareth buttons, just before the screen is shown
    def text(label, r):
        return P.draw_text(FONT, a[label], r[0] + 5, r[1] + 2, COLOR)

    return f"""
    cmp dword ptr [{a['DRAW']}], 0
    je out
    dec dword ptr [{a['DRAW']}]
    pushad
    cmp dword ptr [{a['SHOWN']}], {GARETH}
    je gareth
    cmp dword ptr [{a['SHOWN']}], {SHOP}
    jne none
{text('S_LINE', R_LINE)}
{text('S_ALL', R_ALL)}
    jmp drawn
gareth:
{text('S_ALL', R_GARETH)}
drawn:
    {P.mark_dirty()}
none:
    popad
out:
    ret
"""


def _render(a) -> str:                           # wild button, with the rest of the game's HUD
    return f"""
    cmp dword ptr [{a['DRAW_WILD']}], 0
    je out
    dec dword ptr [{a['DRAW_WILD']}]
    pushad
{P.draw_text(FONT, a['S_WILD'], R_WILD[0] + 4, R_WILD[1] + 2, COLOR)}
    popad
    {P.mark_dirty()}
out:
    ret
"""


def _voice(a) -> str:                            # eax = clip status; negative means finished
    return f"""
    cmp dword ptr [{a['KILL']}], 0
    je out
    push edx
    movzx edx, word ptr [ebp + {VOICE_TYPE}]
    cmp edx, dword ptr [{a['KILL']}]
    jne other
    or eax, 0x80000000
    mov dword ptr [{a['KILL']}], 0
    mov dword ptr [{a['KILL_TTL']}], 0
other:
    pop edx
out:
    ret
"""


def _voice_start(a) -> str:                      # while SKIP ALL runs, do not start clips at all
    return f"""
    cmp dword ptr [{a['ALL']}], 0
    jne out
    jmp {VOICE_START}
out:
    ret
"""


def _speed(a) -> str:                            # chatter 3x faster; quest/journal text and Gareth unchanged
    return f"""
    push dword ptr [{IN_JOURNAL}]
    call {MSG_TIME}
    cmp dword ptr [esp], 0
    lea esp, [esp + 4]
    jne out
    cmp dword ptr [{SK_BASE}], {SK_GARETH}
    je out
    cmp eax, {WAITING}
    jge out
    test eax, eax
    jle out
    push edx
    push ecx
    cdq
    mov ecx, {SPEED}
    idiv ecx
    pop ecx
    pop edx
out:
    ret
"""


def _typed(a) -> str:                            # edx = character, ebx = length typed so far
    return f"""
    test edx, edx
    jz ignore
    cmp edx, 0x20
    jne keep
    test ebx, ebx
    jz ignore
keep:
    jmp {TYPE_CONT}
ignore:
    jmp {TYPE_LOOP}
"""


PARTS = (("tick", _tick), ("present", _present), ("render", _render), ("voice", _voice),
         ("voice_start", _voice_start), ("speed", _speed), ("typed", _typed))


def build_cave(va: int) -> tuple[bytes, dict[str, int]]:
    a, blob, at = addresses(va), bytearray(DATA), {}
    for name, src in PARTS:
        blob += b"\0" * (-len(blob) % 16)
        at[name] = va + len(blob)
        blob += asm.assemble(src(a), at[name])
    return bytes(blob), at


def feat_dialogue_skip(out, sec, alloc, subs) -> str:
    va, (blob, at) = place_cave(out, sec, alloc, build_cave, spare=32)
    subs["tick"].append(("dialogue-skip", at["tick"]))
    subs["present"].append(("dialogue-buttons", at["present"]))
    subs["render"].append(("dialogue-wild-button", at["render"]))
    subs["voice"].append(("dialogue-voice", at["voice"]))
    hook(out, VOICE_SITE, call(VOICE_SITE, VOICE_START), call(VOICE_SITE, at["voice_start"]), "dialogue/voice-start")
    hook(out, SPEED_SITE, call(SPEED_SITE, MSG_TIME), call(SPEED_SITE, at["speed"]), "dialogue/speed")
    hook(out, TYPE_SITE, TYPE_ORIG, jmp(TYPE_SITE, at["typed"], len(TYPE_ORIG)), "dialogue/typed")
    return f"dialogue skip (wild, shop, Gareth, SPACE): {len(blob)} B @ {va:#x}, tick {at['tick']:#x}"
