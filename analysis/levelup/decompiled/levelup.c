/* ============================================================================
 * levelup.c - reconstruction of the DEEP6 (Wizards & Warriors) level-up path
 *
 * Hand-written from the annotated listings in analysis/levelup/disassembly/.
 * NOT buildable code - it names the logic and records exact offsets/addresses
 * so every claim is checkable against the disassembly. Addresses are for the
 * Heuristic Park Patch 1.00 / GOG hotfix2 image (image base 0x00400000; the
 * two builds are byte-identical across this code).
 *
 * Confidence tags:
 *   [C] confirmed  - follows directly from the disassembly/logic
 *   [I] inferred   - follows from recovered names / cross-references (strong)
 *   [G] guess      - plausible but unverified; a runtime question
 *
 * NB on symbol names: names are recovered from the shipped Borland overlay and
 * are usually accurate, but a few are misleading or mis-aliased. Flagged inline.
 * The biggest: RollHpMax_ actually ROLLS TOTAL HP (not "level"), and the
 * function the tools label ClassExpLevel_ (0x0043fd38) is really an effective-level
 * selector. Trust the code, not the name, where flagged.
 * ==========================================================================*/

#include <stdint.h>

/* --- PC record: progression-relevant fields ------------------------------
 * Large per-PC character record; base 0x0065F220, stride 0x27F8 (see
 * decompiled/globals.h). Fields below are relative to the record start.
 * Most 16-bit fields are read as `dword[X] >> 16`, i.e. the word at X+2. */
typedef struct PC {
  /* 0x18 */ int16_t _lo18, gender;   /* [C] word@0x18 = gender (indexes 0x5d490c) */
  /* 0x1a */ int16_t _lo1a, race;     /* [C] word@0x1a = race   (indexes 0x5d49c4, 0x5d4ec0) */
  /* 0x1c */ int16_t _lo1c, klass;    /* [C] word@0x1c = class  (indexes 0x5d4858, 0x5d4c58) */
  /* 0x1e */ int16_t attrib[8];       /* [C] 8 primary attributes, word each, HARD CAP 18.
                                       *     Set by AssignAbilRolls_; raised on level-up by
                                       *     ButtABReq_. attrib[5] (@0x28) = Vitality (HP);
                                       *     attrib[1] (@0x20) governs skill-point count.
                                       *     Two confirmed names in the exe: "Speed","Personality". */
  /* 0x2e */ int16_t skillcap[16];    /* [I] 16 per-skill caps, set by SetClanResist_ (race table + level) */
  /* 0xf0 */ int16_t _lo_ee, bonusPool; /* [C] word@0xf0: hidden "potential" reservoir, rolled
                                         *     Random(0..89) ONCE at creation (CreateChar_
                                         *     @0x441958); drawn down on level-up to grant extra
                                         *     ATTRIBUTE points (see PCLevelUp). Persisted. */
  /* 0xf6 */ int16_t curHP;           /* [C] current hit points */
  /* 0xf8 */ int16_t maxHP;           /* [C] maximum hit points */
  /* 0xfa */ int16_t derivedFA;       /* [I] recomputed on level-up from attribs+level (mana/SP?) */
  /* 0xfe */ int16_t _lofc, cond255;  /* [C] word@0xfe: a 0..255 stat, neutral band 125..175,
                                       *     nudges level-1 HP by +/- (delta/40) */
  /* 0x102*/ int16_t derived102;      /* [I] recomputed on level-up (carry/combat derived stat) */
  /* 0x110*/ int32_t xp;              /* [C] experience points */
  /* 0x114*/ int32_t nextThreshold;   /* [C] XP needed for next level (written by CurrentPCLevel_) */
  /* 0x118*/ int16_t _lo116, level;   /* [C] word@0x118 = character level */
  /* 0x140*/ int16_t skill[16];       /* [C] 16 skills, RAW points, word each. Level = ladder below.
                                       *     Raised +100/point on level-up by ChooseSkill_,
                                       *     and by USE in play (SkillPlusTest_). */
  /* 0x279c..0x27a8 */ uint8_t roleRank[/*...*/]; /* [I] guild/role rank bytes -> EffLevel_ */
} PC;

