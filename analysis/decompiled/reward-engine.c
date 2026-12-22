/* ============================================================================
 * reward-engine.c - the GM action queue, the script engine, and gold
 *
 * Reconstructed from analysis/disassembly/gmqueue-*.asm.txt and gold-*.asm.txt.
 * This is the machinery behind 14-guild-reward-system-architecture.md: guild
 * handlers enqueue "talk"/"reply" actions, a per-frame processor drains the
 * queue and runs each reply's script, and the script engine grants the reward.
 * Gold is stored as inventory items, and every operation here is synchronous.
 *
 * Confidence: [C] confirmed, [I] inferred from names, [G] guess. See globals.h.
 * ==========================================================================*/

#include "globals.h"

/* ---- Inventory / gold model -------------------------------------------- [C]
 * Each PC has 56 inventory slots of 0x56 bytes. A slot is "gold" when its
 * type word == 0x32 (50); its amount is a dword; the PC's cached gold total is
 * a separate dword. Gold is therefore just a stack of coin items. */
#define ITEM_SLOT_STRIDE   0x56
#define ITEM_TYPE_GOLD     0x32
#define SLOT_TYPE_OFF      0x298   /* word:  item type            */
#define SLOT_QTY_OFF       0x29e   /* dword: quantity in the slot */
#define PC_GOLD_TOTAL_OFF  0x108   /* dword: cached PC gold total  */
#define PC_SLOT_COUNT      0x38    /* 56 slots */

/* "Give" = the PC receives, "Take" = the PC pays. All four complete within the call - no multi-frame transaction. */

void GivePCGold_(void *pc, int amount);   /* PC RECEIVES: GiveItemToPC_ a gold stack in [C] */
void RemoveAllPCGold_(void *pc, int msgTarget); /* PC SURRENDERS: zero its gold slots+total [C] */
int  TakePCGold_(void *pc, int flag);    /* deduct a specific amount (payment)      [C] */

/* PoolPCGold_(activePC, -1): pool ALL party gold onto activePC.
 * For each party member: count their gold, add to the running total, then make
 * them surrender it; finally activePC receives the whole sum. This is why every
 * request handler calls it - it consolidates the party's money for shopping. [C] */
void PoolPCGold_(void *activePC, int mode)
{
    if (mode != -1) { /* D6Debug_("..."); */ return; }   /* only -1 is used */

    int total = 0;
    int count = g_pcLoopCount;                    /* [0x6b72b8] party size */
    for (int i = 0; i < count; i++) {
        int pcIdx = *(int32_t *)(0x0066E1F0 + i*4);
        void *rec = (void *)(PC_RECORD_BASE + pcIdx * PC_RECORD_STRIDE);
        total += CountPCGold_(rec, -1);             /* how much gold this PC has */
        RemoveAllPCGold_(rec, -1);                     /* they surrender it (zeroed) */
    }
    GivePCGold_(activePC, total);                 /* active PC receives the pool */
}

/* ---- The GM action queue ------------------------------------------------ [C]
 * A small queue at g_gmActionQueue (0x00ABD0D0): a count at +0x160 (max 16) and
 * fixed 14-byte records at +0x164. A record is {pc, type, ..., msgId, ...}.
 * type 6 = "talk", type 3 = "reply button" (from GMOpReply_). */
#define GMQ_COUNT_OFF   0x160
#define GMQ_RECS_OFF    0x164
#define GMQ_REC_STRIDE  14
#define GMA_TALK        6
#define GMA_REPLY       3

/* GMProcessButton_(pc, msgId): APPEND a talk action and return. It does NOT play
 * the speech; the queue is drained later, one step per frame. Non-blocking. [C] */
void GMProcessButton_(int pc, int msgId)
{
    char *q = *(char **)0x00ABD0D0;
    if (!q) return;
    int n = *(int32_t *)(q + GMQ_COUNT_OFF);
    if (n >= 0x10) D6Err_("...queue full...");   /* assert */
    short *rec = (short *)(q + GMQ_RECS_OFF + n * GMQ_REC_STRIDE);
    rec[0] = (short)pc;
    rec[1] = GMA_TALK;        /* type = 6 */
    rec[2] = 0;
    rec[3] = (short)msgId;
    rec[4] = 0;
    *(int32_t *)(q + GMQ_COUNT_OFF) = n + 1;
}

