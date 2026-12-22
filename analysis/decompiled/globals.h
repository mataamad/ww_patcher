/* ============================================================================
 * globals.h - named DEEP6 globals referenced by the guild/shop input-lock code
 *
 * These are the absolute addresses the input gate and its neighbours touch, with
 * the friendly names used throughout analysis/decompiled/*.c.  Addresses are for
 * the Heuristic Park Patch 1.00 / GOG hotfix2 image (image base 0x00400000); the
 * two builds are identical across all of this code.
 *
 * Confidence tags:
 *   [C] confirmed  - meaning follows directly from the disassembly/logic
 *   [I] inferred   - meaning follows from the recovered names of the functions
 *                    that write it (strong, but not a runtime watch)
 *   [G] guess      - plausible but unverified; a Phase 3 runtime question
 *
 * Evidence for every read/write is in analysis/data/gate-global-xref.tsv and the
 * per-function listings in analysis/disassembly/.
 * ==========================================================================*/
#ifndef DEEP6_GLOBALS_H
#define DEEP6_GLOBALS_H

#include <stdint.h>

/* --- the input gate's own state ------------------------------------------ */

/* [C] The block-timer countdown. Armed to 500 on guild/shop entry and GM load,
 *     frozen while a message plays, then decremented by the per-frame time delta
 *     until it reaches 0. Nonzero => input is blocked. This single global is the
 *     "wait through the spiel" timer. (CheckBlockInput_ reads+writes it; ~27 sites arm it.) */
#define g_inputBlockTimer  (*(int32_t *)0x005DA92C)

/* [I] Per-frame elapsed time in milliseconds, produced by IgnoreTime_ /
 *     GetFrameRate_ms_ and read by 276 animation/particle sites. The gate
 *     subtracts this from g_inputBlockTimer each frame, so the trailing lock is
 *     ~500 ms of wall-clock once a message ends. */
#define g_frameDeltaMs     (*(int32_t *)0x005D547C)

/* [C] The NPC message-queue COUNT — original name **`_npcMsgIDX` (npc.c)** — nonzero
 *     for the WHOLE conversation (start->end), NOT per line. **SHARED BY BOTH
 *     DIALOGUE VMs, not town-only.** Appended by
 *     DisplayLocalMsg_ (0x4A62DC, `inc` at its tail) for town-GM AND wild lines;
 *     cleared town-side by DoneGM_/InitGM_ and wild-side by DoneNpc_/
 *     InitNpc_ (npc.c). So `>0` also during wild-NPC / narrator / enemy lines —
 *     to tell town from wild, use the line type [0xB074B0] (doc 28).
 *     Also read as a loop bound over the message array [0x908a88]. While >0 the town
 *     input gate holds the timer frozen. NOT a reward flag. */
#define g_dialogueActive   (*(int32_t *)0x005D9288)
#define g_dialogueAux      (*(int32_t *)0x005D928C) /* [G] written -1 beside it on release */

/* [I] The currently-allowed reply/field code band. GMReplyReq_ and the
 *     lexicon code (ReplyReq_, LexiReq_) set these; every shop/guild
 *     request handler reads them. When a reply menu is open the gate accepts a
 *     request code only if base < abs(code) <= base + span (i.e. it is one of the
 *     reply buttons) and blocks everything else. */
#define g_replyBandBase    (*(int32_t *)0x00903C30)
#define g_replyBandSpan    (*(int32_t *)0x00903C2C)

/* [C] Current character index (party cursor). Ubiquitous. */
#define g_currentPC        (*(int32_t *)0x006B72B4)
#define g_pcLoopCount      (*(int32_t *)0x006B72B8) /* [G] party/PC iteration bound */

/* [I] Shared input / mouse-button flag byte - the "_gWipeY" family.
 *     Written by ClearMouseButtons_, ProcessKeyboardIO_/ProcessMouseIO_ and
 *     every *Req_ handler; tested with bit masks 1/3/4/8. When the gate says
 *     "block", the caller writes 0 here to discard the buffered click. */
