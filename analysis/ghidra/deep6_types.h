/* deep6_types.h — curated data types for the DEEP6 (Wizards & Warriors) decomp corpus.
 *
 * Parsed into the Ghidra project by Deep6Dump.java and applied
 * to the global bases listed in scripts/ghidra_dump.py's GLOBAL_TYPE_OVERRIDES. Type propagation
 * then carries the struct pointers through the call graph.
 *
 * RULES:
 *  - Plain C only — Ghidra's C parser has NO preprocessor/system headers, so NO #include, NO stdint.
 *    Use int(4) / short(2) / char(1) / void. Sizes are decimal (hex in comments) to avoid parser quirks.
 *  - ACTIVE fields (uncommented) must be CONFIRMED [C]; a wrong active field silently mis-renders every
 *    access. INFERRED / [I] / cross-record-ambiguous fields are captured as block comments below their
 *    struct so the knowledge is recorded and can be promoted to a real field once verified.
 *  - Evidence: analysis/decompiled/globals.h and doc 25 (25-stats-combat-magic-and-skills.md).
 *
 * STATUS: iteration 1 — only PcRecord.gold_total is active. The commented offset maps below (from
 * doc 25, mostly [C]) are the promotion backlog; the blocker is confirming which record base each
 * offset keys off (there are at least THREE per-combatant blocks — see the note under PcDetail).
 */

/* ===== ENUMS (decomp-improvement-plan.md #6) ==============================================
 * Symbolic names for recurring magic values. Applying an enum as a global/field/param TYPE makes
 * constant comparisons render by NAME (e.g. `_gKeeperNum == SKANIM_GARETH_CUTSCENE`, not `== 0x18`).
 * Only members CONFIRMED [C] are listed; a partial enum is fine (unlisted values render numeric).
 * APPLICATION STATUS is noted per enum — several are captured here for knowledge / future use but
 * not yet wired to a type, because this engine reaches most of these values indirectly (jump-table
 * dispatch) rather than by direct `== const` compares, so a global-type would render nothing. */

/* SK anim-type at _gKeeperNum / g_animType (0x90A2A0). APPLIED (scripts/ghidra_dump.py ENUM_TYPED_GLOBALS).
 * LoadAnim_/FreeAnim_ write -1 (none); the intro helper LoadAnim_(0x18) sets 0x18, which brackets
 * the Gareth "dream" cutscene exactly (key-functions.md). Read-compared only against 0x18. */
enum SkAnimType {
    SKANIM_NONE            = -1,     /* [C] no SK anim active (head-model freed) */
    SKANIM_GARETH_CUTSCENE = 0x18,   /* [C] the Gareth's-Dream head-model cutscene */
};

/* Dialogue line msg-type at _gDialogQueueType / g_dialogMsgType (0xB074B0). NOT APPLIED: CheckDialogQueue_
 * dispatches on it via 3 six-entry jump tables (0x589A3C/54/6C), not `== const`, so a global-type
 * renders nothing today. Kept as the documented value map (key-functions.md dispatch tables). */
enum DialogMsgType {
    DLGMSG_VOICED  = 3,   /* [C] voiced NPC line (wild + the Gareth cutscene); parks on the wav */
    DLGMSG_PLAIN   = 4,   /* [C] plain text line */
    DLGMSG_TOWN_GM = 5,   /* [C] town guildmaster line (timed) */
};

/* Inventory item-type word. APPLIED as the type param of ItemToInv_/GiveItemToPC_ (prototypes.tsv)
 * -> their 0x32 args render ITEM_GOLD. NOT applied to PcRecord.inventory[].type: that field is a
 * `short` (2 bytes) and this enum is int-sized (4), so typing it there would mis-size the slot; the
 * ~2 `inventory[i].type == 0x32` compares stay numeric. GOLD is the one confirmed member. */
enum ItemType {
    ITEM_GOLD = 0x32,   /* [C] a gold-coin stack (reward-engine.c) */
};

