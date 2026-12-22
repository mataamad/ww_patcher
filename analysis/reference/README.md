# Reference documents (game manual + patch notes)

**The documents themselves are not in this repo.** Copy them from your own install if you want them here.

Primary-source docs copied from the game install (`C:\Games\Wizards and Warriors - Copy\`)
for offline reference during RE. **These are authored game docs, not RE output.**

| File | Source | Contents |
|---|---|---|
| `manual.htm` | game dir | The full game manual (FrontPage HTML). Attributes, Statistics (derived), Character Skills, Traits, Clans, Roles, Magic, combat, items. |
| `ReadMe.txt` | converted from `ReadMe.rtf` | Original product readme (install/tech notes). |
| `WWPATCH-README.txt` | converted from `WWPATCH-README.doc` | **Heuristic Park Patch 1.00 (12/8/00) change list** — the authoritative list of what the patch fixed. |
| `ReadMe.rtf`, `WWPATCH-README.doc` | game dir | Originals (binary), kept for provenance. |

## ⚠ The manual sometimes lies
Owner's warning, confirmed in places: the manual is *mostly* correct but occasionally
wrong or vague about mechanics. **Always verify a mechanic against the disassembly**
before treating a manual claim as fact. Where a doc states a formula/number, treat it
as a hypothesis to confirm in code (see docs 17, 25 and `analysis/` for verified versions).

## Patch 1.00 notes — the RE-relevant fixes (from `WWPATCH-README.txt`)
Directly corroborates several of our findings:
- **Guild input lock:** "All of the town guilds and shops now ignore button clicks from the player when the GuildMasters are checking … quest completion … assigning quests, or when the character is undertaking Role Ascension." → the `SmitReq_` gate (doc 14).
- **Repeated reward bug:** "Giving the Scroll to Jathil, and [the] Assassin's quest to defeat Grue Morde were potentially always awarding … experience and/or gold … corrected." → the non-atomic reward window (doc 14).
- **Quest fixes:** Eye of the Serpent, Scabban, Toad Village, Anephas altar elevator, Pyramid of Cet teleporter (doc 20).
- **Spirit Shield trait** "corrected to work properly when equipped with Robes or … karate suits" → trait 12 (armor +4 in robes), see the trait census.
- Vampire's Ring crash fix; hurled-weapon save/reload crash fix; Inn item-loss fix; `-LIGHT=n` cmdline for dark D3D dungeons.
