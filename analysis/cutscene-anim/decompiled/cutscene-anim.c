/* ============================================================================
 * cutscene-anim.c - the SK-model talk-gesture animation subsystem
 *
 * Reconstructed from analysis/cutscene-anim/disasm/*.asm.txt (HP Patch 1.00 /
 * GOG 1.0b hotfix2 deep6.exe; base 0x400000). This is the code that drives the
 * on-screen 3D CHARACTER MODEL gestures during NPC/guildmaster dialogue - most
 * visibly Gareth in the opening "Gareth's Dream" cutscene.
 *
 * WHY THIS FILE EXISTS: the intro cutscene's gestures are badly out of sync with
 * the voice lines (Gareth finishes one gesture then stands still for the rest of
 * a long line). Root cause, now confirmed from the binary: the NUMBER of gestures
 * per line is chosen from TEXT LENGTH (strlen*25+500 ms), while the line's actual
 * on-screen duration is the VOICE WAV length. Two independent quantities -> they
 * only line up by luck. See analysis/cutscene-anim/README-anim-sync.md.
 *
 * Confidence: [C] confirmed from disasm, [I] inferred, [G] guess/needs runtime.
 * Several RTL symbols are MISNOMERS (Borland symbol recovery); flagged inline.
 * ==========================================================================*/

#include "globals.h"

/* ----------------------------------------------------------------------------
 * The single global SK animation model + its playback state.
 *
 * There is exactly ONE "current character model" being animated at a time
 * (Gareth in the cutscene, the guildmaster in a shop, etc). Its object pointer
 * lives at g_skModel (0x5D97DC); AnimCheck_ ticks it every frame and crashes if
 * it is freed mid-loop (the unguarded `inc [model+0x20]`).
 * -------------------------------------------------------------------------- */
struct SKModel {                 /* [I] only the touched fields are named      */
    /* +0x00.. */                /* graphics-object header                     */
    int32_t curFrame;            /* +0x20  current frame counter (integer)     */
    /* ... */
    int16_t *seqTable;           /* +0x68  ptr to sequence table, 6 bytes/entry */
    /* ... */                    /*        entry+0x82 = startFrame (u16)        */
                                 /*        entry+0x84 = endFrame   (u16)        */
    uint8_t  loaded;             /* +0x7D  set to 1 by SKSetModel_            */
};

/* Animation "slots" are indices 0..6 into the g_seqSlots table (0x5D93D4). Each
 * slot maps to a real sequence id for the currently loaded model:
 *      slot 0        = idle / stand                     (the "rest" pose)
 *      slots 1..3    = idle fidgets (random ambient)    (cutscene forbids slot 3)
 *      slots 4..6    = TALK GESTURES (mouth + hand wave) (used while speaking)
 * g_seqSlots is filled per-model by SKSetModel_. [C for the 4..6 talk grouping]
 */
extern int32_t g_seqSlots[7];    /* 0x5D93D4  slot -> sequence-id table         */
extern int32_t g_curSlot;        /* 0x5D93CC  last slot handed to SetAnimSeq_      */
extern int32_t g_curSeq;         /* 0x90A2A8  current sequence id being played   */
extern int32_t g_seqQueue[4];    /* 0x90A278/27C/280/284  4-deep next-slot queue */
extern int32_t g_animType;       /* 0x90A2A0  ==0x18 while the Gareth cutscene runs */
extern int32_t g_tripleFlag;     /* 0x90A2A4  !=0 -> advance 3x frames this tick  */
extern int32_t g_frameAccum;     /* 0x90A2AC  integer sub-frame time accumulator  */
extern int32_t g_frameDelta;     /* 0x5D547C  per-frame time delta                */

/* RTL misnomers used below (Borland recovery got the names wrong):
 *   memset_zero_(dst,0,n)  is symbol `memset_`  (0x5AB580) - zero-fills a buffer
 *   ftol_(x)               is symbol `__CHP` (0x5AB156) - FP->int (truncate)   */

/* ==========================================================================
 * SKSetModel_  @ 0x004C9478  (148 bytes)
 * Bind the loaded model's slot table and reset it to the idle pose. Called once
 * when a character model is put on screen. Zeroes the whole animation queue and
 * accumulator, sets current sequence = slot-0 (idle), and seeks the model to
 * that sequence's start frame. Also stamps camera/scale constants. [C]
 * ========================================================================== */
