/* ============================================================================
 * dialogue-lock.c - how the guildmaster reply lock is armed and released
 *
 * Reconstructed from analysis/disassembly/dialogue-*.asm.txt. These two
 * functions bracket the state that CheckBlockInput_ (input-gate.c) reads: they arm the
 * block timer, build the reply buttons, and set/clear the per-PC NPC-interaction
 * word. The exact per-PC-word protocol is subtle; confirmed steps are [C],
 * name-based inferences [I], and unverified details [G] (Phase 3 watch points).
 * ==========================================================================*/

#include "globals.h"

/* extern globals touched here that aren't the core gate state */
extern int      g_replyDirty;    /* 0x5D7AB0  [G] redraw flag, set 1 on arm/release   */
extern int      g_gmActive;      /* 0x908E90  [G] guildmaster present/active           */
extern int      g_gmContext;     /* 0x5ED438  [G] guildmaster context pointer          */
extern int32_t  g_gmTimer;       /* 0x5F0C60  [G] compared against 10,000,000          */

/* A reply button entry appended to a UI list block at 0x00ABD0D0 (fields at
 * +0x160 = count, then 8*count-strided records). Layout is [I] from the stores. */
struct ReplyButtonList {
    /* ... */
    int32_t count;               /* at +0x160 */
    /* records of 5 int16 fields at +0x164.. : {pcIdx, 3, arg1, clampedIdx, arg2} */
};

/* --------------------------------------------------------------------------
 * GMOpReply_  @ VA 0x0054BA18  (332 bytes)
 *
 * Adds one guildmaster reply button for `pc` and, when that PC already has an
 * NPC-interaction pending, (re)arms the input block timer to 500. Called once
 * per reply option while the guildmaster's menu is being built.
 *
 * [C] confirmed: arms g_inputBlockTimer=500 (only when the per-PC word != 0),
 *     appends a button record, sets g_replyDirty=1, writes 0 to the per-PC word
 *     and -1 to g_dialogueAux.
 * [G] the precise meaning of "per-PC word != 0" gating the arm, and the button
 *     clamp, want a runtime watch.
 * ------------------------------------------------------------------------ */
int GMOpReply_(int pc /*EAX*/, int arg1 /*EDX*/, int arg2 /*ECX*/, int arg3 /*EBX*/)
{
    if (g_pcReplyLock(pc) != 0) {              /* cmp word[pc*12+0x6b38b8],0  */
        g_inputBlockTimer = 500;               /* [C] arm the block timer     */

        /* clamp arg3 into the valid button index range for this PC ([G]) */
        int hi = (int16_t)(*(int16_t *)(PC_REPLY_STRUCT_BASE + pc*12 + 2)); /* word +2, hi16 */
        if (arg3 < 0 || arg3 >= hi)
            arg3 = hi - 1;

        /* append {pc, 3, arg1, arg3, arg2} to the reply button list [I] */
        struct ReplyButtonList *list = *(void **)0x00ABD0D0;
        /* list->records[list->count] = {pc, 3, arg1, arg3, arg2}; list->count++; */
        (void)list;
    }

    /* Always run: clear this PC's interaction word and mark dialogue state.
     * (bx == 0 is stored to the word; ebp == 1 to g_replyDirty.) [C] */
    g_pcReplyLock(pc) = 0;                      /* mov word[pc*12+0x6b38b8],0  */
    g_replyDirty = 1;

    if (g_gmActive != 0 && g_gmTimer == 10000000 /*0x989680*/ && /*cond*/ 1)
        g_gmTimer = -1;                         /* [G] */

    g_dialogueAux = -1;                         /* mov [0x5d928c],-1           */
    return /* button index / status */ 0;
}

/* --------------------------------------------------------------------------
 * GMPurgeMsgQueue_  @ VA 0x0054A7B4  (232 bytes)
 *
 * Releases the reply lock for the WHOLE party: walks every active PC and clears
 * its per-PC interaction word to 0, then drains the NPC message queue. After
 * this, CheckBlockInput_ takes the countdown path for those PCs (no reply menu open).
 *
 * This is the clean, confident counterpart to the arm above. [C]
 * ------------------------------------------------------------------------ */
void GMPurgeMsgQueue_(void)
{
    int count = g_pcLoopCount;                  /* [0x6b72b8] */
    if (count > 0) {
        int gmActive  = g_gmActive;
        int gmContext = g_gmContext;

        for (int i = 0; i < count; i++) {
            int pcIdx = *(int32_t *)(0x0066E1F0 + i*4);   /* PC index table    */
            g_replyDirty = 1;
            g_pcReplyLock(pcIdx) = 0;           /* [C] clear this PC's word    */

            if (gmContext != 0 && g_gmTimer == 10000000 && gmActive != 0)
                g_gmTimer = -1;                 /* [G] */
            g_dialogueAux = -1;
        }
    }

    /* Second pass: flush queued NPC messages (ValidMSGID_ / PopNPCMSG_) so any
     * pending guildmaster lines are consumed. Structural; see the listing. [I] */
    /* ... drain g_dialogueActive messages ... */
}

/* ==========================================================================
 * Takeaway for the input lock
 * --------------------------------------------------------------------------
 * The lock is armed on guild/shop entry (Deep6Smit_ and GMGreet_ both write
 * g_inputBlockTimer = 500) and on each reply button (GMOpReply_). It is
 * released for the party by GMPurgeMsgQueue_. None of these paths reads or
 * writes any reward/quest/gold/journal state - consistent with input-gate.c:
 * the whole subsystem is about guildmaster speech and reply menus.
 * ========================================================================*/