/* ==========================================================================
 * 0. Global pseudo-random generator - Random_  @ 0x0044cc76   [C]
 *    Classic LCG, multiplier 31415821 (0x1DF5E0D), seed at 0x005D5484.
 *    FREE-RUNNING and global: the only writer of the seed is the LCG itself
 *    (verified with scripts/disasm.py refs 0x5d5484). It is NOT reseeded from
 *    a per-PC value around the HP roll, so level-up HP is genuinely random,
 *    not reproducible per character.
 * ==========================================================================*/
static uint32_t g_rngSeed; /* 0x005D5484 */
int Random(int n) {                       /* returns 0 .. n-1 */
  g_rngSeed = (uint32_t)((int32_t)g_rngSeed * 31415821);
  return (int)(((g_rngSeed >> 16) * (uint32_t)n) >> 16);
}

/* ==========================================================================
 * 1. XP -> level     CurrentPCLevel_  @ 0x004466e4   [C]
 *    Per-class table at 0x5d4858, stride 12: {base, num=3, den=2}.
 *    The cumulative XP to REACH level L is base*2*(1.5^(L-1) - 1), computed by
 *    an integer recurrence with each per-level increment capped at 250000.
 *    (Data: analysis/levelup/data/xp-thresholds-by-class.tsv.)
 * ==========================================================================*/
int32_t g_xpTable[15][3]; /* 0x5d4858: [class] = {base, num, den} */

int CurrentPCLevel(PC *pc, int useCap) {
  int32_t *row = g_xpTable[pc->klass];
  int32_t base = row[0], num = row[1], den = row[2];   /* num=3, den=2 for all classes */
  int32_t threshold = base;      /* cumulative XP boundary */
  int32_t delta = base;          /* per-level increment seed */
  int level = 1;
  if (pc->xp < threshold) { pc->nextThreshold = threshold; return 1; }
  do {
    if (useCap && level == pc->level_cap /*word@0x118*/) return level; /* [C] optional cap arm */
    delta = (num * delta) / den;          /* x1.5 */
    level++;
    if (delta > 250000) delta = 250000;   /* per-level increment cap */
    threshold += delta;
  } while (pc->xp >= threshold);
  pc->nextThreshold = threshold;          /* store boundary for next level */
  return level;
}

/* ==========================================================================
 * 2. HP.  "RollHpMax_" @ 0x00446774 actually ROLLS TOTAL MAX HP for the
 *    character at level pc->level, then GainHitPoints_ applies the positive delta.
 *    Per-class HP die table at 0x5d4c58, stride 8: {die, vitDivisor}.
 *    (Data: analysis/levelup/data/hp-dice-by-class.tsv.)
 * ==========================================================================*/
int32_t g_hpDie[15][2]; /* 0x5d4c58: [class] = {die, vitDivisor} */

int RollTotalHP(PC *pc) {                 /* RollHpMax_ */
  int D   = g_hpDie[pc->klass][0];
  int div = g_hpDie[pc->klass][1];
  int V   = pc->attrib[5];                /* Vitality, word@0x28 */

  /* ---- level 1 ---- */
  int hp = D / 2 + (Random(D - D / 2) + 1) + 5;   /* ~ floor(D/2) + 1..ceil(D/2) + 5 */
  if (pc->cond255 > 175)      hp += (pc->cond255 - 175) / 40;   /* 0..255 stat @0xfe */
  else if (pc->cond255 < 125) hp -= (125 - pc->cond255) / 40;
  if (V > 6)      hp += V / div;          /* level-1 Vitality bonus (deterministic) */
  else if (V < 6) hp -= (6 - V) / 2;
  if (pc->race == 1 || pc->race == 4 || pc->race == 8) hp -= 1;  /* frail races */
  if (hp < 3) hp = 3;

  /* ---- levels 2 .. pc->level ---- */
  for (int lvl = 2; lvl <= pc->level; lvl++) {
    int gain = Random(D) + 1;             /* 1..D */
    if (V >= 6) gain += Random(V / 6);    /* +0 .. V/6 - 1 */
    else        gain -= Random(6 - V);    /* -0 .. (6-V) - 1 */
    if (pc->race == 1 || pc->race == 4 || pc->race == 8) gain -= 1;
    if (gain < 1) gain = 1;
    hp += gain;
  }
  return hp;
}