void SKSetModel_(void)
{
    struct SKModel *m = g_skModel;                 /* [0x5D97DC] */

    /* camera / scale float constants (0x44000000, 0x43800000, 0x44E00000) */
    g_animCam0 = 0x44000000; g_animCam1 = 0x43800000; g_animCam2 = 0x44E00000;
    g_animMisc0 = 0; g_animMisc1 = 0x44000000; g_animMisc2 = 0;

    g_frameAccum = 0;
    g_curSeq     = g_seqSlots[0];                  /* current = idle slot's seq   */
    g_curSlot    = 0;
    g_seqQueue[0] = g_seqQueue[1] = 0;             /* clear the next-slot queue   */
    g_seqQueue[2] = g_seqQueue[3] = 0;

    /* seek model to the START frame of the idle sequence */
    m->curFrame = (uint16_t)m->seqTable[ g_seqSlots[0]*3 + 0x41 ]; /* +0x82/2 */
    m->loaded   = 1;
}

/* ==========================================================================
 * FreeAnim_  @ 0x004C950C  (72 bytes)  [also the cutscene teardown]
 * Free the current model and clear g_animType back to -1. This is the ONLY safe
 * way the Gareth cutscene ends (Deep6GarethTown_ calls it on exit). Clearing
 * g_animType=-1 self-disarms every `g_animType==0x18` cutscene gate. [C]
 * ========================================================================== */
void FreeAnim_(void)
{
    if (g_skModel) GraphObj_Free_(g_skModel);   /* detach/translate out */
    void *prev = g_skModel2;                         /* [0x5D97D8] */
    g_skModel = 0;
    if (prev) Model_Free_(prev);              /* release */
    g_animType = -1;                                 /* [0x90A2A0] disarm cutscene */
    g_skModel2 = 0;
}

/* ==========================================================================
 * AnimRandSeq_(count, n, out)  @ 0x004C97F4  (128 bytes)
 * Produce a RANDOM SHUFFLE of n slot indices drawn from {count, count+1, ...},
 * written to out[0..n-1], avoiding an immediate repeat of g_curSlot for the
 * first pick. ShopMsgStartDialog_ calls AnimRandSeq_(4, 3, buf) -> buf = shuffle of the
 * three talk-gesture slots {4,5,6}. Returns n. [C]
 *
 * >>> This is ALREADY the "play the gestures in a randomish order" behaviour the
 *     owner asked for - the engine has it; the sync bug is purely about HOW MANY
 *     of the shuffled gestures get queued (see ShopMsgStartDialog_). <<<
 * ========================================================================== */
int AnimRandSeq_(int count /*EAX*/, int n /*EDX*/, int *out /*EBX*/)
{
    int pool[16];
    memset_zero_(pool, 0, 0x40);                   /* symbol `memset_` = memset     */

    int m = 0;
    for (int i = 0; i < n; i++) pool[m++] = count + i;   /* pool = count..count+n-1 */

    for (int written = 0; written < m; ) {
        int r = Random_(m);                   /* 0..m-1 */
        /* first pick must not equal the last-used slot */
        if (written == 0 && g_curSlot == pool[r]) continue;
        if (pool[r] == -1) continue;               /* already taken */
        out[written++] = pool[r];
        pool[r] = -1;                              /* mark consumed */
    }
    return m;
}

/* ==========================================================================
 * SetAnimSeq_(slot)  @ 0x004C991C  (132 bytes)
 * Make `slot` (0..6) the CURRENT sequence and seek the model to its start frame.
 * Clamps out-of-range to 0. During the cutscene (g_animType==0x18) slot 3 is
 * remapped to slot 1 (that idle fidget is disallowed on Gareth). Validates the
 * resolved sequence id against the model with ASetLoaded_; falls back to the
 * idle slot if invalid. [C]
 * ========================================================================== */
