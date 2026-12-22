/* ============================================================================
 * cutscene-driver.c - the intro cutscene's own frame loop + the NPC "talk"
 *                      queue-advance functions it drives.
 *
 * Decompiled from analysis/gareth-cutscene/disasm/{Deep6GarethTown_,NpcMsgStartDialog_,
 * NpcMsgTerminate_}.asm.txt (HP Patch 1.00 / GOG 1.0b hotfix2; base 0x400000).
 * Companion to analysis/cutscene-anim/decompiled/cutscene-anim.c (the SK-model
 * GESTURE side) and analysis/gareth-cutscene/README.md (the skip-all work).
 *
 * NOTE ON NAMES: NpcMsgStartDialog_ / NpcMsgTerminate_ are MISNOMERS. They are the NPC
 * MESSAGE-QUEUE advance + journal/voice bookkeeping - they do NOT tick the 3D
 * model gesture (that is AnimCheck_/SetAnimSeq_, see cutscene-anim.c). The "done"
 * byte they poke, g_voiceDone[talker] (0x92B320), is what the display-layer
 * WAIT handler watches to know a voiced line has finished.
 *
 * [C] confirmed from disasm, [I] inferred, [G] guess.
 * ==========================================================================*/

#include "globals.h"

extern uint8_t g_voiceDone[];    /* 0x92B320  per-talker voice/anim "done" flag  */
extern int32_t g_spokeState;     /* 0x5D21CC  cutscene loop exit state (==2 ends) */
extern int32_t g_dialogueActive; /* 0x5D9288  NPC msg-queue count                 */
extern int32_t g_talker;         /* 0x908C8C  current talker / greet id           */

/* ==========================================================================
 * Deep6GarethTown_  @ 0x004FF15C  (521 bytes)
 * The "Gareth's Dream" cutscene's OWN per-frame loop (called once by
 * Deep6Town_). It sets up the scene, then spins a loop that ticks the
 * model, renders, ticks dialogue, plays voice, and presents - until the player
 * dismisses it (g_spokeState becomes 2). On exit it tears the whole thing down
 * (stops voice, frees the GM queue, frees Gareth's model via FreeAnim_). [C]
 *
 * RELEVANCE TO THE SYNC BUG: this loop calls AnimCheck_ (model gesture tick)
 * and CheckDialogQueue_ (line-advance tick) once each per frame. The gesture
 * queue is filled per-line by ShopMsgStartDialog_; the line only advances when the voice
 * WAV reports done. So the gesture animation and the line duration are ticked by
 * the SAME loop but governed by DIFFERENT clocks (text-length vs WAV-length).
 * ========================================================================== */
void Deep6GarethTown_(void)
{
    /* --- one-time scene setup (0x4FF162..0x4FF1E8) --- */
    g_spokeStateA = -1; g_spokeStateB = -1;          /* 0x5E9A50/54 */
    /* ... timers, DoneGM/present bookkeeping ... */
    IntroHelper_();                                   /* 0x4FEA10: GMGreet(0x15) etc */
    /* ... */
    g_spokeState = -1;                                /* 0x5D21CC init -1 */

    /* --- the cutscene loop: exits only when g_spokeState == 2 --- */
    do {
        /* ... per-frame housekeeping ... */
        AnimCheck_();                                /* 0x4FF20F tick model gesture  */
        /* ... town render, camera, GMUpdate ... */
        CheckDialogQueue_();                         /* 0x4FF28F tick line advance   */
        CheckSFXQueue_();                                /* 0x4FF294 tick voice engine   */
        /* ... */
        if (g_displayDirty) Present_();               /* 0x4FF2C5 Card_...ToBackBuffer */
        if (IO_KeyDown_(1) & 1)                          /* 0x4FF2CF input event?        */
            g_spokeState = 2;                         /* -> loop will exit            */
    } while (g_spokeState != 2);                      /* 0x4FF2DE */

    /* --- teardown (0x4FF2EA..) --- */
    /* stop voice, DoneDialogWindow_, GMDoneGM_, DoneGM_, ... */
    FreeAnim_();                                    /* 0x4FF330 free Gareth's model */
    g_introPlayed = 0;                                /* 0x5E9A60 */
}

/* ==========================================================================
 * NpcMsgStartDialog_  @ 0x004A6010  (404 bytes)   [MISNOMER - not a model animator]
 * Per-line NPC message-queue bookkeeping for the CURRENT voiced line: marks the
 * talker's voice slot done (g_voiceDone[slot]=0xFF), makes/updates the journal
 * entry, terminates the finished message, relinks the queue, and re-arms the
 * next line's voice via NetMsg_RLOCK_/ValidMSGID_. Returns the display time,
 * len*50 + 1000 ms, or 0x989680 if the line asks a question. Used for WILD lines only. [C]
 * ========================================================================== */
int NpcMsgStartDialog_(int assertZero /*EAX*/)
{
    if (assertZero) D6Err_(0x5C61F4);            /* debug assert */

    int talker = g_talker;                            /* 0x908C8C */
    if (talker != -1) {
        /* if this talker slot already has a live voice record, bail out early */
        if (g_msgRecW[talker] && g_msgRecD[talker]) return -1;  /* 0x628378/488 */
    }
    g_dialogueDirty = 1;                              /* 0x5D9290 */

    /* mark the current line's voice/anim slot "done" so the display WAIT handler
     * (CheckDialogQueue_ type-3) will advance to the next line */
    int slot = g_lineSlot;                            /* 0x908680 */
    if (g_talkerB != -1)                              /* 0x90847C */
        PlayPCTalk_(talker, g_talkerB, 0x43);      /* 0x4D9474 */
    else if (slot >= 0 && slot < 6)
        g_voiceDone[slot] = 0xFF;

    NpcMsgAddKeys_(...);                        /* 0x4A5A84 */
    /* ... NpcTalkAnim_ (0x4A5E1C), MakeNPCJournalEntry_ (0x4A598C),
     *     NetMsg_RLOCK_ (0x430C14), ValidMSGID_ (0x4A63B8) ... */
    return g_npcMsgNPCQA ? 0x989680 : len * 50 + 1000; /* 0x908E90 != 0: wait for the player's answer */
}

/* ==========================================================================
 * NpcMsgTerminate_  @ 0x004A5C90  (396 bytes)  [MISNOMER - queue pop, not anim]
 * The canonical "voice done -> advance to the next line" for TYPE-3 (voiced) and
 * WILD dialogue: run the per-line teardown (NpcTalkAnimEnd_/NetMsg_NPCMDR_) then
 * PopNPCMSG_ to pop the finished line and decrement g_dialogueActive. This is
 * the SAFE per-line advance the skip work reuses; it is NOT the cutscene's type
 * (the Gareth cutscene advances via its own CheckDialogQueue_ tick). [C]
 * ========================================================================== */
void NpcMsgTerminate_(int assertZero /*EAX*/)
{
    if (assertZero) D6Err_(0x5C61D0);
    g_dialogueDirty = 0;                              /* 0x5D9290 = 0 */
    if (g_dialogueActive <= 0) { g_dialogueActive = 0; return; }

    int talker = g_talker;
    if (talker != -1 && g_msgRecW[talker] && g_msgRecD[talker]) {
        if (g_talkerB != -1) NpcTalkAnimEnd_(talker);   /* 0x4A5B78 per-line teardown */
        /* ... resolve the follow-on message record, NetMsg_NPCMDR_ (0x4308C8) ... */
    }
    PopNPCMSG_(0);                                   /* 0x4A5688 pop the line */
    if (g_dialogueActive < 0) g_dialogueActive = 0;
}