#define g_inputButtons     (*(uint8_t *)0x006B7408)

/* --- per-character arrays ------------------------------------------------- */

/* [I] Small per-PC struct, 12-byte stride, indexed by g_currentPC. Field +0 is a
 *     16-bit "this PC is in a reply exchange with an NPC/GM" lock. The gate reads
 *     word[g_currentPC*12 + 0x6b38b8]; GMOpReply_ sets/uses it and
 *     GMPurgeMsgQueue_ clears it for the whole party. */
#define PC_REPLY_STRUCT_BASE   0x006B38B8
#define PC_REPLY_STRUCT_STRIDE 12
#define g_pcReplyLock(pc) (*(int16_t *)(PC_REPLY_STRUCT_BASE + (pc) * PC_REPLY_STRUCT_STRIDE))

/* [I/G] Large per-PC character record: base 0x0065F220, stride 0x27F8 (10232
 *     bytes). Holds quest flags, inventory, gold and role data. The Role
 *     Ascension / quest code indexes it as record = 0x0065F220 + pc*0x27F8 and
 *     reads fields at record-relative offsets (e.g. a quest byte near +0x2794).
 *     Only partially mapped; full field layout is Phase 3 work. */
#define PC_RECORD_BASE   0x0065F220
#define PC_RECORD_STRIDE 0x27F8

/* ==========================================================================
 * GM/NPC SCRIPT VM + reward state (town guild reward path; docs 14/15).
 * The town (GMExecuteCode_) and wild (ExecuteCode_) dialogue engines are the SAME
 * bytecode VM and share these interpreter globals. Rewards are opcodes inside
 * the dialogue script, which is why they are reachable mid-conversation.
 * ==========================================================================*/

/* [C] Persistent bytecode instruction pointer for the dialogue script VM. Lives
 *     in a GLOBAL, so the interpreter SUSPENDS and RESUMES across frames (a
 *     coroutine) — a dialogue plays out over many frames from this IP. Fetched+
 *     advanced by GMExecuteCode_ (0x54C834) and ExecuteCode_ (0x4AA258). */
#define g_scriptIP      (*(int32_t *)0x0090803C)
/* [C] Base pointer of the current town/NPC script bytecode block (the code block
 *     from GMDATA.PAK for town, or the *.nvs block for wild). VM reads base[IP]. */
#define g_scriptBase    (*(int32_t *)0x00908478)
/* [C] The "context PC" a reward opcode acts on (give-gold op 0x0E pays this PC,
 *     etc.). MUTABLE during a dialogue — set by GMInitGM_/GMCodeLoop_ (town) and
 *     NpcInitNPC_ (wild). Because it can change mid-script (e.g. the player switches
 *     character), a not-yet-run reward opcode can be misdirected: this is the
 *     non-atomicity the town input lock was protecting (doc 14, CORRECTED). */
#define g_gmCtxPC       (*(int32_t *)0x00908048)

/* [C] GM action/message queue. count at +0x160 (max 16), fixed 14-byte records
 *     at +0x164: {pc, type, ..., msgId, ...}; type 6 = "say a line", 3 = "reply
 *     button". GMProcessButton_ (0x54EC50) APPENDS (non-blocking — it does NOT play
 *     speech); GMUpdate_->GMCodeLoop_ (0x54EEF8) DRAINS it per frame and runs each
 *     reply's script via GMExecuteCode_ (which grants the reward). */
#define g_gmActionQueue  (*(void **)0x00ABD0D0)

/* [C] Gold is INVENTORY ITEMS, not a counter. In each PC's 0x27F8 record: 56
 *     inventory slots of 0x56 bytes; a slot's item-type word is at +0x298 (gold =
 *     type 0x32), its quantity dword at +0x29e; the PC's cached gold total is a
 *     dword at +0x108. The gold primitives (docs 14) edit these synchronously.
 *     GivePCGold_ = PC RECEIVES; RemoveAllPCGold_ = PC SURRENDERS. */