void SetAnimSeq_(int slot /*EAX*/)
{
    if (g_skModel == 0) return;
    if (slot < 0 || slot > 6) slot = 0;
    if (g_animType == 0x18 && slot == 3) slot = 1;         /* cutscene clamp */

    g_curSeq = g_seqSlots[slot];
    if (!ASetLoaded_(g_skModel, g_curSeq))              /* 0x520C50 validate */
        g_curSeq = g_seqSlots[0];                          /* fall back to idle */

    g_curSlot = slot;
    struct SKModel *m = g_skModel;
    m->curFrame = (uint16_t)m->seqTable[ g_curSeq*3 + 0x41 ]; /* seek to startFrame */
}

/* ==========================================================================
 * AnimIsReady_(...)  @ 0x004C99A0  (56 bytes)
 * Returns 1 if the CURRENT sequence (g_curSeq) equals one of the four "base"
 * slots' sequence ids (slots 0..3 = idle + fidgets), else 0. Writes g_curSeq
 * back unchanged. ShopMsgStartDialog_ uses the result to decide whether to force the
 * model back to idle before queueing talk gestures. Despite the name it does
 * NOT set a sequence. [C]  (its eax/ebx/ecx "args" are actually consumed by the
 * SetNextSeq_ call that follows it at the call site - see ShopMsgStartDialog_.)
 * ========================================================================== */
int AnimIsReady_(void)
{
    int seq = g_curSeq;
    int hit = (seq == g_seqSlots[0] || seq == g_seqSlots[1] ||
               seq == g_seqSlots[2] || seq == g_seqSlots[3]);
    g_curSeq = seq;
    return hit;
}

/* ==========================================================================
 * SetNextSeq_(g0, g1, g2, g3)  @ 0x004C99D8  (120 bytes)
 * Load up to four talk-gesture slots into the 4-deep queue. If the model is
 * currently idle (g_curSeq == slot-0 seq), the first gesture is played IMMEDIATELY
 * via SetAnimSeq_ and the rest are queued; otherwise all are queued and take effect
 * as the current sequence ends. Each slot is clamped to 0..6. [C]
 *
 * Register mapping at the ShopMsgStartDialog_ call site (Borland register call):
 *   eax=buf[0]                       (always: gesture #1)
 *   edx=(disp>2500ms ? buf[1] : 0)   (gesture #2, else idle)
 *   ebx=(disp>5000ms ? buf[2] : 0)   (gesture #3, else idle)
 *   ecx=0
 * ========================================================================== */
void SetNextSeq_(int g0 /*EAX*/, int g1 /*EDX*/, int g2 /*EBX*/, int g3 /*ECX*/)
{
    if (g_curSeq == g_seqSlots[0]) {          /* currently idle -> play now */
        SetAnimSeq_(g0);                        /* start gesture #1 this frame */
        g_seqQueue[0] = g1; g_seqQueue[1] = g2;
        g_seqQueue[2] = g3; g_seqQueue[3] = 0;
    } else {                                   /* mid-animation -> just queue */
        if (g0 < 0 || g0 > 6) g0 = 0;
        if (g1 < 0 || g1 > 6) g1 = 0;
        if (g2 < 0 || g2 > 6) g2 = 0;
        if (g3 < 0 || g3 > 6) g3 = 0;
        g_seqQueue[1] = g1; g_seqQueue[2] = g2;
        g_seqQueue[3] = g3; g_seqQueue[0] = g0;
    }
}

/* ==========================================================================
 * AnimCheck_  @ 0x004C9A50  (336 bytes)   [called every frame by Deep6GarethTown_]
 *
 * Advance the model's animation by a TIME-BASED number of frames (NOT one per
 * render frame -> the gesture speed is independent of CPU/frame-rate; this is
 * why the gestures do NOT run "as fast as the CPU"). When the current sequence
 * reaches its end frame, pull the next slot from g_seqQueue; if the queue is
 * empty AND we are sitting on the idle sequence, do a coin-flip: 50% stay idle,
 * 50% pick a random idle-fidget slot (1..3, clamped 3->1 in the cutscene).
 *
 * >>> THE SYNC PROBLEM IS VISIBLE HERE: once the queued talk gestures (4,5,6)
 *     drain, the model returns to slot-0 idle and only OCCASIONALLY fidgets - it
 *     never re-queues a TALK gesture on its own. For a long voice line whose WAV
 *     outlasts the queued gestures, Gareth just stands. <<<
 *
 * Returns 1 if a tick happened, 0 if not enough time accumulated yet. [C]
 * ========================================================================== */
