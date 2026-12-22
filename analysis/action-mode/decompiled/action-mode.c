/* ============================================================================
 * action-mode.c — CURATED re-read of the field-HUD per-PC ACTION-MODE system
 * (the "talk mode" the wild SKIP button checks).
 *
 * Source of truth: the Ghidra corpus —
 *   analysis/decompiled/auto/d6spoke_c/{CheckHOTMODE_,ProcessModeOp_,
 *   SetPCReadyMode_,MovementLoop_,SetActionCursor_}.c   (original overlay names)
 *   analysis/disasm/d6spoke_c/*.asm + cmd_c/Cmd_HK_*.asm    (addresses/constants)
 * This file renames + restructures for READING; it is not compilable. Addresses
 * are HP 1.00 / GOG hotfix2 (base 0x400000). Verified claims are tagged [C].
 *
 * THE MODEL
 * ---------
 * Each party PC has an ACTION MODE — a dword in the array at 0x6B50C0 (original
 * dev name `_gPCReadyMode`, d6glob.c: "what the scribe/parchment-scroll shows").
 * The HUD-selected PC is `_gPCaop` (0x6B72AC — "The Active Character", NOT
 * g_currentPC 0x6B72B4). The mode decides what the left Parchment Scroll lists
 * and where a click on the scroll routes. The manual calls the talk one
 * "Talk Action mode".
 *
 * MODE VALUES seen in code [C]:
 *   0x10        spell list up (cast)
 *   0x11, 0x1F  use-scroll sub-states
 *   0x15        fight (weapons ready)
 *   0x1E        ProcessModeOp_ case 5 (parry/defend family)
 *   0x21        TALK  — lexicon (keyword) scroll is up; scroll clicks -> AdvancePCLexicon_
 *   0x22        thief/steal (per-PC steal timer ticks while in it)
 *   0x23        use
 *   0x24        terrain interaction in progress (disarm trap / hit switch / mount;
 *               written by ProcMsgHITSWACK_/HITSW_/MOUNT_/DELTERROBJ_)
 *   0x46        spec-op (GetSpecOpOption_)
 *   0x47        give
 *
 * EVIDENCE that 0x21 == TALK [C]:
 *   - MovementLoop_ @0x49335C: mode==0x21 (or the reply lock) => the lexicon
 *     is refreshed/advanced (ReplyReq_/LexiReq_) — the keyword scroll.
 *   - MovementLoop_ scroll-click dispatch: reply_lock!=0 OR mode==0x21 =>
 *     AdvancePCLexicon_(_gPCaop, ±1)  (talk replies); other modes route to
 *     ScrollUseOption_/ScrollShopOption_/NetMsg_REQSWAPWEAP_ etc.
 *   - ProcessLexicon_ gate @0x493CBD: clicking a lexicon word needs mode==0x21.
 *   - ProcessModeOp_ case 4 (the Talk action ball) sets mode 0x21 and clears
 *     _gLexiInKey (the NPC Q&A cursor).
 * ==========================================================================*/

#include <stdint.h>

#define PC_ACTION_MODE(pc)   (*(int32_t *)(0x006B50C0 + (pc) * 4))  /* `_gPCReadyMode` */
#define g_tacSelect          (*(int32_t *)0x006B72AC)               /* `_gPCaop` */
#define g_hotkeyModeReq      (*(int32_t *)0x005D7BC4)               /* one-shot; -1 = none */
#define MODE_TALK            0x21

/* ---------------------------------------------------------------------------
 * Cmd_HK_* (cmd.c) — the F-key mode hotkeys. Each is 3 gates + one store of a
 * BALL CODE into g_hotkeyModeReq (0x5D7BC4). [C from cmd_c disasm]
 *   Cmd_HK_Spell_ 0x52C410 -> 1     Cmd_HK_Thief_ -> 2      Cmd_HK_Talk_ -> 4
 *   Cmd_HK_Give_  0x52C4B0 -> 3     Cmd_HK_Use_ 0x52C460 -> 3 (!)
 *   Cmd_HK_Drag_ -> 5             Cmd_HK_Orders_ -> 7
 * NOTE the ball code is the ProcessModeOp_ case, not the mode value. Talk-vs-Thief
 * both storing 3 looks like a symbol-attribution wrinkle in the overlay map (the
 * two bodies are byte-identical); the TALK BALL is case 4 either way — do not
 * key anything off the Cmd_HK_* names without checking the disasm.
 * ------------------------------------------------------------------------- */
void Cmd_HK_AnyMode(void)   /* shape of all of them */
{
    if (noConsoleOpen && bindingsMode != 2 && netControllerReady == 1)
        g_hotkeyModeReq = BALL_CODE_FOR_THIS_KEY;   /* consumed next HUD frame */
}

/* ---------------------------------------------------------------------------
 * CheckHOTMODE_ 0x482414 (d6spoke.c) — consume the one-shot hotkey request.
 * Called from MovementLoop_'s tail whenever g_hotkeyModeReq != -1.
 * ------------------------------------------------------------------------- */
