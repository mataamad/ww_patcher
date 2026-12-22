# Gareth intro-cutscene animation / voice-sync — investigation & fix plan

## User report (verbatim)

> the opening gareth cinematic (which we produced a 'skip all' button for), has 3d character model animations that very badly don't match up with the voice lines.
>
> The like mouth not matching is probably just like the usual old game jank; but 1) i don't remember it being so bad where for the longer voice lines, he'll complete like a single gesture and mouth open and then just stand there until the voice line finishes. SOme (e.g. the first voice line 'something has happened'), are fine because it's a short line and he does one short animation to go with it - mouth move + hand wave.
>
> Some of the later one he appears to do multiple sets of mouth move + hand wave until the end of the voice line, which ends up looking fine too.
>
> I think it's just some lines that are haliriously out of sync with wav length to length of animation.
>
> I have a strong suspiction this is a bug compared to retail 1.0 on old hardware, but not sure if it was introduced by a patch, or timing issues because of modern hardware. the only reason i have this suspicion is because it's like such eggregiously bad syncing on literally the first scene of the game.
>
> The animation doesnt seem like it plays super duper fast though, so i dont think it's the usual 'animation plays as fast as the cpu can handle' kind of thing. I wouldn't be surprised to find that there's a bug causing some of those longer voice lines to not play their animation(s) properly; but even if it matches the original game behaviour, if we were to just repeat some of the animations (ideally just play a couple of the animations one after the other in a randomish order) for longer voice lines I think this would be a big improvement. but first I want to know if there's a concrete bug we can fix, or if the code governing this looks sus in some way.

**Clarification from the owner:** this is **not a bug we introduced** with the skip-all / voice-skip patches — it is base-game behaviour (or a base-game/patch regression) that predates our work.

---

## TL;DR (what the code actually does — already reversed)

I reversed the whole talk-gesture path. Disassembly in `disasm/`; C decomp in
[`decompiled/cutscene-anim.c`](decompiled/cutscene-anim.c) (gesture side) and
[`../gareth-cutscene/decompiled/cutscene-driver.c`](../gareth-cutscene/decompiled/cutscene-driver.c)
(loop + queue side). Addresses = HP Patch 1.00 / GOG 1.0b hotfix2 `deep6.exe`, base `0x400000`.

**The number of talk gestures per line is chosen from the TEXT LENGTH, but the line's
on-screen duration is the VOICE WAV LENGTH. They are two independent clocks, so they only
line up by luck.** That is the "concrete, sus" thing the owner asked about — and it fully
explains the report.

Concretely, when a dialogue line begins, **`ShopMsgStartDialog_` (`0x54AB28`)**:

1. Computes a text-based display time: **`disp = strlen(line)*25 + 500` ms**
   (`0x54ABAA` `strlen*25`, `0x54ABB8` `+0x1F4`).
2. Calls **`AnimRandSeq_(4, 3, buf)`** (`0x4C97F4`) → fills `buf[]` with a **random shuffle of
   the three talk-gesture slots {4, 5, 6}**, avoiding an immediate repeat of the last slot.
   *(The engine already does exactly the "play a couple of animations in a randomish order"
   thing the owner suggested.)*
3. Queues **1, 2, or 3** of those shuffled gestures, gated purely on the text-derived `disp`:
   - always `buf[0]`
   - `+ buf[1]` **iff `disp > 2500 ms`** (`0x54ABE9` `cmp,0x9C4`)
   - `+ buf[2]` **iff `disp > 5000 ms`** (`0x54ABF9` `cmp,0x1388`)
   via `SetNextSeq_` (`0x4C99D8`) into the 4-deep slot queue `g_seqQueue` (`0x90A278…284`).
4. The line then stays on screen until the **voice clip ends** (`CheckDialogQueue_` waits for the talker's
   `_gTalkBit`, see [doc 16](../../16-dialogue-skip-patch-and-wild-npc-handoff.md)).

**`AnimCheck_` (`0x4C9A50`)** ticks the model every frame at a **fixed, time-based rate**
(`g_frameAccum += g_frameDelta`, scaled by float constants `0x5C6F44`/`0x5C6F4C`) — **not one
step per render frame**. This matches the owner's observation that *"the animation doesn't play
super duper fast"* — it is **not** a "runs as fast as the CPU" bug. When a sequence ends,
`AnimCheck_` pulls the next queued slot; if the queue is empty **and** the model is on the idle
slot, it does a coin-flip (`Random_(2)`) — 50% stay idle, 50% pick a random idle-*fidget*
slot 1..3 (slot 3 → 1 in the cutscene). **It never re-queues a TALK gesture on its own.**