int AnimCheck_(void)
{
    g_frameAccum += g_frameDelta;                 /* [0x90A2AC] += [0x5D547C] */
    double t = (double)g_frameAccum;
    int frames = ftol_( t * FRAMES_PER_TICK );    /* [0x5C6F44]; symbol `__CHP` */
    if (frames < 1) return 0;                     /* not enough time yet */

    /* keep the fractional remainder for next tick */
    g_frameAccum = ftol_( t - (double)frames * SECONDS_PER_FRAME ); /* [0x5C6F4C] */
    if (g_tripleFlag)                             /* [0x90A2A4] [I] rarely set */
        frames = frames * 3;

    struct SKModel *m = g_skModel;
    for (; frames > 0; frames--) {
        int seq = g_curSeq;                       /* [0x90A2A8] */
        m->curFrame++;                            /* UNGUARDED deref -> crash if freed */
        uint16_t endFrame = (uint16_t)m->seqTable[ seq*3 + 0x42 ]; /* +0x84/2 */
        if (endFrame >= m->curFrame)
            continue;                             /* still inside the sequence */

        /* ---- current sequence finished: choose the next slot ---- */
        g_tripleFlag = 0;                         /* [0x90A2A4] */
        if (g_seqQueue[0] == 0 && seq == g_seqSlots[0]) {   /* queue empty & idle */
            if (Random_(2)) {                            /* coin flip */
                g_idleFidget = Random_(3) + 1;           /* -> slot 1..3 */
                g_seqQueue[0] = g_idleFidget;                 /* (0x90A278) */
            }
        }
        if (g_animType == 0x18 && g_seqQueue[0] == 3)         /* cutscene clamp */
            g_seqQueue[0] = 1;

        SetAnimSeq_(g_seqQueue[0]);                 /* start next slot (0 = idle) */

        /* shift the 4-deep queue down */
        g_seqQueue[0] = g_seqQueue[1];
        g_seqQueue[1] = g_seqQueue[2];
        g_seqQueue[2] = g_seqQueue[3];
        g_seqQueue[3] = 0;
    }
    return 1;
}

/* ==========================================================================
 * ShopMsgStartDialog_  @ 0x0054AB28  (476 bytes)   [called once when a dialogue line begins]
 *
 * THE ROOT-CAUSE FUNCTION for the cutscene sync bug. On each new NPC/GM line it:
 *   1. computes a text-length display time:  disp = strlen(line)*25 + 500  (ms)
 *   2. shuffles the three talk-gesture slots {4,5,6} into buf[] (AnimRandSeq_)
 *   3. QUEUES 1, 2 or 3 of them based on the TEXT-derived disp:
 *          always  buf[0]
 *          + buf[1]  iff disp > 2500 ms
 *          + buf[2]  iff disp > 5000 ms
 *   4. commits per-PC dialogue bookkeeping and starts the voice line.
 *
 * The LINE stays on screen until the VOICE WAV finishes (doc 16). So disp (text) drives the gesture COUNT while the WAV
 * drives the line DURATION. When WAV length > disp, the gestures run out early
 * and Gareth idles for the remainder = the observed desync. [C]
 * ========================================================================== */
int ShopMsgStartDialog_(void)
{
    /* ... voice-slot / SFX-queue setup for the current line (0x54AB44..0x54AB9A);
     *     sets the per-slot voice-done byte [talker+0x92B320]=0xFF etc ... */

    int len  = strlen(g_lineText);                 /* [0x908A88] repne scasb */
    int disp = len*25 + 500;                       /* 0x1F4; display time in ms  */
    /* >>> REGRESSION: RETAIL 1.0 computed disp = len*50 + 1000 (out-of-line helper
     *     0x4A526C). A patch HALVED it to len*25+500 (inlined). Thresholds below
     *     unchanged -> patched builds queue HALF the talk gestures per line = the
     *     Gareth "stands there" bug. Fix R: halve the thresholds (2500->1250,
     *     5000->2500) to restore retail's gesture tiers. See README-anim-sync.md. <<< */

    if (g_greetId != -1 && g_talkerB != -1) {      /* [0x908C8C],[0x90847C]      */
        int buf[16];
        AnimRandSeq_(4, 3, buf);                    /* buf = shuffle{4,5,6}        */

        int g0 = buf[0];                           /* always gesture #1           */
        int g1 = (disp > 2500) ? buf[1] : 0;       /* 0x9C4  gesture #2 iff long   */
        int g2 = (disp > 5000) ? buf[2] : 0;       /* 0x1388 gesture #3 iff longer */

        if (AnimIsReady_())                         /* currently in a base slot?   */
            g_curSeq = 0;                          /*   -> force idle before queue */
        SetNextSeq_(g0, g1, g2, 0);               /* load the queue              */
    }

    /* ... journal-key commit (MakeGMJournalEntry_), per-PC reply words, ValidMSGID_,
     *     returns the display time ... */
    return g_npcMsgNPCQA ? 0x989680 : disp;        /* 0x908E90: the line asks a question, wait for the answer */
}