#define ITEM_SLOT_STRIDE     0x56
#define ITEM_TYPE_GOLD       0x32
#define SLOT_TYPE_OFF        0x298   /* word  */
#define SLOT_QTY_OFF         0x29E   /* dword */
#define PC_GOLD_TOTAL_OFF    0x108   /* dword */
#define PC_INV_SLOT_COUNT    0x38    /* 56 slots */

/* ==========================================================================
 * CROSS-SUBSYSTEM globals (dialogue display, render/present, input, cursor).
 * Added from the later threads (wild-NPC dialogue skip -> doc 19; save/load +
 * on-screen render -> doc 21 & analysis/save-load/notes/). These are the engine-
 * wide levers reused by several patches; kept here so there is ONE globals map.
 * ==========================================================================*/

/* ---- dialogue display / line advance ------------------------------------ */

/* [C] The per-line display timer, ticked by CheckDialogQueue_ in town and wild (doc 16):
 *     0 = the line is about to be printed, >0 = on screen, 0x989680 = waiting for the player's
 *     answer, <0 = finished. A line with a voice clip stays until the clip ends, whatever this says. */
#define g_dialogTimer       (*(int32_t *)0x005F0C60)

/* [C] Dialogue message-queue count. >0  <=>  a dialogue line is currently being
 *     shown. This is CheckDialogQueue_'s own entry gate, so it is the robust
 *     "are we in dialogue right now" test (but see the type below: it says which kind). */
#define g_dialogQueueCount  (*(int32_t *)0x005F0C5C)

/* [C] Current dialogue message TYPE, dispatched by CheckDialogQueue_ through 3
 *     jump tables (0x589A3C/0x589A54/0x589A6C): 0-2 = system/instant, 3 = wild NPC
 *     (NpcMsgStartDialog_/NpcTalkAnimEnd_/NpcMsgTerminate_), 4 = narrator (len*50 + 2000 ms),
 *     5 = script line: shops, guilds and Gareth's Dream (ShopMsgStartDialog_).
 *     NOTE: actually a PER-SLOT ARRAY [0xB074B0 + i*4] (queuers write at index
 *     [0x5F0C5C]); slot 0 = the message currently showing, which is what the
 *     dispatch reads. */
#define g_dialogMsgType     (*(int32_t *)0x00B074B0)
/* [C] Current NPC/GM interaction context ptr (arg to NpcMsgStartDialog_ etc.); per-slot
 *     array like g_dialogMsgType. */
#define g_dialogCtxPtr      (*(int32_t *)0x00B070B0)

/* [C] Original name _gGarethLoadedFlag: 1 while the Gareth's Dream scene is loaded. Set by
 *     InitGareth_ (0x4FEA10), cleared when the scene ends. NOT "already played", despite our name:
 *     whether it still has to be played is _gGarethFlag (0x5D2088, in the config file), see doc 23. */
#define g_garethIntroDone   (*(int32_t *)0x005E9A60)

/* [C] "Spoke"/screen state selector (doc 21 save/load: ==9 = load screen). It is
 *     Deep6GarethTown_ (0x4FF15C)'s cutscene-loop exit switch: init -1 @0x4FF1E8, the loop
 *     runs while != 2 and exits to state 2 (interactive town-hub) at 0x4FF2DE. Set to 2
 *     by PlayDeep6_/Deep6PreSpoke_/etc. for normal town-hub. The scene's script ends
 *     with opcode 0x26, which sets it to 2. Setting it yourself between two lines cuts the scene short. */
#define g_spokeState        (*(int32_t *)0x005D21CC)

/* [C] Current SK-model animation TYPE. 0x18 while the Gareth's-Dream head model is
 *     loaded (set by the intro helper's LoadAnim_(0x18) @0x4C9661; reset to -1 by
 *     FreeAnim_/LoadAnim_ in teardown @0x4C9542/0x4C9590). So == 0x18 brackets the
 *     Gareth cutscene EXACTLY (setup->teardown) — the reliable "in cutscene incl. the
 *     trailing-animation phase" gate, unlike [0x5D9288]/[0x908C8C] which go 0 the moment
 *     the text drains. */