int GainHitPoints(PC *pc) {                    /* GainHitPoints_ @ 0x004468f0 */
  int newTotal = RollTotalHP(pc);
  int gain = newTotal - pc->maxHP;
  if (gain < 1) gain = 1;                  /* always gain >= 1; maxHP is monotonic */
  pc->maxHP += gain;
  if (pc->curHP > 0) pc->curHP += gain;    /* current HP tracks the gain unless dead/downed */
  return gain;
}

/* ==========================================================================
 * 3. Skill ladder.   RAW skill value -> skill level by repeatedly subtracting a
 *    threshold that starts at 100 and grows x1.5 (floored each step).
 *    (Data: analysis/levelup/data/skill-level-thresholds.tsv.)
 * ==========================================================================*/
int XSkillLevel(PC *pc, int i) { /* @0x00444d20 : skill i's level */
  int raw = pc->skill[i], T = 100, level = 0;
  while (raw >= T) { raw -= T; T = (T * 3) / 2; level++; }
  return level;
}
int SkillLevel(PC *pc, int i) {           /* @0x00444d54 : effective level (+bonus) */
  int level = XSkillLevel(pc, i);
  if (pc->skill[i] != 0 && OKHasTrait(pc, 16)) level += 2;  /* +2 if trait 16 = Enlightenment */
  return level;
}
int SkillAtLevel(int L) {                    /* @0x00444db0 : raw needed to reach level L */
  int total = 0, T = 100;
  for (int k = 0; k < L; k++) { total += T; T = (T * 3) / 2; }
  return total;
}

/* ==========================================================================
 * 4. The master level-up routine.  PCLevelUp_  @ 0x00446e28   [C]
 *    (Confusingly named; it is the whole "gain a level" sequence, calling
 *    CurrentPCLevel_, GainHitPoints_, ButtABReq_, ChooseSkill_, SetClanResist_.)
 *    Loops so that one XP award can raise several levels at once.
 *
 *    EffLevel_(pc, 0) is the function the tools label ClassExpLevel_ @0x0043fd38 -
 *    a role-rank based "effective/target level" (<= pc->level). When the XP
 *    level is behind EffLevel the character is in "catch-up" and gets reduced
 *    points. HasAbility(pc,n) == HasPCTrait_(pc,n) tests a class/role trait.
 * ==========================================================================*/