/* GMUpdate_: snapshot a few GM context globals, then run the queue processor. [C] */
void GMUpdate_(void)
{
    char *q = *(char **)0x00ABD0D0;
    /* copy q->[+0x1c/+0x60/+0x64/+0x68] into GM working globals ... */
    GMCodeLoop_();
}

/* GMCodeLoop_: THE per-frame queue processor. Walk each record, dispatch by
 * type through a jump table, run reply scripts via GMExecuteCode_, and compact the
 * queue by shifting later records down over any consumed one. [C] */
void GMCodeLoop_(void)
{
    char *q = *(char **)0x00ABD0CC;               /* g_gmQueueCur */
    for (int i = 0; i < *(int32_t *)(q + GMQ_COUNT_OFF); ) {
        short *rec = (short *)(q + GMQ_RECS_OFF + i * GMQ_REC_STRIDE);
        int type = rec[1];
        int consume = 0;

        switch (type) {                           /* jmp [type*4 + 0x54eedc] */
            /* ... per-type handling; reply/script types set up args and: ... */
            default:
                GMExecuteCode_(/* current reply/script */);   /* runs the reward */
                consume = 1;
                break;
        }

        if (consume) {
            /* remove record i: shift the rest down 14 bytes each, count-- [C] */
            int last = *(int32_t *)(q + GMQ_COUNT_OFF) - 1;
            for (int k = i; k < last; k++)
                memcpy(q + GMQ_RECS_OFF + k*GMQ_REC_STRIDE,
                       q + GMQ_RECS_OFF + (k+1)*GMQ_REC_STRIDE, GMQ_REC_STRIDE);
            *(int32_t *)(q + GMQ_COUNT_OFF) = last;
            /* do not advance i: the shifted-in record occupies slot i now */
        } else {
            i++;
        }
    }
}

/* ---- The script engine -------------------------------------------------- [C]
 * GMExecuteCode_ (VA 0x0054C834, ~8904 bytes, internal loops): a guildmaster-script
 * interpreter. It runs the whole script for a reply in ONE call, which is why
 * the reward is atomic at the frame level. Its callee set is the reward
 * vocabulary - it does not step across frames.
 *
 *   int GMExecuteCode_(script *s) {
 *       for (op in s) {                 // internal bytecode loop [C]
 *           switch (op) {
 *               case GIVE_GOLD:  GivePCGold_(pc, amount);      // reward
 *               case CHARGE:     TakePCGold_(pc, cost);
 *               case GIVE_ITEM:  TakeItemFromPC_(pc, item);
 *               case TAKE_ITEM:  PCHaveItem_/PCHaveQTY_(pc, item);
 *               case LEARN:      ForgetSpell_(pc, spell);
 *               case TRAIT:      GivePCTrait_(pc, trait);
 *               case LEVELUP:    CurrentPCLevel_(pc);
 *               case JOURNAL:    PCJournalEntry_(...);
 *               case SAY:        GMFindKey_/GMResponseMsg_/GMTalkFromPC_;
 *               ...
 *           }
 *       }
 *   }
 * (Opcode names are illustrative; the point is that all reward writes happen
 *  inside this single synchronous call.) [C for the callee set; I for structure] */
int GMExecuteCode_(void *script);

/* ==========================================================================
 * Atomicity conclusion (see 14-guild-reward-system-architecture.md)
 * --------------------------------------------------------------------------
 * A reward is granted entirely inside one GMExecuteCode_ call, on one frame, from
 * GMCodeLoop_. Input is sampled once per frame, so an Exit is processed either
 * the frame before that record runs or the frame after it finishes - never
 * between two of its writes. Candidate A (removing the input gate) therefore
 * cannot tear a reward or corrupt a save; the only open question is what
 * happens to still-queued records if you Exit mid-dialogue (skip vs. late vs.
 * drained), which is a one-shot runtime check, not a data-integrity risk.
 * ========================================================================*/