/* ==========================================================================
 * FIX SURFACES (see the plan for the chosen approach)
 * --------------------------------------------------------------------------
 * (R, SHIPPED - GARETH-ONLY) restore retail's gesture cadence for the intro cutscene
 *     ONLY (the halving was deliberate for guild/shop NPCs). Detour @0x54ABBE into a
 *     cave: `if [0x90A2A0]==0x18 { ecx += ecx; }` (double disp -> retail len*50+1000)
 *     then replay the displaced `mov eax,[0x908C8C]`; ESI picks up the doubled disp at
 *     the next insn. Gated on g_animType==0x18 (Gareth-exclusive). Guild/shop untouched.
 *     scripts/apply-cutscene-anim-fix.py.
 * (B, optional ceiling) AnimCheck_ end-of-sequence handler: while g_animType==0x18
 *     AND a voiced line is still playing, when the queue empties re-pick a random
 *     TALK gesture (4..6) instead of falling to idle. Continuous randomish
 *     gestures for the exact WAV duration. Reuses Random_ + SetAnimSeq_.
 * (A) ShopMsgStartDialog_: derive the gesture count from the WAV length instead of `disp`
 *     (harder - the wav may not be measured yet at this point).
 * (C, data-only) lower the 2500/5000 thresholds so more gestures queue (crude,
 *     still text-based, over-gestures short lines).
 * ========================================================================== */

/* ==========================================================================
 * AnimSeqSet_  @ 0x00509328  (624 bytes)   [debug model/anim viewer]
 * The engine's built-in sequence LISTER (prompts "Enter AnimSequence Set", etc).
 * Reveals the whole animation-vocabulary model: it walks sequence ids 0..255,
 * tests the CURRENT model's presence bitmask, and for each present id prints
 * "%3d %20s" (running index + the id's global NAME). This decompilation is why
 * we know the vocabulary + the talk-gesture ids. [C]
 *
 *   g_seqNameTable (0x5EABA0)  : const char*[256], id -> name ("TALKA-230", ...)
 *   presence bitmask           : bit `id` at (model+0x68)+0x6D4  (32 bytes = 256 bits)
 *   157/256 ids are real names; the rest are "UNDEF-nn".
 *   Talk gestures = ids 230/231/232 = TALKA/TALKB/TALKC (dialogue slots 4/5/6).
 * Full vocab dump: analysis/cutscene-anim/data/animation-vocabulary.txt.
 * ========================================================================== */
void AnimSeqSet_(void)
{
    struct SKModel *m = g_curDebugModel;          /* [0x5EAFAC] */
    uint8_t *bitmask = (uint8_t *)m->seqTable + 0x6D4;   /* (model+0x68)+0x6D4 */
    int shown = 0;                                /* [0x5EAFA4] running display index */
    for (int id = 0; id < 256; id++) {
        if (!((bitmask[id >> 3] >> (id & 7)) & 1))   /* sequence id present in THIS model? */
            continue;
        const char *name = g_seqNameTable[id];    /* [0x5EABA0 + id*4] */
        Text_DSTR_(/*fmt*/"%3d %20s", shown, name); /* draw id+name row */
        shown++;
    }
    /* ... then reads a numeric selection (Text_FGSTR input) into the active
     *     AnimSequence set; the rest of the routine handles that input ... */
}