### Why the report looks exactly like this

| Owner's observation | Mechanism |
|---|---|
| Short line ("Something has happened") looks fine, one gesture | `disp ≤ 2500` → 1 gesture queued; short WAV ≈ gesture length |
| Longer lines: one gesture, then **stands there** until the voice ends | WAV is longer than `disp` predicted → the 1–3 queued gestures drain, model falls back to idle + occasional fidget for the rest of the WAV |
| Some later lines: multiple gestures, looks fine | Those lines have long TEXT (`disp > 2500`/`5000`) → 2–3 gestures queued, so they happen to fill a long WAV |
| Mouth not matching | genuine "old-game jank" — there is no viseme/phoneme lip-sync at all; the "mouth" is just part of each fixed gesture clip |

The worst offenders are lines with **short text but a long/slow/dramatic WAV** (pauses, drawn-out
delivery). `disp` counts characters, not spoken seconds, so those get only 1 gesture for a long
line → the "single gesture then stand" case, verbatim.

---

## Is it a regression vs retail 1.0? — YES, CONFIRMED. A patch HALVED the gesture-time formula.

**Cross-variant diff done (2026-07-21): retail disc1 vs GOG 1.0b hotfix2 (and HP 1.00 / nocd
hotfix2).** The owner's instinct was right — it is a concrete, patch-introduced regression, and it
is a clean **factor of 2**.

The gesture COUNT is gated by a per-line display time `disp` (thresholds: 2nd gesture at
`disp>2500 ms`, 3rd at `disp>5000 ms` — these thresholds are IDENTICAL in every build). But the
`disp` FORMULA changed:

| Build | `disp` formula | Where |
|---|---|---|
| **Retail disc1 (1.0)** | **`strlen×50 + 1000`** | out-of-line helper `0x4A526C` (`NpcMsgTime_`), called ONLY from ShopMsgStartDialog_ |
| GOG 1.0b hotfix2 | `strlen×25 + 500` | inlined in `ShopMsgStartDialog_` `0x54ABAA…0x54ABB8` |
| HP Patch 1.00 | `strlen×25 + 500` | inlined (identical to GOG) |
| deep6 nocd hotfix2 | `strlen×25 + 500` | inlined (identical to GOG) |

So the patch **halved `disp`** (and inlined the 40-byte helper — that is the 28-byte function-size
difference). With the thresholds unchanged, the gesture tiers now need TWICE the text:

```
                2nd gesture           3rd gesture
retail 1.0:     strlen > 30 chars     strlen > 80 chars
patched (GOG):  strlen > 80 chars     strlen > 180 chars   <-- REGRESSED (half the gestures)
```

**That is precisely the reported symptom** — most cutscene lines now fall in the 1-gesture tier, so
Gareth does one gesture and stands for the rest of a long WAV; only the longest-text lines still
earn 2–3 gestures. Retail queued a 2nd gesture at 30+ chars and a 3rd at 80+, so lines were far
more animated.

Evidence: retail helper disasm saved to
`disasm/retail-ShopMsgStartDialog-disp-helper_0x4a526c.asm.txt`.
The retail formula `×50+1000` is exactly `2 × (×25+500)`. The helper has a single caller (the
gesture path), so the change had **zero collateral** — it only affected talk-gesture count.

Ruled out along the way:
- **Modern-hardware "plays too fast":** confirmed not the cause. `AnimCheck_` is time-based and is
  **mnemonic-identical** (92 insns) retail vs GOG; `CheckDialogQueue_` (the line clock)
  is also **mnemonic-identical** (267 insns); `AnimRandSeq_` identical (56 insns). Neither the frame
  clock nor the line clock changed — only the `disp` constant did.
- **A different theory** (patch switched line-advance from text-timer to WAV-wait): NOT what
  happened — `CheckDialogQueue_` is byte-identical. The line always held on the WAV; the patch just
  halved how many gestures get scheduled to fill it.

---

## Fix options

### Option R — restore retail's gesture cadence, GARETH-ONLY *(BUILT — recommended primary)*

