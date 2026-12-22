"""Record-layout schema registry for the W&W D6*.DAT data tables (used by scripts/dump-data.py).

Each schema is derived DECOMPILE-FIRST from the engine loader in the committed Ghidra corpus
(analysis/decompiled/auto/**), then cross-checked against the on-disk bytes. Confidence per field
follows the repo convention ([C] confirmed from the loader, [I] inferred, [G] guess) -- recorded in
the per-table schema.md, not here. Undecoded tail bytes are surfaced by dump-data.py --measure so
nothing is silently dropped; fields are added as each loader is reversed.

Schema shape:
    "D6XXX": {
        "header": <bytes before the record array>,   # default 0
        "stride": <record size in bytes>,
        "count":  <fixed record count or None to derive from file size>,
        "fields": [(offset, kind, name), ...],        # kind: u8/s8/u16/s16/u32/s32/strN
    }
LEVEL_FAMILIES: same shape for the per-level D6Boun/D6Link/D6Spec arrays (keyed by family stem).
"""
from __future__ import annotations

# Filled in during P1/P2 as each loader is reversed. Empty = census still works; table decode is a
# no-op until a schema lands.
SCHEMAS: dict[str, dict] = {
    # D6STRING.DAT -- indexed string table. Self-describing structure (confirmed by byte layout:
    # the string pool starts exactly at 4 + count*8, and all 1866 offsets are in-range, monotonic,
    # ids 1000..9965). Used engine-wide (skills at id 1801+ = file 0x3C3C, guild names id 1000+).
    # kind=strtab -> decode_strtab in dump-data.py. 100% byte coverage.
    "D6STRING": {"kind": "strtab"},
    # Count-header containers [u32 count][count records] -- container CONFIRMED (slots-1 == header
    # u32: D6TREAS 237*200=47400, D6TRLIST 63*60=3780). Per-record fields not yet reversed
    # (D6TREAS loader = traps_c/SetChestTreasure_; follow-up) -> u16 columns, boundary-correct.
    "D6TREAS":  {"kind": "countrecs", "stride": 200},
    "D6TRLIST": {"kind": "countrecs", "stride": 60},

    # ---- fixed-stride record tables (reversed from their loaders; see each schema.md) ----------
    # Named fields cover the CONFIRMED offsets; the full record is also emitted as a `raw` hex
    # column so nothing is lost while the [I]/[G] regions get named. header skips the reserved
    # slot-0 (which holds the u32 record count); index_base=1 so idx matches the engine's 1-based id.

    # D6ITEM.DAT -- item table. Loader DisplayITEM_ (mapobj.c): lseek(type*0x11c); count u32@0=857.
    # 858 slots * 284 = 243672.
    "D6ITEM": {"header": 284, "stride": 0x11C, "index_base": 1, "raw": True, "index_name": "item", "fields": [
        (0x00, "str22", "name"), (0x16, "str22", "unid_name"),
        (0x2C, "u16", "category"), (0x2E, "u16", "subtype_slot"), (0x30, "u16", "icon"),
        (0x32, "u16", "price"), (0x4C, "u16", "charges_count"), (0x50, "u16", "charges_mult"),
        (0x54, "u16", "charges_add"), (0x98, "u32", "flags"),
    ]},

    # D6MONS.DAT -- monster table. Loader = monster_c/MonRec_Load_:
    # D6malloc 0x154 + read 0x154 => stride 340. rec0 u32@0 = 372 count; 373*340 = 126820.
    "D6MONS": {"header": 340, "stride": 0x154, "index_base": 1, "raw": True, "index_name": "mon", "fields": [
        (0x00, "str22", "name"), (0x16, "u16", "type_class"), (0x18, "u16", "id_a"),
        (0x2C, "u16", "attr0_str"), (0x2E, "u16", "attr1_int"), (0x30, "u16", "attr2_spr"),
        (0x32, "u16", "attr3_dex"), (0x34, "u16", "attr4_agi"), (0x36, "u16", "attr5_fort"),
        (0x38, "u16", "attr6_will"), (0x3A, "u16", "attr7_pres"),
        (0x78, "u16", "hp_guess"), (0xA2, "u16", "treasure1_idx"), (0xA4, "u16", "treasure2_idx"),
        (0xB0, "u16", "model_idx"), (0x14E, "u16", "sound_idx"),
    ]},

    # D6MONSND.DAT -- monster sound/model map. Loader (same fn) D6malloc 0xb8 + lseek(idx*0xb8).
    # rec0 u32@0 = 120 count; 121*184 = 22264. Records 1..120 = a .MDL + 16 action-sound slots.
    "D6MONSND": {"header": 184, "stride": 0xB8, "index_base": 1, "raw": True, "index_name": "snd", "fields": [
        (0x00, "u32", "record_index"), (0x04, "str20", "model_filename"),
    ]},

    # D6HELM.DAT -- helm/head-attachment geometry. Loader InitHelmData_/GetHelmData_ (scenload.c):
    # header 0x108 (u32 group_count=24, u32 per_group=16, u16[128] group-id table), then 24*16=384
    # records of 0x26 (9 f32 + u16). base 0x108: GetHelmData_ lseek((grp*16+i)*0x26 + 0x108).
    "D6HELM": {"header": 0x108, "stride": 0x26, "index_base": 0, "raw": True, "index_name": "idx", "fields": [
        (0x00, "f32", "off_x"), (0x04, "f32", "off_y"), (0x08, "f32", "off_z"),
        (0x0C, "f32", "scale_base"), (0x10, "f32", "field_10"), (0x14, "f32", "rot_deg"),
        (0x18, "f32", "scale_x"), (0x1C, "f32", "scale_y"), (0x20, "f32", "scale_z"),
        (0x24, "u16", "variant"),
    ]},

    # D6NPC.DAT -- NPC data table (stats/shop), distinct from NPCDATA.PAK (dialogue). Loader
    # LoadNPC_: lseek(idx*0x24) => stride 36, no header, ids 1-based
    # (rec0 unused). 4968/36 = 138 slots. Shop fields consumed by LoadNPCInventory_.
    "D6NPC": {"header": 36, "stride": 0x24, "index_base": 1, "raw": True, "index_name": "npc", "fields": [
        (0x00, "str24", "name"), (0x18, "u32", "gold"), (0x1C, "u16", "treas_listA"),
        (0x1E, "u16", "price_pctA"), (0x20, "u16", "price_pctB"), (0x22, "u16", "treas_listB"),
    ]},

    # D6PROP.DAT -- prop/scenery table. Loader LoadProp_ (scenload.c): u32 count@0=238, lseek(idx*0x38)
    # => stride 56, ids 1-based (slot0 overlaps the count). 239*56 = 13384. Names consumed by HitTheSwitch_.
    "D6PROP": {"header": 56, "stride": 0x38, "index_base": 1, "raw": True, "index_name": "prop", "fields": [
        (0x00, "str24", "name"), (0x18, "u32", "prop_id"), (0x1C, "u32", "flag"),
        (0x20, "u32", "param"), (0x24, "f32", "dim"), (0x2C, "u16", "field_2c"),
        (0x2E, "u16", "field_2e"), (0x30, "u16", "linked_id"), (0x32, "u16", "field_32"),
        (0x34, "u32", "field_34"),
    ]},
}

# Per-level arrays. Container CONFIRMED [C] across all 13 files per family: the file is a sequence of
# fixed `stride` slots; slot[0] is a header whose first u32 = record count (== total_slots - 1).
# So header = stride (skip the header slot) and `count` records follow. Per-record FIELD layout is
# NOT yet reversed (the segment loader builds these filenames via sprintf; field RE is follow-up) --
# dump-data.py emits each record as leading u16 columns + hex, boundary-correct, no fabricated names.
# Link/Spec are OMITTED on purpose: their gcd stride (4) does NOT satisfy the count-header check
# (2/13 and 1/13), so their true stride is unknown -- they stay census-only until the loader is read.
LEVEL_FAMILIES: dict[str, dict] = {
    "Boun": {"stride": 40, "levels": 13},   # boundaries / collision volumes
    "Swit": {"stride": 20, "levels": 13},   # switches
    "Trap": {"stride": 36, "levels": 13},   # traps
    "Trig": {"stride": 184, "levels": 13},  # triggers
}
