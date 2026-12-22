# done
full gareth bypass
gareth bypass from in game
skip town npc dialog
skip wild npc dialog
quicksave/quickload hotkeys
spell history within restart
opening cut scene animation improvements
scrollable skills
scrollable traits
merged patches
3x in town dialogue speed
space key to skip lines, in shops and in the wild
spell history across an app restart (apply-spell-keep.py, not tried in game yet)
alt-tab black screens repaint by themselves (apply-refocus.py, not tried in game yet)
dumping the game data files (scripts/dump-data.py)
serpent temple tunnel fix




# in progress
quest bugfixes: Talon's Fang and Shrine of Anephas written (apply-quest-fix.py), only simulated so far. Crash fixes not started
installer: works for the GOG version, see ww_patcher/
black screen stuff: flickering sections during play, see doc 24

# Future plans and ideas





#######################

# test at different resolutions



# fit the weird glitch graphics black screen section buffering issues - i'm pretty sure it didnt used to happen on my windows xp 1.0b version of the game (used hardware not software rendering back then, using hardware rendering now too I believe). PC's are powerful, things seem to get periodically fully re-rendered, maybe find a way to triger that
  Have made it a bit better; not sure what fundamental issues to fix


# spell memory resiliance - havent tested adding and removing party members etc


# if user last cast a spell, and switches to map, clicking a monster should cast spell at if it if is hostile spell rather than swinging at the monster


# todo test: save and reload, does that break spell menu history? (both quick load, and exit to menu load)
  they seem to work fine


# I'm pretty sure there's an issue with talking in the wild - blocking other input; e.g. i cant enter a word then click the other character to have it say it to them while they're talking



lower priority:

# load button within the save screen to open the load screen to choose a specific file to load

# have a patcher that allows ticking what features you want - with screenshots for each to show what to use
  PLANNED IN DETAIL: standalone ww_patcher.exe — see [27-patcher-tool-plan.md](27-patcher-tool-plan.md)
  (base detection, bundled 1.0b, Ross/Ludmeister download-and-place modals, feature checkboxes, backup+replace)


# maybe pull in all or some of lutmeister's mod, or have like a patcher that allows ticking what features you want
  More non-combat items **stackable** + **auto-pickup** when a carrier is selected
  other people would want options to nerf the amazon mantraps
  and the option to increase / decrease spawn size/frequency
  [initial_research_task_docs/11-ludmeister-mod-changes.md](initial_research_task_docs/11-ludmeister-mod-changes.md)

# fix Ludmeister with the most recent GOG version (hotfix2)
  Ludmeister 1.1's exe is HP-1.00-derived and PRE-GOG-hotfix, so it doesn't carry hotfix1/2
  (enter-buildings, cursor lag, Gareth-encounter). Goal: reconcile the Ludmeister mod so GOG-hotfix2
  users can run it cleanly (and so our ww_patcher can offer Ludmeister-on-GOG, not just
  Ludmeister-as-base). Needs the Ludmeister exe-delta mapped against the hotfix2 code first — ties
  into the "map exactly what each patch changes" task below + the large per-PC record map.
  See [27-patcher-tool-plan.md](27-patcher-tool-plan.md) §8 and
  [initial_research_task_docs/11-ludmeister-mod-changes.md](initial_research_task_docs/11-ludmeister-mod-changes.md).


# always fast skip shop entry dialogue - either hail or quest reminders, we dont want either of them



#### game mechanics research

# Complete the large per-PC character record map (base `0x0065F220`, stride `0x27F8`) — quest flags, gold, roles, inventory offsets. Partially mapped in `analysis/decompiled/globals.h`; finishing it would make any future gameplay-data work (including Ludmeister analysis) much easier.

most of the stat questions are answered in doc 17 (level-ups) and doc 25 (stats, combat, magic). still open:
# exact max mana per school
# what does the athletics skill do?


#### spell-memory follow-ups
# TODO test: give a character a remembered spell they don't know (e.g. reuse a party slot / load a different char) and confirm the magic button opens the spell list instead of arming it