void CheckHOTMODE_(void)
{
    int req = g_hotkeyModeReq;
    if (req == -1) return;
    g_hotkeyModeReq = -1;
    if (pcIsPresent(g_tacSelect) && !pcIsIncapacitated(g_tacSelect))
        ProcessModeOp_(g_tacSelect, req);             /* apply as if the ball was clicked */
}

/* ---------------------------------------------------------------------------
 * ProcessModeOp_ 0x49116C (d6spoke.c) — the ACTION-BALL APPLIER.
 * Maps a clicked action ball (or hotkey code) to a PC action mode and applies
 * it via SetPCReadyMode_ (the only mode writer), plus per-mode UI refresh.
 * ------------------------------------------------------------------------- */
void ProcessModeOp_(int pc, int ballIcon)
{
    switch (ballIcon) {
    case 0:  /* FIGHT  */  SetPCReadyMode_(pc, 0x15, 0, 1); break;   /* or weapon-sheath toggle if already 0x15 */
    case 1:  /* SPELL  */  GetSpellOption_(pc); /* mode 0x10 path */   break;
    case 2:  /* STEAL  */  SetPCReadyMode_(pc, 0x22, 0);    break;
    case 3:  /* (use-scroll; also case 8) */ GetUseOption_(pc); /* 0x11 / 0x1F */ break;
    case 4:  /* TALK   */  SetPCReadyMode_(pc, 0x21, 0);            /* <- mode 0x21 */
                           _gLexiInKey = 0;                  break;
    case 5:  /*        */  SetPCReadyMode_(pc, 0x1E, 0, 0); break;
    case 6:  /* SPECOP */  GetSpecOpOption_(pc); /* 0x46 */       break;
    case 7:  /* GIVE   */  SetPCReadyMode_(pc, 0x47, 0, 1); break;
    }
    /* ... SetBallGlow_ / SetActionCursor_ (mode -> mouse pointer) / lexi refresh ... */
}

/* ---------------------------------------------------------------------------
 * SetPCReadyMode_ 0x482334 (d6spoke.c) — the MODE WRITER (only store site of
 * PC_ACTION_MODE). Name is about the side effect (cancels the queued action);
 * the essential effect is the mode transition. Entering 0x21/0x24 from a non-
 * talk mode SAVES the previous mode + talk-ready params so it can be restored.
 * ------------------------------------------------------------------------- */
void SetPCReadyMode_(int pc, int newMode, int param3, int param4)
{
    if (PC_ACTION_MODE(pc) == 0x24 || newMode == 0x24 ||
        PC_ACTION_MODE(pc) == 0x21 || newMode == 0x21) {
        if ((newMode == 0x24 || newMode == 0x21) &&
            PC_ACTION_MODE(pc) != 0x21 && PC_ACTION_MODE(pc) != 0x24) {
            _gTalkReadyMode[pc]   = PC_ACTION_MODE(pc);   /* save mode to restore   */
            _gTalkReadyData[pc] = _gPCReadyData[pc];   /* save the mode params   */
            _gTalkReadyTarg[pc] = _gPCReadyTarg[pc];
        }
        _gLexiRefresh = 2;                               /* force scroll redraw    */
    }
    PC_ACTION_MODE(pc)  = newMode;                      /* THE mode store         */
    _gPCReadyData[pc]  = param3;
    _gPCReadyTarg[pc]      = param4;
    _gLexiClear = 1;
}

/* ---------------------------------------------------------------------------
 * MovementLoop_ 0x493134 (d6spoke.c) — the field-HUD per-frame handler
 * (3.5 KB; only the mode-relevant skeleton here).
 * ------------------------------------------------------------------------- */
void MovementLoop_(void)
{
    /* ... ambients, compass, HP bars ... */

    if (replyLock(g_tacSelect) || PC_ACTION_MODE(g_tacSelect) == MODE_TALK)
        LexiRefresh_or_AdvancePCLexicon();          /* keyword scroll up in TALK  */

    SetModeButtons_(g_tacSelect);                  /* <- wild skip-button's render
                                                       dispatcher hooks HERE      */
    int hit = ProcessMouseIO_(0);                 /* hotspot hit-test           */

    /* click dispatch by hotspot band: move arrows / MODE BALLS (-> ProcessModeOp_)
       / party portraits / SCROLL WORDS: */
    if (clickedScrollWord(hit)) {
        if (replyLock(g_tacSelect) || PC_ACTION_MODE(g_tacSelect) == MODE_TALK)
            AdvancePCLexicon_(g_tacSelect, dir);            /* talk replies               */
        else if (PC_ACTION_MODE(g_tacSelect) == 0x10) ScrollUseOption_(...);
        else if (PC_ACTION_MODE(g_tacSelect) == 0x23) ScrollShopOption_(...);
        else if (PC_ACTION_MODE(g_tacSelect) == 0x15) NetMsg_REQSWAPWEAP_(...);
    }
    if (clickedLexiWord(hit) &&
        (replyLock(g_tacSelect) || PC_ACTION_MODE(g_tacSelect) == MODE_TALK))
        ProcessLexicon_(...);                          /* @0x493CBD                  */

    if (g_hotkeyModeReq != -1) CheckHOTMODE_();    /* F-key mode switch          */
}
