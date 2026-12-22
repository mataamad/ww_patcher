# The Golden Lamp — genie Alababa's wishes (grants Arm/Arms of Argus, trait 41)

How the **Arm of Argus** trait (bit 41) — and several other rewards — are obtained
from the Golden Lamp genie. Corrected after runtime/owner knowledge + online docs:
**the wishes are all POSITIVE and chosen by a dialogue reply** (talking to the genie).
An earlier draft of this file wrongly attributed the "Curse of the Mavin / Transforms /
Demon-Possessed / tricked" strings to this lamp — **those belong to the separate Mavin
trickster items (Mavin Sword etc.), NOT the Argus lamp.**

## In-game

- The lamp holds the genie **Alababa** (an "Ali Baba" pun). You **rub/INVOKE the lamp,
  the genie appears, and you pick your wish as a dialogue reply.**
- Lamp source: dropped by the **Ettin in the Boogre Caves** (per walkthroughs).
- **Six wishes, each may be chosen only once; ~3 wishes total normally.** (A known
  exploit: drop the lamp before the genie finishes talking, have another PC pick it up,
  to spread wishes across the party / reuse.)

## The six wish options (documented online — GameFAQs / Ironworks)

| Wish (reply) | Grants |
|---|---|
| **Weapon** | the **Sword of Argus** (weapon) |
| **Ability** | **+1 to ALL attributes** — roughly six level-ups' worth; generally the best pick |
| **Power** | the **Arms of Argus** trait (bit 41) — "+damage to monsters on a successful hand-weapon strike" |
| **Armor** | the **Chain of Argus** (armor) |
| **Health** | **+25 hit points** |
| **Ward** | the **Amulet of Argus** |

(The `Sword/Chain/Amulet of Argus` item names are not plain strings in `D6STRING.DAT` —
they're likely generated/summoned item records, or named in the item-data files; only
the trait name "Arm Of Argus" appears in `D6STRING.DAT`. Names above are from the online
guides and match the wish structure.)

## Code side (what we verified in the exe)

The **"Power" wish → trait grant** goes through the item-effect reward path we reversed:
`PCItemBox_` → the reward-granter at `0x5765a8` (`InvokeTheItem_`), which
reads a reward spec `(type, index)` and dispatches: **type=trait → `GivePCTrait_(PC,41)`**;
type=skill → `skill[idx]+=100`; and (for the other wishes) attribute/item/HP grants.
`GivePCTrait_` (0x580fab) sets bit 41 in the PC trait bitfield (`PC+0x190`). So Arm of
Argus is obtained via the genie's "Power" wish — a legitimate, positive reward channel
(this corrects the trait census, which now lists 41 as obtainable).

**Not fully pinned in code (low priority):** the exact dialogue/reply → reward-index
wiring for all six wishes (which reply maps to which `(type,index)`), and the item
records for Sword/Chain/Amulet of Argus. The online wish list above is the practical
answer; the trait path (Power → 41) is code-confirmed.

## Sources
- GameFAQs — Wizards & Warriors guide (S. Heinrich): the six-wish list (Weapon/Ability/Power/Armor/Health/Ward).
- Ironworks Gaming forum — "What to wish from Gini Alibaba??" and "ALABABA's magic lamp".
- Before I Play / ataniel.org — the drop-lamp reuse exploit.
