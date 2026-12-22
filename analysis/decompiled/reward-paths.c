/* ============================================================================
 * reward-paths.c - quest turn-in and Role Ascension (Phase 3 reference)
 *
 * Reconstructed from analysis/disassembly/reward-*.asm.txt. These are the paths
 * whose irreversible writes Candidate B must protect. Static reading localises
 * the commit points but CANNOT confirm their exact ordering or where every
 * reward field is written - those are the Phase 3 runtime questions, flagged [G]
 * below. Do not treat the [G] parts as settled.
 *
 * Confidence: [C] confirmed by disassembly, [I] inferred from names, [G] guess.
 * ==========================================================================*/

#include "globals.h"

/* message-string IDs passed to GMProcessButton_ (guildmaster speech) */
enum {
    MSG_SMIT_QUEST_REWARD   = 0x335,   /* played when a qualifying quest is found */
    MSG_SMIT_QUEST_NOREWARD = 0x336,   /* the "no reward" spiel the player waits through */
    MSG_ROLE_CANT           = 0x384,   /* Role Ascension refused (can't afford / not yet) */
};

extern int  CreateGuildSpecials_(int questSlot);          /* returns qualifying count */
extern void GMProcessButton_(int pc, int messageId);     /* starts guildmaster speech */
extern void Deep6BuySellGuild_(int arg);                 /* gated buy/sell request loop */
extern int  GetGUILDRolePrice_(int pc, int role); /* the COST calculator */
extern void TakePCGold_(void *pcRecord, int flag);   /* irreversible gold deduction */
extern int  GuildTrainRole_(int pc, int role);

/* --------------------------------------------------------------------------
 * Deep6GUILDSpecial_  @ VA 0x004CF22C  (96 bytes)
 *
 * Smith-guild quest turn-in entry. Asks CreateGuildSpecials_ whether the current PC
 * holds a qualifying quest item; branches to the reward speech + buy/sell loop,
 * or to the "no reward" speech. [C for the control flow / message IDs]
 * ------------------------------------------------------------------------ */
void Deep6GUILDSpecial_(int questSlot /*EAX*/)
{
    int pc = g_currentPC;
    /* early read of a per-PC quest byte: byte[0x6619b4 + pc*0x27F8 + questSlot] */
    /* (kept in bl; used inside the reward path) [I] */

    int qualifying = CreateGuildSpecials_(questSlot);   /* count of qualifying items */

    if (qualifying <= 0) {
        /* THE reported case: nothing to reward, but you still wait out this line
         * because GMProcessButton_ sets g_dialogueActive and CheckBlockInput_ freezes input
         * for its whole duration. [C] */
        GMProcessButton_(pc, MSG_SMIT_QUEST_NOREWARD /*0x336*/);
        return;
    }

    /* A qualifying quest is present. [C] */
    GMProcessButton_(pc, MSG_SMIT_QUEST_REWARD /*0x335*/);
    Deep6BuySellGuild_(questSlot);

    /* RESOLVED (see 14-guild-reward-system-architecture.md and reward-engine.c):
     * the reward is NOT granted in this function. GMProcessButton_(pc, 0x335) only
     * ENQUEUES a guildmaster line; the per-frame queue processor (GMCodeLoop_)
     * later runs that line's script through GMExecuteCode_, which grants gold/items/
     * spells/traits/level in one synchronous call. So the reward is data-driven
     * (guildmaster script) and atomic at the frame level. (XP via MonsterUpdate_ is a
     * separate COMBAT path - D6ProcessSystem_ - not a guild reward.) [C/I] */
}

/* --------------------------------------------------------------------------
 * SMITGUILDNewRole_  @ VA 0x004CE678  (184 bytes)
 *
 * Role Ascension for the smith guild. Checks eligibility, prices the ascension
 * (via the shared cost function below), refuses if unaffordable, else deducts
 * gold. This is the "non-atomic state-changing interval" the project anticipated
 * for Role Ascension. [C for the structure; gold arithmetic partly [G]]
 * ------------------------------------------------------------------------ */