void PCLevelUp(PC *pc) {
  if (pc->polymorphFlag /*word@0x19c*/) return;
  for (;;) {
    int newLevel = CurrentPCLevel(pc, 0);
    if (newLevel <= pc->level) break;      /* not enough XP for another level */

    int effLevel = EffLevel(pc, 0);        /* aliased ClassExpLevel_ */
    pc->level += 1;                         /* word@0x118++  (one level per pass) */

    /* ---- (a) ATTRIBUTE POINTS  ->  global g_allocPts (0x006ba454) ---------
     * spent by ButtABReq_ : each point = +1 to a chosen attribute (cap 18). */
    int ap = 1;                                        /* base 1 per level */
    if      (HasAbility(pc, 57)) ap += 1;              /* trait 57 = Heroic Legacy: +1 */
    else if (HasAbility(pc, 52)) ap += Random(2);      /* trait 52 = Lucky Charm: +0..1 */
    if (Random(100) < pc->bonusPool + 25) {            /* pool draw 1 (higher pool -> likelier) */
      pc->bonusPool -= (Random(10) + 10); if (pc->bonusPool < 0) pc->bonusPool = 0;
      ap += 1;
    }
    if (Random(200) < pc->bonusPool) {                 /* pool draw 2 */
      pc->bonusPool -= (Random(5) + 5); if (pc->bonusPool < 0) pc->bonusPool = 0;
      ap += 1;
    }
    if (pc->level < effLevel) {                        /* catch-up: RESET + recompute */
      ap = 0;
      if (Random(100) < pc->bonusPool) {
        pc->bonusPool -= (Random(10) + 10); if (pc->bonusPool < 0) pc->bonusPool = 0;
        ap += 1;
      }
      if (HasAbility(pc, 57) && Random(100) < 25) ap += 1;
    }
    int room = 0;                                       /* cap by remaining attribute room */
    for (int i = 0; i < 8; i++) if (pc->attrib[i] < 18) room += 18 - pc->attrib[i];
    if (ap > room) ap = room;
    g_allocPts = ap;                                    /* 0x6ba454 */
    if (ap > 0) ButtABReq(pc);           /* interactive: spend ap on attributes */

    /* ---- (b) HIT POINTS --------------------------------------------------- */
    GainHitPoints(pc);

    /* ---- (c) status/mana attrition rolls (word@0xf0 based) ---------------- */
    /*   several Random rolls that can trim word@0xf0 and mana (word@0xf0/0xf2) */

    /* ---- (d) SKILL POINTS  ->  local `sp` --------------------------------
     * spent by ChooseSkill_ : each point = +100 raw to a chosen skill
     * (+25 if trait 35), skill capped at level 12. */
    int sp;
    if (pc->level >= effLevel) {
      sp = pc->level - 1;
      if (sp > pc->attrib[1] / 4) sp = pc->attrib[1] / 4;  /* attrib[1] governs it */
      if (sp < 1) sp = 1;
    } else {
      sp = 1;                              /* catch-up: 1 skill point */
    }
    for (int k = sp; k > 0; k--) ChooseSkill(pc);       /* one allocation per point */

    /* ---- (e) spells, recompute derived stats ----------------------------- */
    SpellLevelGain(pc);                    /* new spells available */
    SetPCThHc(pc); SetRampUp(pc);     /* to-hit / hit-chance */
    SetClanResist(pc);                     /* refresh 16 skill caps = raceTable + level */
    /* derived102 (@0x102) and derivedFA (@0xfa) recomputed from attribs+level here */
  }
  ReEquip(pc);                             /* redraw sheet */
}

/* ==========================================================================
 * 5. Spend one ATTRIBUTE point.  ButtABReq_  @ 0x0043f348   [C]
 *    "+" raises attrib[i] by 1 (if < 18) and decrements g_allocPts;
 *    "-" refunds: increments g_allocPts and lowers attrib[i].
 * ==========================================================================*/
void ABILButtReq_plus(PC *pc, int i) {
  if (g_allocPts > 0 && pc->attrib[i] < 18) { pc->attrib[i]++; g_allocPts--; }
}

/* ==========================================================================
 * 6. Spend one SKILL point.  ChooseSkill_  @ 0x00445124   [C]
 *    Clicking a skill raises it; attributes shown for inspection (% to next
 *    level + training cost 10000/12500). Skills cap at level 12.
 * ==========================================================================*/
void ChooseSkillReq_raise(PC *pc, int i) {
  if (XSkillLevel(pc, i) >= 12) return;   /* skill cap: level 12 */
  pc->skill[i] += 100;                               /* +100 raw ( ~ +1 level early) */
  if (OKHasTrait(pc, 35)) pc->skill[i] += 25;          /* trait 35 = Quick Learner: +25 more */
}

/* ==========================================================================
 * 7. Creation-time attributes, for context.  AssignAbilRolls_ @ 0x00440ab4
 *    Rolls -> assigned to attrib[0..7] by a per-CLASS priority permutation
 *    (0x5d494c), then + race modifier (0x5d49c4) + gender modifier (0x5d490c),
 *    then raised to per-class minimums (0x5d4b40, floor 1). Leftover points ->
 *    g_allocPts, spent via the same ButtABReq_ path. Same 18 cap applies.
 *
 *    CreateChar_ (@0x00440b94, the caller that finalises a new PC) also:
 *      - rolls the hidden bonusPool:  pc->bonusPool = Random(0..89)   (@0x441958)
 *      - sets level=1, rolls starting HP via RollTotalHP (@0x4411c2)
 *      - seeds the 16 skill caps via SetClanResist_.
 *    Names for races/classes/attributes/traits: see
 *    analysis/levelup/data/names-from-roster-editor.md.
 * ==========================================================================*/
