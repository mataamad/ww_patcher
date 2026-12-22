/* ============================================================================
 * input-gate.c - the shared guild/shop input lock added by Patch 1.00
 *
 * Reconstructed C for the 124-byte gate helper `CheckBlockInput_` and the way its 35
 * callers use it, plus a structural skeleton of `Deep6Smit_` (the Smith
 * guild main loop that arms the timer). Hand-written from the disassembly in
 * analysis/disassembly/gate-*.asm.txt; every line maps to real instructions.
 *
 * Reconstruction, not decompiler output. Logic marked [C] is confirmed by the
 * disassembly; anything softer is flagged. See globals.h for the state.
 *
 * ---- Naming lineage (important) -------------------------------------------
 * Patch 1.00 ADDED the 124-byte `CheckBlockInput_` and its global `_gBlockInput`;
 * retail has neither. `Deep6Smit_` is the Smith screen loop in both (2944 bytes in
 * retail, 2976 in Patch 1.00). The gate is called from 35 request handlers; a
 * nonzero return tells each of them to throw the current input away. (Older notes
 * say a function was renamed. It was not: our symbol names were shifted by one.)
 * ==========================================================================*/

#include "globals.h"
#include <stdlib.h>   /* abs */

/* --------------------------------------------------------------------------
 * CheckBlockInput_  @ VA 0x004D29C8  (file offset 0x000C2DC8, 124 bytes)   [C]
 *
 * The shared gate. `request` is the request/button code the caller is about to
 * act on (the callers load it into EDX and pass it in EAX). The return value is
 * a "block" amount: 0 means "let this input through", nonzero means "discard it".
 *
 * Candidate A replaces the first three bytes (push ebx/ecx/edx) with
 * `xor eax,eax; ret`, i.e. it makes this whole function `return 0;`.
 * ------------------------------------------------------------------------ */
int CheckBlockInput_(int request)
{
    int timer = g_inputBlockTimer;             /* mov ecx,[0x5da92c]           */

    if (g_pcReplyLock(g_currentPC) != 0)
    {
        /* A reply menu is open for the current PC. Only codes inside the reply
         * band count as pressing one of the reply buttons; everything else
         * (Exit, buy, sell, screen change) is blocked AND re-arms the timer, so
         * the lock never lapses while the menu is up. [C] */
        if (abs(request) <= g_replyBandBase)
            timer = 500;                                   /* below the band  */
        else if (abs(request) <= g_replyBandBase + g_replyBandSpan)
            timer = 0;                                     /* a reply button  */
        else
            timer = 500;                                   /* above the band  */
    }
    else
    {
        /* No reply menu. This is the plain "guildmaster is talking" path. */
        if (g_dialogueActive > 0)
        {
            /* A message is still playing: FREEZE the timer (leave it as-is) so
             * input stays blocked for the entire duration of the speech. This
             * is the core of "wait through the whole spiel". [C] */
        }
        else if (timer <= g_frameDeltaMs)
        {
            timer = 0;                     /* message done and timer elapsed  */
        }
        else
        {
            timer -= g_frameDeltaMs;       /* tick the ~500 ms trailing lock  */
        }
    }

    g_inputBlockTimer = timer;             /* mov [0x5da92c],ecx              */
    return timer;                          /* nonzero => caller cancels input */
}

/* --------------------------------------------------------------------------
 * The canonical caller pattern (all 35 sites are identical in shape). [C]
 *
 * Verified byte-exact at every site: `call CheckBlockInput_; test eax,eax; je skip;`
 * then the cancel. Because a zero return jumps straight to `skip`, Candidate A
 * (CheckBlockInput_ -> return 0) makes every caller keep its input. Concrete example
 * from Deep6Smit_ @ 0x004D2B82 (see gate-Deep6Smit.asm.txt):
 * ------------------------------------------------------------------------ */
static void caller_uses_gate(int request, int *inputStateEbp)
{
    if (CheckBlockInput_(request) != 0) {          /* call; test eax,eax             */
        /* blocked: throw the click away */
        *inputStateEbp ^= request;         /* xor ebp,edx  (clear input bits) */
        g_inputButtons = 0;                /* mov [0x6b7408],ecx (ecx==0)     */
    }
    /* je skip: if allowed, fall through with the input intact */
}

/* --------------------------------------------------------------------------
 * Deep6Smit_  @ VA 0x004D2A44  (2976 bytes)   [C for the parts shown]
 *
 * The Smith guild screen's main loop (also in retail).
 * Only the input-lock-relevant skeleton is reconstructed here; the body is the
 * pre-existing shop loop. Full listing: gate-Deep6Smit.asm.txt.
 *
 * The two Patch-1.00-relevant facts are (1) it ARMS g_inputBlockTimer to 500 on
 * entry, and (2) its main loop calls the new CheckBlockInput_ gate and clears the input
 * on a nonzero return (the caller pattern above).
 * ------------------------------------------------------------------------ */
void Deep6Smit_(void)
{
    Card_SetTimerThread_(1);
    UseMousePointer_(/* ... */);
    ClearKeyStates_();
    ClearMouseButtons_();                    /* sample the mouse this frame    */

    InitShopOp_();
    InitSmit_();
    g_inputBlockTimer = 500;                /* [C] ARM the block timer  @0x4d2a8f */
    GMInitSpoke_();
    GMInitGM_(/* guildmaster greeting -> starts a message, sets g_dialogueActive */);
    GMGreet_(g_currentPC);                   /* also arms the timer to 500     */
    SmitReq_();

    for (;;) {                              /* the shop/guild event loop      */
        /* ... draw, handle buffered keys, shop balls, etc. ... */

        ProcessMouseIO_(2);
        int request = ProcessKeyboardIO_(2);
        if (CheckBlockInput_(request) != 0) {       /* [C] the gate  @0x4d2b82        */
            /* blocked this frame: discard the buffered click */
            g_inputButtons = 0;             /* mov [0x6b7408],ecx  @0x4d2b8f  */
        }
        /* ... dispatch the (possibly now-cleared) request to buy/sell/exit ... */

        /* ... loop exit conditions (DrawMain_, screen change) ... */
    }
}

/* ==========================================================================
 * Why this is a dialogue lock, not a reward lock
 * --------------------------------------------------------------------------
 * Every input CheckBlockInput_ reads is dialogue/UI/timer state (globals.h). None is
 * written by any XP/gold/journal/rank/quest routine (proven by the full global
 * cross-reference). So the gate literally cannot tell "no completed quest" from
 * "reward committing" - it only knows "a message is playing / a reply menu is
 * open". That is why:
 *   - ordinary no-reward visits are slow (you wait out msg 0x336 + ~500 ms), and
 *   - a safe reward-only patch (Candidate B) cannot be produced by editing this
 *     function's condition; the protection has to move to the reward commit path
 *     (see reward-paths.c). Candidate A simply makes this `return 0;`.
 * ========================================================================*/