#define g_animType          (*(int32_t *)0x0090A2A0)

/* [C] Current SK-model anim OBJECT ptr (0 = none). Ticked each frame by AnimCheck_
 *     (0x4C9A50), which derefs it with NO null-guard (inc [obj+0x20] @0x4C9ADB) — so
 *     freeing it while Deep6GarethTown_ still loops crashes. Only writers: FreeAnim_
 *     (0x4C950C) + LoadAnim_ (0x4C9554). */
#define g_animObj           (*(int32_t *)0x005D97DC)

/* ---- SK-model talk-gesture sequence system ------------------------------- */
/* Full writeup: analysis/cutscene-anim/decompiled/cutscene-anim.c +
 * analysis/cutscene-anim/README-anim-sync.md. The character model plays "slots"
 * 0..6: slot 0 = idle/stand, 1..3 = ambient idle fidgets (slot 3 banned in the
 * cutscene), 4..6 = TALK GESTURES (mouth + hand). ShopMsgStartDialog_ shuffles {4,5,6}
 * and queues 1/2/3 of them per line by TEXT-derived display time; AnimCheck_
 * advances frames (time-based) and pulls the next slot when one ends. */
#define g_curSeq            (*(int32_t *)0x0090A2A8)  /* [C] current sequence id playing */
#define g_seqSlot0          (*(int32_t *)0x005D93D4)  /* [C] slot->seqid table[0]=idle; [1..6] follow (stride 4) */
#define g_curSlot           (*(int32_t *)0x005D93CC)  /* [C] last slot passed to SetAnimSeq_ (anti-repeat) */
#define g_seqQueue0         (*(int32_t *)0x0090A278)  /* [C] 4-deep next-slot queue head; [+4]/[+8]/[+C] follow */
#define g_seqTripleFlag     (*(int32_t *)0x0090A2A4)  /* [I] !=0 => AnimCheck_ advances 3x frames this tick */
#define g_seqFrameAccum     (*(int32_t *)0x0090A2AC)  /* [C] integer sub-frame time accumulator (AnimCheck_) */
#define g_frameDelta        (*(int32_t *)0x005D547C)  /* [C] per-frame time delta added to the accumulator */
/* [C] Global 256-entry animation-sequence NAME table (name-string pointers), indexed by sequence id.
 *     The engine-wide animation vocabulary shared by every creature model; 157/256 are real names
 *     (rest UNDEF-nn). Talk gestures = ids 230/231/232 (TALKA/B/C); idle=READY-0; fidgets READYVARA-3,
 *     SPECIAL1-210/SPECIAL2-211. Full dump: analysis/cutscene-anim/data/animation-vocabulary.txt.
 *     Walked by AnimSeqSet_ (0x509328) debug lister as `%3d %20s`. A model declares which ids it
 *     has via a 256-bit presence bitmask at (model+0x68)+0x6D4 (ASetLoaded_ 0x520C50). */
#define g_seqNameTable      ((const char **)0x005EABA0)

/* ---- render / present (how to draw something VISIBLE) -------------------- */
/* Full writeup: analysis/save-load/notes/render-present-pipeline.md. Summary:
 *  - Canvas is **640x480 16bpp** (owner screen 1024x768 => canvas = screen / 1.6).
 *  - The central 3D viewport (~x100..538,y10..352) is RE-RENDERED every frame
 *    while g_worldActive != 0, so canvas draws THERE are occluded; draw over a
 *    HUD border region (bottom message pane, portrait column, ...) instead.
 *  - Draw LATE (entry-detour of SetModeButtons_ 0x4857DC, just before the
 *    present) and set g_displayDirty=1, else the draw is never flushed. */