The owner's call: the halving was **probably deliberate for guild/shop NPCs** (they were
over-gesturing), so restore it **only for Gareth's intro cutscene**, leaving every other NPC on the
patched (fewer-gesture) behaviour. That rules out the global threshold edit — instead we make the
restore conditional on the cutscene gate `g_animType (0x90A2A0) == 0x18`.

**`0x18` is Gareth-exclusive (verified):** the intro helper hard-codes `mov eax,0x18` before
`LoadAnim_` (in `InitGareth_`, @`0x4FEA1F`); guild/shop
models pass a base+offset **model id** (`Done*Buttons_` → `[0x5D27D8]+0x12/0x15/…`), never the fixed
`0x18`; and the engine's own cutscene slot-3→1 clamp (`SetAnimSeq_`/`AnimCheck_`) already keys on
`==0x18`. It is the same bracket the skip-all work relies on.

**Implementation (`scripts/apply-cutscene-anim-fix.py`):** a 5-byte detour at `ShopMsgStartDialog_+0x96`
(`0x54ABBE`, the `mov eax,[0x908C8C]` right after `disp` lands in `ECX`) into a 21-byte cave on the
RWX D6PATCH section:

```
cmp  dword [0x90A2A0], 0x18     ; Gareth cutscene?
jne  .skip
add  ecx, ecx                   ; disp *= 2  ==  retail strlen*50 + 1000
.skip:
mov  eax, [0x908C8C]            ; displaced original
jmp  0x54ABC3                   ; back; next insn `mov esi,ecx` propagates the doubled disp
```

`ECX`=disp on entry (`lea ecx,[eax+0x1F4]` @`0x54ABB8`); `AnimRandSeq_` preserves `ECX`/`ESI`, so both
thresholds (`cmp ecx,0x9C4`, `cmp esi,0x1388`) see the doubled value → **exactly retail's gesture
tiers, but only inside Gareth's cutscene.** Guild/shop dialogue is untouched. Flags clobbered
harmlessly (next consumer follows a fresh `cmp eax,-1`). Doubling `disp` (vs halving thresholds) also
keeps this a single localized site and is inert for the voiced cutscene lines' *duration* (the WAV,
not `disp`, holds a voiced line — so even if `disp` feeds a text timer, doubling it here is invisible
except for gesture count).

**Status:** built and in the merged build; not yet confirmed in the game.

### Option B — keep gesturing for the whole voiced line *(optional ceiling, beyond retail)*

Exactly the owner's suggestion, using machinery the engine **already has**. In `AnimCheck_`'s
end-of-sequence handler (`~0x4C9AF7…0x4C9B4A`): **while inside the Gareth cutscene
(`g_animType == 0x18`) AND a voiced line is still playing**, when the slot queue is empty, re-pick
a **random talk gesture (slot 4/5/6)** instead of falling back to idle. This drives continuous,
randomish gestures for the *exact* WAV duration and stops automatically when the line ends.

- "Voiced line still playing": the talker's byte in `_gTalkBit` (`0x92B320`) is 1 while the clip plays.
- Reuses `Random_` + `SetAnimSeq_`, both already called right there. The existing anti-repeat
  (`g_curSlot`) and the shuffle in `AnimRandSeq_` give the "randomish order" for free.
- **Scope the hook tightly to `g_animType == 0x18`** so only the intro cutscene changes; guild/shop
  dialogue keeps its current behaviour (or extend later once verified).

### Option A — count gestures from the WAV length instead of the text

Change `ShopMsgStartDialog_` to derive the gesture count from the actual WAV duration rather than
`strlen*25+500`. More "correct" at the source, but **harder**: the WAV may not be loaded/measured
at the point `ShopMsgStartDialog_` runs (voice load happens in `CheckSFXQueue_` state 0, later), so it needs a
duration lookup or a deferred re-queue. Option B achieves the same visible result without that
dependency.

### Option C — data-only threshold re-time

Lower/remove the `2500`/`5000` thresholds (patch the `0x9C4`/`0x1388` immediates) so 2–3 gestures
queue more often. Trivial and reversible, but still **text-based** — it over-gestures genuinely
short lines and under-covers a short-text/long-WAV line. Useful only as a quick A/B experiment.

**Chosen:** R. If the gestures should fill the whole clip (even retail runs out on a short text with a long clip), add B with
the same `0x90A2A0 == 0x18` test. A and C are not needed.

## If you change this

`AnimCheck_` reads `_gAnimObj` (`0x5D97DC`) every frame without checking for null, so never clear it while the scene runs.
