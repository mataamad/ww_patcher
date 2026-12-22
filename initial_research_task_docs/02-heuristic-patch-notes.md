# Heuristic Park Patch 1.00 notes

Source: the original `WWPATCH-README.doc` extracted from `wwpatchv1_0.zip`, last updated 8 December 2000.

## Status and installation

- Developer: Heuristic Park.
- Status: unofficial beta; unsupported by Activision.
- Intended to remain compatible with original save games.
- Installation method: extract over the installed game directory.
- The readme strongly recommends backing up the `SAVE` directory first.

## Stability corrections

- Corrects several issues that could affect overall stability.
- Corrects a specific crash involving thrown weapons: attack certain monsters with throwing knives, axes, darts, or stars; save before killing them; then reload.
- Includes changes intended to help crashes when entering or leaving scenes and when returning to town.

## Inn character-saving correction

When items were traded between characters at the Town Inn, a character removed from the party could be saved incorrectly and lose important game items. The patch saves these characters properly.

## Guild/shop input suppression — the target regression

The patch changes every town guild and shop so player button clicks are ignored during three categories of guildmaster processing:

1. checking whether characters completed quests and awarding the completion;
2. assigning quests;
3. undertaking Role Ascension.

The stated motivation was to ensure that clicking shop buttons could not abort quest completion acknowledgment. The practical effect is that the player cannot leave or skip the sequence until the guildmaster finishes.

This behavior belongs to Patch 1.00 itself. It is not introduced by Ross Ridge's graphics patch, Ludmeister's mod, or either GOG hotfix.

## Other executable changes

- Equipping the Vampire's Ring no longer crashes the game.
- Adds the Direct3D-only command-line parameter `-LIGHT=n`, where `n` is 0 through 16.
- Enabling `-LIGHT` also enables brighter monsters near light sources.
- The normal in-game gamma control remains usable alongside `-LIGHT`.

## Quest and area corrections

- Eye of the Serpent should not disappear after killing the Colanth and leaving the area.
- The Scabban quest recognizes meeting Scabban outside his laboratory.
- The Toad Village quest requires actually entering the village and tunnels.
- Giving the Scroll to Jathil and the Assassin quest to defeat Grue Morde no longer repeatedly award experience and/or gold.
- Toad Villagers receive changes intended to reduce tunnel blocking. The readme concedes this may still happen and suggests hailing, bumping, or leading them away.
- Outdoor item pickup is improved in places where proximity previously did not help.
- Clicking unreachable objects should no longer cause the party's “crazy dance.”
- The Shrine of Anephas altar elevator remains usable after leaving and returning.
- The Pyramid of Cet entrance teleporter is disabled after game completion so the party can return without becoming trapped.

## Character/effect corrections

- Vampire feeding should not report “Out Of Range” when close enough.
- Temporary enchantments are removed on returning to town, preventing some from becoming permanent.
- Spirit Shield works with robes and martial-arts suits such as Ninja Garb.

## Patch files and likely ownership

- `deep6.exe` contains executable logic, including the guild input change and graphics/light work.
- `GMDATA.PAK` likely contains game/quest data used by some of the quest corrections.
- `D6ITEM.DAT` is item data and may participate in item/equipment corrections.
- `ttoada.l2n` and `ttoada.nvs` are Toad Village area/script data.

The ownership assignments above, except for the obvious executable role, are hypotheses until retail-versus-patched file diffs are completed.