#define g_canvasSurface     (*(void **)0x005D23F0)   /* [C] 2D canvas surface (D6_Canvas_FillArea16_ target) */
#define g_displayDirty      (*(int32_t *)0x00617974) /* [C] set 1 to FORCE a present/flush this frame */
#define g_worldActive       (*(int32_t *)0x005F0C8C) /* [C] !=0 => a 3D scene exists -> present re-renders it */

/* ---- field HUD: per-PC ACTION MODES (Fight/Cast/Talk/...) ----------------- */
/* Full table: analysis/data/key-functions.md "Field HUD: per-PC ACTION MODES" +
 * analysis/action-mode/. The HUD's left Action balls / F-key hotkeys set the
 * SELECTED PC's mode; it decides what the Parchment Scroll shows + click routing. */

/* [C] Per-PC ACTION-MODE dword array — original name `_gPCReadyMode` (d6glob.c),
 *     i.e. "what the scribe/scroll shows". Written ONLY by SetPCReadyMode_
 *     (0x482334). Values: 0x10 spell, 0x11/0x1F use-scroll, 0x15 fight,
 *     **0x21 TALK** (lexicon up, scroll clicks -> AdvancePCLexicon_), 0x22 steal,
 *     0x23 use, 0x24 terrain-interact (trap/switch/mount), 0x46 spec-op, 0x47 give. */
#define PC_ACTION_MODE_BASE 0x006B50C0
#define g_pcActionMode(pc)  (*(int32_t *)(PC_ACTION_MODE_BASE + (pc) * 4))
#define MODE_TALK           0x21
/* [C] The HUD-SELECTED PC index ("The Active Character"); the mode/lexicon/click
 *     code indexes per-PC arrays with THIS, not g_currentPC (0x6B72B4). */
#define g_tacSelect         (*(int32_t *)0x006B72AC)
/* [C] Map entrance set by GetEntryPosition_ 0x489D20 (world units; y is UP). */
#define g_entryX            (*(int32_t *)0x006B72CC)
#define g_entryHeight       (*(int32_t *)0x006B72D0)
#define g_entryZ            (*(int32_t *)0x006B72C8)
/* So: "selected PC is in Talk mode" == (g_pcActionMode(g_tacSelect) == MODE_TALK)
 *: the condition for the wild SKIP button. */
/* [C] One-shot hotkey mode request (Cmd_HK_* F-key handlers write a ball code;
 *     CheckHOTMODE_ 0x482414 consumes it -> ProcessModeOp_(_gPCaop, code), resets -1). */
#define g_hotkeyModeReq     (*(int32_t *)0x005D7BC4)

/* ---- input / cursor ------------------------------------------------------ */

/* [C] Mouse cursor position in **CANVAS (640x480) space** (confirmed: a canvas-
 *     space hit-rect matched the drawn button with no scaling). ProcessMouseIO_
 *     (0x43A8DC) compares these to hotspot ("ball") rects to find what's clicked. */
#define g_cursorX           (*(int32_t *)0x0061D910)
#define g_cursorY           (*(int32_t *)0x0061D914)

/* [C] Mouse-button bit map in g_inputButtons (0x6B7408), set by ProcessMouseIO_
 *     from GetAsyncKeyState: bit0(1)=LEFT down, bit1(2)=RIGHT down, bit2(4)/bit3(8)
 *     = secondary L/R states. **GOTCHA:** ClearMouseButtons_ CLEARS this at the top
 *     of the frame and ProcessMouseIO_ SETS it later, so polling it from an early
 *     per-frame hook reads 0 (this broke the first wild-skip attempt, doc 19 §3.5).
 *     For reliable input from a cave hook use GetAsyncKeyState directly: */
#define VK_LBUTTON_MASK 0x01
#define VK_RBUTTON_MASK 0x02
/* [C] USER32!GetAsyncKeyState import thunk. `push VK; call cs:[0xD8032C]; ax<0(=SF)
 *     => key/button currently down`. VK_LBUTTON=1, VK_RBUTTON=2, VK_SPACE=0x20.
 *     Edge-detect (one action per press) with a WAS_DOWN byte in a WRITABLE cave. */