/* Spoke/game-mode state at _gGameState / g_spokeState (0x5D21CC). NOT APPLIED: it is a ~8-value state
 * machine (observed compares: 0,2,4,0xF,0x10,0x12,0x63,0x02) and only SPOKE_DISMISS is confidently
 * named, so an enum would leave most sites numeric AND imply the rest are unknown. Capture what's
 * confirmed; promote to an applied enum once the full state map is reversed. */
enum SpokeState {
    SPOKE_DISMISS = 2,   /* [C] normal/dismiss state — Deep6GarethTown_ exits its loop when this is set */
};

/* Per-PC reply-exchange entry. 12-byte stride, indexed by g_currentPC (globals.h [I]). */
struct PcReplyEntry {
    short reply_lock;     /* +0x00  [I] 16-bit reply lock (GMOpReply_ sets, GMPurgeMsgQueue_ clears) */
    char  _pad_02[10];    /* +0x02  unmapped (stride 12) */
};

/* Character record: base 0x65F220 (PC_RECORD_BASE), stride 0x27F8, 6 party (globals.h). Gold,
 * inventory, quest flags, role data. (PoolPCGold_ @0x4cca6a builds base+pc*0x27F8 off 0x65F220.)
 * Typed as PcRecord[6]: pointer-passing renders `PC_RECORD_BASE + pc` (vs raw `&..+ pc*0x9fe`) and
 * gold_total resolves; unmapped inline fields show `[i]._pad_...` (still per-PC). Do NOT widen past 6
 * (swallows the weapon-descriptor table at 0x66E2AC). Grow the field map for more named-field wins. */
/* One inventory slot, 0x56-byte stride. reward-engine.c [C] + TakePCGold_ disasm (walks pc+0x298
 * in 0x56 steps reading the type word; gold item = type 0x32). type is a `short` not the ItemType
 * enum — the enum's backing size isn't fixed to 2 bytes, and a mis-sized field shifts the slot. */
struct InvSlot {
    short type;           /* +0x00  [C] item-type word (gold = 0x32; see enum ItemType) */
    char  _pad_02[4];     /* +0x02 .. +0x05 */
    int   qty;            /* +0x06  [C] quantity in the slot */
    char  _pad_0a[76];    /* +0x0A .. +0x55  (rest of the 0x56-byte slot, unmapped) */
};

struct PcRecord {
    char    _pad_000[264];      /* +0x000 .. +0x107 */
    int     gold_total;         /* +0x108  [C] cached gold total (globals.h) */
    char    _pad_10c[396];      /* +0x10C .. +0x297 */
    struct InvSlot inventory[56]; /* +0x298 .. +0x1567  [C] 56 item slots, 0x56 stride (reward-engine.c) */
    char    _pad_1568[4752];    /* +0x1568 .. +0x27F7 */
};
/* --- PcRecord inferred backlog (globals.h; verify base before promoting) ---------------------
 *   +0x298  short inv_slot0_type   [C] inventory slot item-type word; gold item = type 0x32
 *   +0x29E  int   inv_slot0_qty    [C] slot quantity dword
 *           (56 slots of 0x56 bytes each — array base/first-slot offset not yet pinned down)
 *   +0x2794 byte  quest_flag       [I] a quest byte (Role-Ascension code reads near +0x2794)
 * -------------------------------------------------------------------------------------------- */