int SMITGUILDNewRole_(int pc /*EAX*/, int role /*EDX*/)
{
    /* edi = pc*0x27F8 -> this PC's big character record */
    /* signed per-PC/role gate byte; < 0 means "not available", skip to done [C] */
    if ((int8_t)*(int8_t *)(0x006619CB + pc*PC_RECORD_STRIDE + role) < 0)
        goto done;

    int state = *(int32_t *)(0x006BA500 + role*4);   /* per-role config dword */
    if (state == 3) goto done;      /* [I] already at max role for this guild  */
    if (state != 1) return 0;       /* [I] not currently eligible              */

    /* eligible: price it */
    int price = GetGUILDRolePrice_(pc, role);   /* shared cost calc      */
    int threshold = *(int32_t *)(0x0065F328 + pc*PC_RECORD_STRIDE); /* PC gold? [G] */

    if (price > threshold) {
        GMProcessButton_(pc, MSG_ROLE_CANT /*0x384*/);   /* can't afford / not yet */
        return 0;
    }

    /* affordable path */
    int amount = *(int32_t *)(0x0066196A + pc*PC_RECORD_STRIDE) >> 16; /* signed hi16 [G] */
    if (amount < 0) return 0;

    void *pcRecord = (void *)(PC_RECORD_BASE + pc*PC_RECORD_STRIDE);   /* 0x65F220 + pc*0x27F8 */
    TakePCGold_(pcRecord, -1);    /* [C] IRREVERSIBLE: deduct the ascension cost */
    /* word[0x66196C + pc*0x27F8] -= amount;   // per-PC counter adjust [G] */

done:
    /* [G] PHASE 3: GuildTrainRole_ is called unconditionally here after gold
     * was removed. The actual guild
     * RANK/ROLE increment is not clearly visible in this function - it may live
     * in GuildTrainRole_ or the caller (Deep6SMITGUILDRole_). This
     * is exactly the commit that must not be interrupted or repeated: confirm at
     * runtime whether an early Exit can land between TakePCGold_ and the rank
     * write (double-charge / double-ascend risk). */
    GuildTrainRole_(pc, role);
    return 1;
}

/* --------------------------------------------------------------------------
 * GetGUILDRolePrice_  @ VA 0x0052F914  (120 bytes)
 *
 * The shared ASCENSION COST calculator: a jump table
 * on the role type returning a gold price derived from the PC's current level
 * (the top byte of a per-PC/role dword). The other guilds' *NewRole_
 * functions delegate their pricing here. [C for it being a pure price function]
 *
 * Returned prices by role-type index (role-4):
 *   default (>10) .... 25000 (0x61A8)
 *   case A ........... 500   (0x1F4)
 *   case B ........... (level+1) * 750
 *   case C ........... poly(level)*4 + 500
 *   case D ........... poly(level)*8 + 1000
 * (poly(level) = ((level*31)*4 + level) ; exact constants in the listing.)
 * ------------------------------------------------------------------------ */
int GetGUILDRolePrice_(int pc /*EAX*/, int role /*EDX*/)
{
    int idx = role - 4;
    /* per-PC/role dword at 0x6619CC + pc*0x27F8 + idx; top byte is the level [I] */
    int level = *(int32_t *)(0x006619CC + pc*PC_RECORD_STRIDE + idx) >> 24;

    if ((unsigned)idx > 10)
        return 25000;               /* default cap */

    switch (idx) {                  /* jump table at 0x0052F8E8 */
        case /*A*/ 0: return 500;
        case /*B*/ 1: return (level + 1) * 750;
        case /*C*/ 2: return ((level*31)*4 + level)*4 + 500;
        case /*D*/ 3: return ((level*31)*4 + level)*8 + 1000;
        default:      return 25000;
    }
}

/* ==========================================================================
 * Phase 3 commit map (what to breakpoint)
 * --------------------------------------------------------------------------
 *   TakePCGold_      0x004CC94C   irreversible gold deduction (ascension)
 *   PoolPCGold_   0x004CCA48   irreversible gold clear
 *   MonsterUpdate_          0x004A2E64   XP grant (quest reward)
 *   CreateGuildSpecials_  0x004D3980   quest qualification / flag marking
 *   LoadPCJournals_    0x0056B4FC   journal (JOURNAL.*) commit to disk
 *   GuildTrainRole_ 0x0052F98C   called post-deduction; may apply the rank [G]
 *
 * Candidate B should make the window from the first of these through the last
 * required write non-interruptible (or have the Exit handler refuse while it is
 * pending) - NOT reintroduce CheckBlockInput_'s broad speech lock.
 * ========================================================================*/