#define GETASYNCKEYSTATE_THUNK  0x00D8032C

/* NOTE on WRITABLE caves: the BEGTEXT code cave is R+X only, so a `mov [flag],..`
 * from a stub FAULTS. Flip BEGTEXT's IMAGE_SCN_MEM_WRITE bit on apply (restore
 * clears it -> byte-identical); see scripts/apply-quicksave-quickload.py.
 * The merged build uses its own writable section instead. Needed for edge-detect (WAS_DOWN) and any per-frame state. */

/* ============================================================================
 * Clickable-hotspot ("ball") system + skill/trait list data  (doc 26)
 * ============================================================================ */

/* [C] The per-frame clickable-hotspot list. SetMField_ (0x43a830)
 *     stores a rect at index [g_hotspotCount] and increments it (cap 128 ->
 *     D6Err_). Reset to 0 each frame. The hit-test (ProcessMouseIO_
 *     0x43a8dc) scans these; the clicked "ball" arrives in EBX in PCSkillBook_'s
 *     dispatch (positive=click, negative=hover, 0=none; value = 1-based index). */
#define g_hotspotCount   0x006B745C   /* live count / next index */
#define g_hotspotX1      0x006B7148   /* word[idx] arrays: x1 / y1 / x2 / y2 */
#define g_hotspotY1      0x006B7048
#define g_hotspotX2      0x006B63C8
#define g_hotspotY2      0x006B62C8
/* [C] Ball/action/tooltip id per hotspot — set BY THE CALLER, indexed by a
 *     per-renderer base that CHAINS (SkillRequest_ return -> TraitRequest_
 *     base -> SetPcstBookFields_ base). ★ Inserting extra hotspots mid-frame
 *     desyncs this from the live-count-indexed coord arrays for everything
 *     downstream (doc 26 §1a). Written by SkillRequest_ @0x5812e9,
 *     TraitRequest_ @0x581091, etc. */
#define g_hotspotBall    0x006B60C8
#define g_skillRangeLo   0x006B72A4   /* skill-ball range lo/count (dispatch abs() range-check) */
#define g_skillRangeCnt  0x006B72A0

/* [C] Blit-count selector: !=0 => each newly-registered Card overlay rect blits
 *     to BOTH flip buffers (count=2). Set 1 around a draw, restore 0. The v16
 *     anti-flicker lever (doc 24/26). */
#define g_blitCountSel   0x005F0CD0

/* [C] In-game SKILLS renderer (SkillRequest_ 0x5811e4) scratch. It HARD-STOPS
 *     at 20 (col X reaches 0x189), so g_skillDrawnCnt is CAPPED at 20 — not the
 *     true total (scan 33 slots word[PC+0x140+i*2]>0 for that). */
#define g_skillDrawnCnt    0x00ACBEB0   /* = final [esp+0x20] - g_skillDrawnStart (capped 20) */
#define g_skillDrawnStart  0x00ACBEB4
#define g_skillMeterVals   0x00ACBEB8   /* per-slot meter values (LoadSkillMeters_ 0x581198 fills, 0x84 B) */
#define g_skillCnt         0x006BA49C   /* ChooseSkillReq_ tail publishes present-skill count here */
#define g_skillBase        0x006BA4A0

/* [C] In-game TRAITS renderer (TraitRequest_ 0x580ffc). The TRUE trait total is
 *     a global (read @0x581025, capped to 10 for display) — no counting loop
 *     needed, unlike skills. Trait ids in g_traitList (dword/pos); names indexed
 *     by trait id at g_traitNames. */
#define g_traitTotal       0x005EFD40
#define g_traitList        0x00ACBE80
#define g_traitDrawnCnt    0x00ACBEAC
#define g_traitDrawnStart  0x00ACBEA8
#define g_traitNames       0x00B05D88

#endif /* DEEP6_GLOBALS_H */