/* Per-PC "detail" / character-sheet record: base 0x6500F0 (g_pcDetail), stride 0x27F8, idx 0..5 = party.
 * The RICH record — attributes, derived stats, skills, mana. SETTLED as the 0x27F8 record:
 * DisablePCAop_ @0x4e492c computes pc*0x4FF then [EAX*8 + 0x6500F0] (0x4FF*8 = 0x27F8; pc<6), and
 * Network_Receive_ @0x437da5 builds IMUL pc,0x27F8 + base 0x6500F0. (The earlier "8-byte stride" was
 * the compiler's strength-reduced *0x27F8.) Offsets below are [C] in doc 25 (25-stats-combat-magic).
 * Fields modeled as ARRAYS (degrade gracefully if a count is slightly off); still-uncertain fields
 * (traits@0x190, weapon_dice@0x2BA stride 0x56, stamina_comp@0x2754, the field@0x00 net handle) stay
 * unmapped padding. Typed onto 0x6500F0 as PcDetail[6] (g_pcDetail) via ghidra_dump.py
 * EXTRA_TYPED_GLOBALS — clean `g_pcDetail + pc` pointer-passing + named attr/skills/mana at
 * direct-index sites. The bigger lift is #2 prototypes (typing fn params PcDetail*), where most
 * attribute/skill/mana math lives (through passed record pointers). */
struct PcDetail {
    char  _pad_000[30];    /* +0x000 .. +0x01D (incl. field@0x00 net/handle dword) */
    short attr[8];         /* +0x01E  Str,Int,Spirit,Dex,Agi,Fort,Will,Presence (doc 25 idx0..7) */
    char  _pad_02e[204];   /* +0x02E .. +0x0F9 */
    short carry_max;       /* +0x0FA  ~(5*Str*body)/8 */
    char  _pad_0fc[2];     /* +0x0FC .. +0x0FD */
    short body;            /* +0x0FE  2*Fort + Str - 2*Agi + race/gender */
    char  _pad_100[28];    /* +0x100 .. +0x11B */
    short hit;             /* +0x11C  to-hit */
    char  _pad_11e[2];     /* +0x11E .. +0x11F */
    short parry;           /* +0x120  avoid% */
    char  _pad_122[10];    /* +0x122 .. +0x12B */
    int   speed_timer;     /* +0x12C  floored at 500 */
    char  _pad_130[16];    /* +0x130 .. +0x13F */
    short skills[33];      /* +0x140  skill levels (doc 26: 33 slots scanned) */
    char  _pad_182[86];    /* +0x182 .. +0x1D7 (traits@0x190 lives in here, not yet mapped) */
    short mana_cur[6];     /* +0x1D8  current mana per school s=0..5 */
    short mana_max[6];     /* +0x1E4  max mana per school */
    char  _pad_1f0[9572];  /* +0x1F0 .. +0x2753 (weapon_dice@0x2BA lives in here, layout not mapped) */
    int   stamina_comp;    /* +0x2754  [C] 5*Agi + 2*Str + 500 movement/stamina composite */
    char  _pad_2758[160];  /* +0x2758 .. +0x27F7 */
};

/* Per-combatant combat-state block: base 0x628370, stride 0x2A8, idx 0..5 = party (doc 25).
 * INFERRED backlog (derived stats confirmed via absolute addresses):
 *   +0x1CA short strength_cur     [C]
 *   +0x1FC short hp               [C]
 *   +0x200 short hit              [C] (abs 0x628570)
 *   +0x202 short parry            [C] (abs 0x628572)
 *   +0x204 short armor            [C] avoid-chance (abs 0x628574)
 *   +0x206 short shield           [C] avoid-chance (abs 0x628576)
 * -------------------------------------------------------------------------------------------- */

/* Weapon-type descriptor table: base 0x66E2AC, stride 0x11C (doc 25). INFERRED backlog:
 *   +0x00  class/subclass (melee/bow/thrown), +0x7A strength-rating, +0xEA skill index
 * -------------------------------------------------------------------------------------------- */

/* GM/NPC action-message queue: g_gmActionQueue (0xABD0D0) points here (globals.h [C]). Backlog:
 *   +0x160 int   count            [C] live count, max 16
 *   +0x164 record[16]             [C] fixed 14-byte records {pc, type, ..., msgId, ...};
 *                                     type 6 = "say a line", type 3 = "reply button"
 * -------------------------------------------------------------------------------------------- */
