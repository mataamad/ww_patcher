# DEEP6 key functions — central address reference

Curated, cross-subsystem list of the load-bearing reversed functions, so they don't
have to be re-found. Addresses are for clean **HP Patch 1.00 / GOG(=noCD) hotfix2**
`deep6.exe` (image base `0x00400000`; identical across those builds). Confidence:
`[C]` confirmed from disassembly/runtime, `[I]` inferred. Globals live in
[`../decompiled/globals.h`](../decompiled/globals.h). For anything not here, **generate the
Ghidra corpus** (`python scripts/ghidra_dump.py`) and read `analysis/decompiled/auto/<module>/<Name>.c`; then `python scripts/disasm.py syms <regex>` / `scripts/disasm.py refs
<VA>` / `scripts/ghidra_decompile.py <name|VA>`. Callgraph via `analysis/symbols.sqlite`.

**Names corrected 2026-12-22.** Until then every original name in this repo was attached to the next symbol's
address. All names here are now the developers' own for that address; addresses never changed. To read an older
note, look the address up in `../borland-overlay/renames-2026-12-22.tsv`.

## Dialogue / talk (town + wild)

| VA | Name | Role |
|---|---|---|
| `0x00589A84` | `CheckDialogQueue_` | [C] **the dialogue tick**, once per frame in town and wild. Picks its code by line type through three tables: waiting `0x589A3C`, finishing `0x589A54`, printing `0x589A6C`. Types: 3 = wild NPC, 4 = narrator, 5 = script lines (shops, guilds and Gareth's Dream). Timer `[0x5F0C60]`: 0 = about to be printed, > 0 = on screen, `0x989680` = waiting for the player's answer, < 0 = finished. To skip a line set it to -1, but only while it is > 0 and not `0x989680` (doc 16). |
| `0x004D94E8` | `CheckSFXQueue_` | [C] **per-frame VOICE engine**, a per-slot state machine over the SFX slot array `[0x5DA9B4]` (state=`[slot+0x92A220]`, dispatch `jmp cs:[state*4+0x4D94D8]`, states 0..3). **STATE 0** (`0x4D95E7`): build wav filename → `access_`(`0x5AB715`)@`0x4D9830` file-check → `Audio__WaveInit_`(`0x4DA640`)@`0x4D9860` LOAD → `Audio__WavePlay_Ex_`(`0x4DAEF8`)@`0x4D9976`/`0x4D99D5` **START PLAYING** → state:=1/3. **POLL states** (`0x4D99EC`/`0x4D9AAD`): `Audio__WaveStatus_`@`0x4D9A0D`/`0x4D9ACE`, gate `test eax,eax; jge keep` (eax>=0 = still playing) else `Audio__WaveFini_` teardown + advance. **Forcing eax<0 = "done" = the voice-skip lever** (shared for town AND wild voiced lines — `WaveStatus_` has only 3 callers: these 2 + `CheckAmbient_` ambient). The pop is structural: sound STARTS in state 0, is only cut a later frame at the poll → **v11 skips `WavePlay_Ex_` when latched = silence; v12 advances the dialog via the timer lever (see `CheckDialogQueue_`) instead of this per-line poll handshake.** The `access_`-fail/handle=-1 path (`0x4D9876`→`0x4D9897`) sets anim=`0xFF`+dequeues but does NOT run the poll teardown's advance → it stalls the *voice-gated* advance (avoid unless the timer lever drives advance). |
| `0x0054AD90` | `GMResponseMsg_` | [C] handler for VM op `0x08` (RESPONSE): display `stringBase[word]` (a spoken/reply line). **DISPLAY-ONLY** — calls only UI helpers, writes no persistent state (so skipping RESPONSE lines is safe). Handler entry inside `GMExecuteCode_` @ `0x54C9A4`. |
| `0x0056B8E4` | `PCJournalEntry_` | [C] VM op `0x2a` (JOURNAL) callee: registers a journal key string against `g_gmCtxPC`. Despite "Clear" it WRITES (allocs+stores the key); the op-`0x2a` path passes `-1` so it takes the key-registry-only branch (no page emit). The one persistent write in the intro cutscene's play branch. |
| `0x004903C8` | `ScrollDialog_` | [C] the **wild-NPC conversation loop** (topics + text + skull), called from `InputKeyStr_`. (`ScrollTrapReqDialog_ 0x4905A4` is the *trap-disarm* dialog, not NPC talk.) |
| `0x0048CB04` | `D6ProcessSystem_` | [C] field per-frame entity update; calls `CheckDialogQueue_` @`0x48CB83` and `CheckSFXQueue_` @`0x48CB88` (ungated). |
| `0x00485E08` | `InputKeyStr_` | [C] the wilderness/exploration main loop. `ClearMouseButtons_`(clear `0x6B7408`) @`0x485E55` runs BEFORE `D6ProcessSpoke_` @`0x485F03`; `ProcessMouseIO_`(set bits) @`0x4861A7` runs AFTER — so an early hook sees `0x6B7408`==0 (doc 19 §3.5). |
| `0x0048CBD8` / `0x0048CF94` | `D6ProcessSpoke_` / `D6PCStatusProcessSpoke_` | [C] field system / render frame; both call `D6ProcessSystem_`. |
| `0x004A6010` / `0x004A5B78` / `0x004A5C90` | `NpcMsgStartDialog_` / `NpcTalkAnimEnd_` / `NpcMsgTerminate_` | [C] wild line anim + advance (msg type 3); all called only by `CheckDialogQueue_`. |
| `0x004AA258` / `0x004AE07C` / `0x004AD54C` | `ExecuteCode_` / `NpcInitNPC_` / `NPCLoadCode_` | [C] wild-NPC dialogue **VM #2** (dispatch **0x4aa100**, 72 ops 0x00–0x47; operand-eval **0x4a8af4**, dispatch **0x4a8a60**, 37 types) + greet + loader. **Data = `NPCDATA.PAK`** (203 NPC scripts), opened by `NPCLoadCode_` — NOT `*.nvs` (those are level/area data). Mirrors the GM VM's IF/GOTO grammar but with larger dispatch tables. See `analysis/scripts-dump/`. |
| `0x0054C834` / `0x0054F480` / `0x0054F1E4` | `GMExecuteCode_` / `GMInitGM_` / `GMLoadCode_` | [C] town guildmaster **VM #1** (dispatch 0x54c724, 54 ops 0x00–0x35; operand-eval `GMEvalExpr_` 0x54bc1c, dispatch 0x54bba0, 31 types). Data = `GMDATA.PAK` (21 town scripts), opened by `GMLoadCode_` (docs 14/15). |
| `0x004D29C8` | `CheckBlockInput_` | [C] TOWN guild/shop input gate = the town dialogue lock (doc 14; town click-skip patches it). Town-only. **Lineage:** added by Patch 1.00 (124 bytes, with its global `_gBlockInput`); retail has neither. Called from 35 request handlers that all do `call; test eax,eax; je`. |

## Town screen + intro cutscene ("Gareth's Dream", doc 23)

The town is a **2D screen** (not the 3D world), so — unlike the field — a canvas draw
survives ANYWHERE (no 3D re-render occludes it), and the town has its own per-frame loop
and present. This is the render context for anything drawn over a town/cutscene.

| VA | Name | Role |
|---|---|---|
| `0x004FF3A8` | `Deep6Town_` | [C] the **per-frame TOWN loop** (all towns; reached only from `PlayDeep6_` @`0x4136A5`). Steady loop `0x4FF4E2`→`0x500537`. Dirty-gated redraw at `0x4FF59C` (`if [g_displayDirty] { call TownBuild_; clear }`); **present call at `0x50052B`** (`call Card_CompleteScene_`, eax=0) — the last op before the blit and the town-scoped LATE-draw hook point (detour it, draw, then `jmp` the present). |
| `0x004FEF64` | `TownBuild_` | [C] the town redraw: town bg (`D6_Bitmap_DrawArea16_`) → lip/border → status/buttons → **the dialogue line** (`DrawScrollGold_`, gated by `g_pcLoopCount>0`). All 14 callers are inside `Deep6Town_`/`Deep6GarethTown_`. No separate dialogue renderer runs after it. |
| `0x004CA45C` | `DrawScrollGold_` | [C] the generic **town dialogue-line text renderer**: draws the current line centered via `Text_FGSTR_` @`0x4CA4C5` (font 8, Y≈`0x154`=340, colour 0x25). |
| `0x004FEA10` | `InitGareth_` | [C] Loads the Gareth scene unless `_gGarethLoadedFlag` (`[0x5E9A60]`) is already set: `LoadAnim_(0x18)`, `GMInitGM_(0x15)` (GMDATA `dir[22]`, strings `dir[54]`), `GMGreet_`, `LoadWorldGameData_`, then saves the world. Whether the scene plays at all is `_gGarethFlag` (`[0x5D2088]`, in the config file) and `_gInitGarethFlag` (`[0x5D208C]`), see doc 23. |
| `0x004FEA84` / `0x004FEAC4` | `DoneGareth_` / `LoadTOWNButtons_` | [C] `DoneGareth_` = one-time town init (`DoneGM_`, `CloseLPCJournals_`, key items), part of the `[0x5E9A60]` handshake. `LoadTOWNButtons_` loads the town bitmaps/palettes (`Bmp16_MaskLoadFromBMP_` ×N). |
| `0x0054F824` / `0x0054F87C` | `InitGM_` / `DoneGM_` | [C] set (`@0x54F856`) / clear (`@0x54F8D4`) `g_dialogueActive` (`0x5D9288`) — the GM lexicon-key count that is **nonzero for the whole conversation** (start→end, not per line). Shared with the wild, so not proof of a town conversation (see below).
| `0x004FF15C` | `Deep6GarethTown_` | [C] **the intro cutscene's OWN per-frame loop** (called once by `Deep6Town_` @`0x4FF3CF`; disasm in `../gareth-cutscene/disasm/`). Body `0x4FF1F3`→back-edge `0x4FF2E4`; per frame: `AnimCheck_`(anim tick) → `TownBuild_` → `GMUpdate_` → `CheckDialogQueue_` @`0x4FF28F` → `CheckSFXQueue_` → **present @`0x4FF2C5`** → `IO_KeyDown_`. **Exits only when `[0x5D21CC]==2`** (`0x4FF2DE`; init −1 @`0x4FF1E8`, sentinel edi=2 @`0x4FF1EE`), set at `0x4FF2D8` on a `IO_KeyDown_(1)` input event (normal dismiss). On exit, teardown (`0x4FF2EA`–`0x4FF346`): stop voice, `DoneGM_` (`[0x5D9288]=0`), flush display+GM queue, **`FreeAnim_` @`0x4FF330` frees Gareth**, `[0x5E9A60]=0`. **Skip-all v13 writes `[0x5D21CC]=2` from the present hook to trigger this teardown early.** |
| `0x004C950C` / `0x004C9554` | `FreeAnim_` / `LoadAnim_` | [C] the only writers of the SK-model anim object `[0x5D97DC]`; both free it and set anim-type `[0x90A2A0]=−1` (`0x4C9542` / `0x4C9590`). Head-free routines (teardown-only). `LoadAnim_(0x18)` (intro helper) ALSO sets `[0x90A2A0]=0x18` @`0x4C9661` — so `[0x90A2A0]==0x18` brackets the Gareth cutscene exactly (setup→teardown). |
| `0x004C991C` / `0x004C9A50` | `SetAnimSeq_` / `AnimCheck_` | [C] pick an anim sequence (index 4..6) / per-frame frame-advance. **`AnimCheck_` derefs `[0x5D97DC]` with NO null-guard** (`inc [edx+0x20]` @`0x4C9ADB`) → freeing the model while `Deep6GarethTown_` still loops = crash. |
| `0x004F9768` | `IO_KeyDown_` | [C] `IO_KeyDown_(1)` consume-and-test the DirectInput event flag byte `[0xA43680+idx]` bit0; when set, `Deep6GarethTown_` writes `[0x5D21CC]=2` and exits (the native dismiss). |

`ReadPCPortrait_` (0x412F80) is a per-PC portrait/model refresh (10 unrelated callers); `DrawScrollGold_`
(0x4CA45C) is also the generic town dialogue renderer.

Gareth's Dream does not go through this loop. It runs in `Deep6GarethTown_`, which shows its frames at `0x4FF2C5`. It also has a
3D head that is redrawn every frame and covers anything drawn in the middle. To draw there, hook `Card_CompleteScene_`
(`0x58E3CC`), which every screen calls, and stay in the border.

## NPC dialogue queue: drain / flush / pacing / detect (doc 23 v5)
The spoken lines of a town GM conversation (incl. the Gareth cutscene) are queued in the **NPC
message queue counted by `g_dialogueActive` [0x5D9288]** (`>0` ⇔ conversation live), NOT the GM
action queue [0xABD0D0]. `GMResponseMsg_` → `GMDisplayResponse_` (0x54AD38) → `DisplayLocalMsg_` (0x4A62DC)
appends; per-slot parallel arrays include text ptr `[0x908A88]` and **greet id `[0x908C8C]`**.

`[0x5D9288]` is `_npcMsgIDX` (npc.c) and is **shared by town and wild**, so it is also > 0 for wild NPCs, the narrator and
enemies. To tell them apart, use the type of the line on screen, `[0xB074B0]`: 5 = script, 3 = wild NPC, 4 = narrator.

| VA | Name | Role |
|---|---|---|
| `0x004A5688` | `PopNPCMSG_` | [C] pop ONE line from the **SLOT queue only** (`eax`=slot; frees text, `dec [0x5D9288]`, compacts). It is HALF a line-advance — must be paired with the display pop `PopDialogQueueMsg_` in lockstep. **Raw-looping it alone (no display pop, from the render phase) SOFT-LOCKS** (v5): desyncs the two layers + severs the state machine. |
| `0x005897A0` | `PopDialogQueueMsg_` | [C] pop ONE line from the **DISPLAY queue** (`dec [0x5F0C5C]`, free `[0xB072B0]`, clear `[0x5F0C60/64/68/6C]`); no args, display-only (appends nothing). **`D6Err_`-asserts if `[0x5F0C5C]==0`** — never call with the display queue empty. The lockstep partner of `PopNPCMSG_`. |
| `0x0054A9B4` | `ShopMsgTerminate_` | [C] the natural **type-5 (town-GM) per-line advance** = `PopNPCMSG_(0)` + append a type-5 record to the GM action queue `[0xABD0D0]` (cap 16 → do NOT loop it 27× = overflow → `D6Err_`). Paired with `PopDialogQueueMsg_` by `CheckDialogQueue_`. |
| `0x00589E28` | `InitDialogWindow_` | [C] the game's own **clear-dialogue-display** (zeros `[0x5F0C5C]`/`[0x5F0C60]` + display arrays); no args. Called by guild-exits + intro helper. NOTE zeroing `[0x5F0C5C]` mid-conversation severs `CheckDialogQueue_`'s state machine (v5 soft-lock) — safe only once the slot queue is already drained/ended. |
| `0x00438D40` | `D6Err_` | [C] **(recovered as `D6Err_` — MISNOMER)** fatal assert: `push cstr; call`; logs "D6Err Fatal: %s", pops a modal or `exit_`. Many dialogue guards call it on a bad INDEX/queue state. |
| `0x0054AB28` | `ShopMsgStartDialog_` | [C] starts a script line: voice (`PlayPCTalk_` @`0x54AB6A`), gesture, journal. Returns the display time, `len*25 + 500` ms (@`0x54ABB8`), or `0x989680` if the line asks a question (`[0x908E90]` != 0). Called at `0x589DB1`, result stored at `0x589E10`; dividing it there makes shop text faster (leave `0x989680` and values <= 0 alone). |
| `0x0054A89C` | `MakeGMJournalEntry_` | [C] A journal-key *commit*, not a flush, (`PCJournalEntry_`/`ClearJournalNpcKey_`) for the current spoke-message bracket, gated on `[0x5ED42C]`; only caller `ShopMsgStartDialog_`. Don't use it to end a conversation. |

**Is it Gareth's scene?** `[0x90A2A0] == 0x18` (the talking head) is true from setup to teardown. `[0x908C8C] == 0x15` (speaker
id) also works, but only while a line is queued.

**`CheckDialogQueue_` dispatch tables (msg type `[0xB074B0]` 0..5), resolved from the GOG hotfix2 build:**
```
type:            0          1          2          3            4          5
WAIT   @589A3C:  589ADD     589ADD     589ADD     589AEC       589C86     589C0D    (timer>0: waiting)
ADVANCE@589A54:  589D24     589D24     589D24     589D1A       589D6D     589D61    (timer<0: next line)
FORMAT @589A6C:  589D85     589D85     589D85     589DA0       589DB8     589DAC    (timer==0: (re)draw)
```
Type 3 (wild NPC): WAIT `589AEC` checks the anim byte `[talker+0x92B320]` (waits
while busy); ADVANCE `589D1A` = `NpcMsgTerminate_`+`PopDialogQueueMsg_`. Type 5 (script line): ADVANCE
`589D61` = `ShopMsgTerminate_`+`PopDialogQueueMsg_`. `CheckSFXQueue_` slot-state table @`0x4D94D8`:
`[0]=4D95E7(init)`, `[1]=4D9AAD(poll2)`, `[2]=4D95E7(init)`, `[3]=4D99EC(poll1)`.

## Field HUD: per-PC ACTION MODES — Fight/Cast/Talk/… (doc 28)

The exploration HUD's left **Action buttons** (and the F-key hotkeys) put the SELECTED PC into an
action mode; the mode decides what the Parchment Scroll shows and where clicks route. **"Selected PC
is in Talk mode" = `[0x6B50C0 + [0x6B72AC]*4] == 0x21`** — the gate the wild SKIP button uses so it
only appears during an actual player↔NPC talk, not for narrator/enemy/ambient voice lines.

| VA | Name | Role |
|---|---|---|
| `0x006B50C0` | `_gPCReadyMode` (d6glob.c) | [C] **per-PC ACTION-MODE dword array** (name = "what the scribe/scroll shows"), indexed by `_gPCaop`. Values seen: `0x10` spell list, `0x11`/`0x1F` use-scroll states, `0x15` fight, `0x1E` (ProcessModeOp_ case 5), **`0x21` = TALK** (lexicon scroll shows — `MovementLoop_` @`0x49335C`; scroll clicks → `AdvancePCLexicon_`; `ProcessLexicon_` gate @`0x493CBD`), `0x22` thief/steal (steal timer ticks), `0x23` use, `0x24` terrain interaction (disarm-trap / hit-switch / mount — `NetMsg_*` writers), `0x46` spec-op, `0x47` give. |
| `0x006B72AC` | `_gPCaop` | [C] the HUD-**selected PC** index ("The Active Character"); NOT `g_currentPC` `0x6B72B4`. |
| `0x00482334` | `SetPCReadyMode_` | [C] the **MODE WRITER**: `[0x6B50C0+pc*4]=mode` (+ per-PC params in the two sibling arrays); on entering `0x21`/`0x24` it saves the talk-ready state to `_gTalkReadyData/Targ` (0x903968/80). |
| `0x0049116C` | `ProcessModeOp_` | [C] the **ACTION-BALL APPLIER**: `switch(ballIcon)` → 0=fight(`0x15`), 1=spell(`0x10`), 2=steal(`0x22`), 3/8=use-scroll(`0x11`/`0x1F`), **4=TALK(`0x21`)**, 5=`0x1E`, 6=spec-op(`0x46`), 7=give(`0x47`); each via `SetPCReadyMode_`+refresh. |
| `0x00482414` | `CheckHOTMODE_` | [C] consumes the one-shot **hotkey mode request `[0x5D7BC4]`** (set by the `Cmd_HK_*` F-key handlers, cmd.c; reset to −1 after) → `ProcessModeOp_(_gPCaop, req)`. |
| `0x00493134` | `MovementLoop_` | [C] the **field-HUD per-frame handler** (lexicon, stone/mode buttons, hotspot hit-test dispatch, `SetModeButtons_` call site) — the function to read for "how does a HUD click route". |

## Town guild: reward / quest / script VM (docs 14/15; opcodes in `gm-opcodes.md` + `../gm-script-vm/README.md`)

The town guildmaster reward is delivered by the `GMExecuteCode_` bytecode VM (dispatch
table @ `0x54C724`, 64 opcodes — decoded in [`gm-opcodes.md`](gm-opcodes.md)). The
reward is an OPCODE embedded partway through a multi-frame dialogue script, targeting
the mutable `g_gmCtxPC` — so it is **non-atomic** (interrupting can misdirect/skip/
repeat it), which is exactly what `CheckBlockInput_` protected. Gold is inventory items.

| VA | Name | Role |
|---|---|---|
| `0x0054EC50` | `GMProcessButton_` | [C] APPENDS a talk action to `g_gmActionQueue` (0xABD0D0) and returns — non-blocking; does not play speech. |
| `0x0054F6C4` / `0x0054EEF8` | `GMUpdate_` / `GMCodeLoop_` | [C] per-frame GM-queue drain; dispatches records and runs each reply's script via `GMExecuteCode_` (grants the reward). |
| `0x0054BA18` / `0x0054A7B4` | `GMOpReply_` / `GMPurgeMsgQueue_` | [C] arm (also arms the 500 block-timer `[0x5DA92C]`; appends a **type-3 "reply button"** record to the GM action queue `[0xABD0D0]`) / release the per-PC reply lock. **A pending reply/topic CHOICE keeps `g_dialogTimer [0x5F0C60]` at `0x989680`** — BOTH these fns check `g_dialogTimer==0x989680` and clear it to −1 when the reply is set up / dismissed. So a skip must **leave that value alone**, or a guild's "which job?" question never appears. |
| `0x004CF22C` | `Deep6GUILDSpecial_` | [C] the **SHARED** quest turn-in — called by ALL five guild `*Req_` handlers, not just smith. |
| `0x004D3980` | `CreateGuildSpecials_` | [C] "does the current PC hold a qualifying quest item?" (the reward-branch condition; scans the quest table @ `0x5D9FEC` + the PC record). |
| `0x004CCFD0` / `0x004D2A44` | `Deep6BuySellGuild_` / `Deep6Smit_` | [C] the guild buy/sell loop / the smithy screen loop (both call `CheckBlockInput_`). |
| `0x004CC9A0` | `GivePCGold_` | [C] **PC RECEIVES** gold (merges a gold item stack in). |
| `0x004CC9E8` | `RemoveAllPCGold_` | [C] **PC SURRENDERS** gold (zeroes its gold slots). |
| `0x004CC94C` / `0x004CCA48` | `TakePCGold_` / `PoolPCGold_` | [C] pay a specific amount / **POOL all party gold onto the active PC** (why every request handler calls it). |
| `0x004CC4E8` | `TakeItemFromPC_` | [C] give an item (quest/reward item grant). |

## In-game character sheet: skills + traits tab (module 0xae; scroll fix in `../../skill-scroll/`)

The character sheet opened via a party portrait → inventory → **skills/traits tab** (NOT the level-up
picker `ChooseSkillReq_`, NOT the guild). Event loop redraws every frame (no dirty-gate).

| VA | Name | Role |
|---|---|---|
| `0x00581478` | `PCSkillBook_` | [C] the tab's **per-frame event loop** (reached from the inventory book via `PCStatusSwitchBox_` 0x57f5e1). Calls `SkillRequest_`@`0x58170d` + `TraitRequest_`@`0x581729` each frame. **Click dispatch @`0x5818ec`**: clicked hotspot "ball" in **EBX** (positive=click, neg=hover, 0=none; 1-based hotspot index) — `test ebx,ebx; je 0x582054`(no-click) else `0x5818f4` abs+range-check(`[0x6b72a4]`/`[0x6b72a0]`)→`[eax*4+0x6b60c8]`=id. |
| `0x005811e4` | `SkillRequest_` | [C] draws the SKILLS grid (2 col × 10 row; X 0x73 +0x8b/col, Y 0xb6+row*0x11). **HARD-STOPS at 20** (`@0x58128a cmp col_X,0x189; jl draw else exit`) → skills 21+ never drawn; tail count `[0xacbeb0]` capped at 20. True total = scan 33 slots `word[PC+0x140+i*2]>0`. |
| `0x00581198` | `LoadSkillMeters_` | [C] pre-pass filling the per-slot meter-value array `[0xacbeb8]` (0x84 B). |
| `0x00580ffc` | `TraitRequest_` | [C] draws the TRAITS list (1 col @X=0x190, `min(total,10)` rows). **TRUE trait total = global `[0x5efd40]`** (@0x581025). Trait-id list `[0xacbe80]` (dword/pos, room for 10; merged v13 moves it, doc 26 §2c); name via `[id*4+0xb05d88]`. |
| `0x005efd40` / `0x00acbe80` | *(trait total / trait-id array)* | [C] see above — the clean gate + scroll source for traits. |

Per-item click-hotspot ball array = `[0x6b60c8]` (written by `SkillRequest_`@0x5812e9, `TraitRequest_`@0x581091). Full scroll-patch cave design in [`../../skill-scroll/notes/02-ingame-scroll.md`](../../skill-scroll/notes/02-ingame-scroll.md); full RE + the hotspot-desync gotcha in [`../../26-skill-and-trait-scrollbars.md`](../../26-skill-and-trait-scrollbars.md).

**★ HOTSPOT-DESYNC GOTCHA (doc 26 §1a):** the coord arrays are indexed by the LIVE count `[0x6b745c]`, but `[0x6b60c8]` (ball/tooltip id) is indexed by a per-renderer base that **CHAINS** via return values: `PCSkillBook_` → `SkillRequest_`(base) → returns `base+count` → `TraitRequest_`(base) → returns → `SetPcstBookFields_`(base, @`0x58173c`; it does NOT re-read the live count). So registering EXTRA hotspots mid-frame bumps the live count but NOT the chained base → coords vs tooltip-ids drift for every downstream section (this broke traits' tooltips + made exit-character unclickable). Fix: an added-hotspot renderer must **return the live count** `mov eax,[0x6b745c]` (not its internal index), or register strictly LAST. `ChooseSkillReq_`'s level-up cave was immune (its tail already does `add eax,2` when arrows are present).

## Render / draw (see `../save-load/notes/render-present-pipeline.md`)

| VA | Name | Role / call convention |
|---|---|---|
| `0x00447DD0` | `D6_Canvas_FillArea16_` | [C] fill a rect on the 640x480 canvas. `push color16; push H; mov eax,[g_canvasSurface 0x5D23F0]; mov edx,X; mov ebx,Y; mov ecx,W; call` (stdcall cleans the 2 pushes). |
| `0x00425114` | `Text_FGSTR_` | [C] draw string at (x,y). `eax=font (3=UI, 6=body), edx=char*, ebx=X, ecx=Y, push colour(palette idx; 0x0F light); call` (stdcall ret 4). -1 in ebx/ecx/colour = "keep". |
| `0x00424DCC` | `Font_StrWidth_` | [C] returns a string's pixel WIDTH (pure measure, no draw) — for centre/right-align. |
| `0x0058E3CC` | `Card_CompleteScene_` | [C] the present; branch @`0x58E3FD` `if g_worldActive (0x5F0C8C)!=0` → 3D path (`BSP_D3DWaterDraw_` re-renders the viewport, occluding central canvas draws — the FIELD) else 2D path @`0x58E4A9` (full-canvas blit, no re-render — TOWNS/menus, so draws survive anywhere). ~130 callers. **ENTRY-detour prologue `53 51 52 57 55` (push ebx/ecx/edx/edi/ebp), continue @`0x58E3D1`.** This UNIVERSAL present is the CONFIRMED hook for town/cutscene/shop overlays — the merged build hooks it for the shop and Gareth buttons, so no need for the town-scoped `0x50052B` call site below. |
| `0x004857DC` | `SetModeButtons_` | [C] LATE per-frame HUD draw (just before the present) — good entry-detour for a visible draw **in the FIELD/wild dialogue loop** (its 7 callers are all field code 0x486–0x493). **Does NOT run in the town** (town/cutscene/shop overlays use the universal present `0x58E3CC` entry-detour above). Prologue `53 51 56 31 DB`, continue @`0x4857E1`. Merged build uses this for the quicksave toast + wild SKIP button. |
| `0x0050052B` | *(town present call)* | [C] the `call Card_CompleteScene_` inside `Deep6Town_` — a town-scoped LATE-draw hook (once/frame after town+dialogue, before the blit). Detour → draw → `xor eax,eax; jmp 0x58E3CC` (ret → `0x500530`); preserve edx. NOTE: the shipped builds instead entry-detour the universal present `0x58E3CC` directly (works for field + town + cutscene + shop in one place), so this narrower site is unused in the merge — kept for reference. |

## Input / audio

| VA | Name | Role |
|---|---|---|
| `cs:[0x00D8032C]` | `USER32!GetAsyncKeyState` | [C] the RELIABLE input query from a cave hook. `push VK; call cs:[thunk]; ax<0 = down`. VK 1/2/0x20 = L/R/space. Edge-detect via a WAS_DOWN byte (writable cave). |
| `0x0043B5C4` / `0x0043A8DC` | `ClearMouseButtons_` / `ProcessMouseIO_` | [C] clear vs set the `g_inputButtons` bits + hotspot hit-test (cursor `g_cursorX/Y` vs ball rects). |
| `0x0043A830` | `SetMField_` | [C] REGISTER a hotspot/"ball": `eax=x1,edx=y1,ebx=x2,ecx=y2` into arrays `0x6B7148/7048/63C8/62C8`, count `0x6B745C` (cap 128, reset/frame). It does NOT set the ball/tooltip-id array `0x6B60C8` — the caller does, at a per-renderer base. **★ Adding a hotspot mid-frame desyncs `0x6B60C8` from the live-count-indexed coord arrays for every downstream renderer** — return the live count (or register last). See In-game character sheet §gotcha + doc 26 §1a. |
| `0x0044E7CC` / `0x0044B660` | `Bmp16_MaskLoadFromBMP_` / `D6_Bitmap_Draw16_` | [C] the game's BMP loader + blit (used by all button art). Loader: `eax=path, edx=colorkey(0xff00)` → `eax=handle {w@+0,h@+4,px565@+8}` (24bpp source; the WRONG loader 0x44e470 gives "Bmp16_Load Error"). Blit: `eax=handle, edx=canvas`; **Borland reserved-arg: reads Y@`[esp_ret+8]`, X@`[esp_ret+0xC]`, `ret 8`** → emit `push X; push Y; push X; call; add esp,4`. Load once (guard w/ `access_` 0x5ab715); pair with `Card_OverlayArea_` (count=2) for the dirty rect. doc 26 §3. |
| `0x004DA698` | `Audio__WaveStatus_` | [C] "is this wav still playing?" (used by `CheckSFXQueue_`; forcing its result negative = the voice-skip). |
| `0x004DA640` | `Audio__WaveInit_` | [C] LOAD a wav into a buffer (`CheckSFXQueue_` state 0 @`0x4D9860`); load-only (does not itself play — skipping `WavePlay_Ex_` after it = silence). |
| `0x004DA028` / `0x004DAEF8` | `Audio__WaveFini_` / `Audio__WavePlay_Ex_` | [C] stop / play a wav. **`WavePlay_Ex_` is STDCALL, one stack arg (`&params`) → callee `ret 4`** (the sites @`0x4D9976`/`0x4D99D5` have no `add esp` after). |
| `0x005AB715` | `access_` | [C] file-exists check (`CheckSFXQueue_` state 0 @`0x4D9830`); returns 0 if OK, non-zero → the handle=-1 no-play path (`0x4D9876`). |
| `0x004D9474` | `PlayPCTalk_` | [C] ENQUEUE an SFX; `CheckSFXQueue_` (`0x004D94E8`) plays the queued wavs each frame. |
| `0x005A9A30` | `LogPrintf` | [C] `push cstr; call; add esp,4` -> appends `cstr\n` to `debug.log` (reopens+flushes each call; fmt must have no `%`). The reusable debug tool (analysis/save-load/notes/debug-logging.md). |

## Stats / combat / magic (docs 17, 25; tables in `game-data-tables.md`)

PC record base `0x0065F220`, stride `0x27F8`; the combatant/monster array shares that
record format at base `0x006500F0`; the per-combatant combat-state block is `0x628370 +
idx*0x2A8`. **Attributes** (word) at rec+`0x1e`=Str, `0x20`=Int, `0x22`=Spir, `0x24`=Dex,
`0x26`=Agi, `0x28`=Fort, `0x2a`=Will, `0x2c`=Pres (identity permutation, code-verified).
**Skills** word@`rec+0x140+2*idx` (idx table in game-data-tables.md; Sorcery=11, Athletics=19,
Leadership=18, 2nd-Weapon=8, Gallantry=28). **Traits** bitfield @`rec+0x190` (`_gPCSpellButtI_`
0x580e60 tests bit N; `GivePCTrait_` 0x580fab sets). **Mana** current@`rec+0x1d8+2s` / max@`rec+0x1e4+2s`
(6 schools, Spirituality-grown). Derived combat block: Hit@`0x628570`/Parry@`0x628572`/Armor@`0x628574`/Shield@`0x628576`.

| VA | Name | Role |
|---|---|---|
| `0x00446e28` | `PCLevelUp_` | the real "gain a level" routine (calls the below) |
| `0x004466e4` / `0x00446774` | `CurrentPCLevel_` / `RollHpMax_` | XP→level (×1.5 series) / **rolls total HP** |
| `0x004468f0` | `GainHitPoints_` | apply HP gain `max(1,new−old)`; HP is level-dependent |
| `0x00440410` / `0x004401b0` | `SetRampUp_` / `SetPCThHc_` | compute Hit/Parry/Speed derived stats (per-class combat table @`0x4403d4`) |
| `0x00446a98` | `SpellLevelGain_` | per-level max-mana growth (+Spirituality, cap (lvl+Spir)*10); also gates learnable spell level via school→attr table `0x5d50a0` |
| `0x004c04ec` | `ExecFight_` | **melee swing resolver** — to-hit + damage + traits + armor/shield; dispatched by `ATQCheck_` 0x4d85d4 (msg type 0x15) → `DamageMonster_` 0x4b3674 applies |
| `0x004b4994` | `RadialDamage_` | per-target spell damage (dice + power/range falloff + traits − resist) |
| `0x004b7bc0` | `SpellCollide_` | spell-effect accumulation; reads **Sorcery(11)** @0x4b7c9e (+2 Chi-Master) for power |
| `0x004b5164` | `ManaFood_` | spend/restore all 6 schools' current mana |
| `0x0049be84` | `AllySpellAIFindTarget_` | monster/AI target selection — combat-state metrics + proximity/facing; **no Presence/attribute term** |
| `0x005765a8` | reward-granter `InvokeTheItem_` | item-INVOKE reward → skill/trait; e.g. Golden Lamp → Arm of Argus (trait 41) |
| `0x00440074` / `0x00440104` | `GetPCClanTrait_` / `GetPCRoleTrait_` | race→innate-trait / class→signature-trait tables |

`MyName_` 0x4b4460 returns a name/desc ptr (not the damage roll). Reusable tools: `scripts/{disasm,read-data,trait-info,dump-levelup-tables}.py`.

## Patching real estate + build tooling
**Standard workflow now: write cave code in keystone via `deep6lib`, place it in the RWX `D6PATCH` PE
section, verify with `golden --check` + `verify-build`.**
- **`deep6lib/`** — `asm` (keystone), `primitives` (snippets for the engine's eax/edx/ebx/ecx register convention:
  `draw_text`, `fill_rect`, `rect_test`, ...), `patch` (`Alloc`, `place_cave`, `hook`, the shared `DISPATCHERS`), `pe`
  (sections, `PE.read(va, n)`), `files` (known builds, safe writes), `bytepatch` (3-byte patches), `image` +
  `debuginfo` (functions and names), `gmscript` (dialogue scripts). Write mnemonics with labels, not opcode bytes.
- **`D6PATCH` RWX PE section** (VA `0xDD0000`, 64 KB; raw appended after the Borland overlay;
  `pe.add_section` idempotent) holds cave code + data. It's WRITABLE, so mutable flags need no hack. All
  merged features live here.
- **Verify every build:** `python tests/golden.py --check` (byte-identity vs blessed SHAs; `--bless` only
  after a deliberate, runtime-confirmed change) + `python scripts/verify-build.py <exe>` (structural:
  every changed byte is a header edit / detour-into-cave / in-place patch / cave content; dispatcher subs
  ret-terminated). `scripts/disasm.py` also reads section-added exes.
- **LEGACY, a few standalone builds only:** the BEGTEXT tail cave `[0x005B4E4E, 0x005B5000)` (~432 B),
  which required flipping BEGTEXT writable (`IMAGE_SCN_MEM_WRITE`, cleared on `restore`). Superseded by
  the D6PATCH section — don't reach for it for anything new.

## Merged build — shared hook-site dispatchers
`scripts/apply-merged.py` puts all features into ONE exe, in the RWX `D6PATCH` section. Some hook sites are wanted by more than one feature: there one detour calls each feature's routine in turn, then replays the original prologue (or, for voice, returns). The table is `DISPATCHERS` in `deep6lib/patch.py`; a feature is `feat_xxx(out, sec, alloc, subs) -> description` and joins a site by appending its routine to `subs["render" | "voice" | "present" | "tick"]`. A routine ends in `ret`, restores every register it touches (voice: `eax` in, `eax` out), and must not act when another feature on that site does.
- **RENDER** @ `SetModeButtons_` `0x4857DC` (prologue `53 51 56 31 DB`, cont `0x4857E1`) → quicksave toast; skip buttons.
- **VOICE** @ the two `CheckSFXQueue_` `WaveStatus_` poll sites `0x4D9A0D`/`0x4D9ACE` → dispatcher calls the real `WaveStatus_` once (`0x4DA698`), then chains each sub `eax→eax` to cut the clip of a skipped line.
- **PRESENT** @ universal present `0x58E3CC` (prologue `53 51 52 57 55`, cont `0x58E3D1`) → skip buttons for shops and Gareth.
- **TICK** @ `CheckDialogQueue_` `0x589A84` (prologue `53 51 52 56 57`, cont `0x589A89`) → dialogue-skip, refocus.
- No shared site: quicksave keys (F8/F9), spell-keep, cutscene-anim, skill-scroll, serpent-height.
- `python scripts/verify-build.py <exe>` checks every detour and every routine in the four dispatchers.

## Game data files (external D6*.DAT) — loaders + dump

Full decode + census: [`../data-dump/`](../data-dump/README.md) (`scripts/dump-data.py`,
schemas in `scripts/data_schemas.py`).

| File | Loader (real) | Record | Notes |
|---|---|---|---|
| `D6ITEM.DAT` | `DisplayITEM_` (mapobj.c) | 284 B × 857, 1-idx | `count` u32 @0 |
| `D6MONS.DAT` | `MonRec_Load_` 0x4a3574 | 340 B × 372 | treasure→D6TREAS(×200), sound/model→D6MONSND, attack list @0xBC→item table |
| `D6MONSND.DAT` | (same fn) | 184 B × 120 | `.MDL` filename + 16 action-sound slots |
| `D6NPC.DAT` | `LoadNPC_` | 36 B × 137, 1-idx | NPC stats/shop; ≠ NPCDATA.PAK dialogue |
| `D6HELM.DAT` | `InitHelmData_` / `GetHelmData_` | 38 B × 384, hdr 0x108 | 9 f32 + u16; 24 groups × 16 |
| `D6PROP.DAT` | `LoadProp_` | 56 B × 238, 1-idx | prop/scenery; names via `HitTheSwitch_` |
| `D6STRING.DAT` | string-table reader | indexed strtab | 1866 strings, ids 1000+; `[u32 count][{id,off}×n][pool]` |
| `D6TREAS.DAT` / `D6TRLIST.DAT` | `SetChestTreasure_` / treasure | 200 B ×236 / 60 B ×62 | count-header container; fields pending |
| `D6WORLD.DAT` | `LoadWorldGameData_` | — | **SAVE STATE** (serialized world globals, 5416 B), not a static table |

Per-level arrays (`D6{Boun,Swit,Trap,Trig}NN.dat`, 13 each): container `[u32 count][records]`
confirmed (strides 40/20/36/184); fields pending segment-loader RE. `D6{Link,Spec}` stride unknown.
Everything else in the install is inventoried by hash in `../data-dump/manifest/` (never copied).

## Placement / map travel (2026-12-22, see teleport/README.md)

**y is up** in entity, BSP, NVS and BOL positions. Read from disassembly; not yet exercised in-game.

| address | name | role |
|---|---|---|
| `0x004DF578` | `TeleportMonsterToBase_` | teleport an entity: EAX = index, EDX = &pos; grid remove, move, insert |
| `0x0052B014` | `world_move_` | world movement; EAX = move struct ([0..2] old pos, [3] graphobj, +0x28 = body hit code). Also needs clear space up to entity height `0x6283CC + idx*0x2A8` |
| `0x0051CEA8` | `ObjectCollision_f_` | body test; returns the hit graphobj's `+0x70` id (`0x2000xxxx` = creature slot), 0 none, -1 map prop. Skips creatures with state `0x62857A` > 2 (dead) |
| `0x0049796C` | `InitPCToMonster_` | sets up a party member as an entity; height is always 1536, whatever the race |
| `0x004A4138` | `MonsterClear_` | free creature slot EAX |
| `0x004AF748` | `TeleportToPortal_` | Portal spell; per-map portal position `0x65F0C0 + map*12`, valid flag `0x65F1E0 + map*4` |
| `0x00489D20` | `GetEntryPosition_` | default entrance of the current map by gate `0x5D792C`: x `0x6B72CC`, height `0x6B72D0`, z `0x6B72C8`, yaw `0x6B72B0` |
| `0x00489EF8` | `AssignPartyCamera_` | place the party (EAX = player id) spread out at that entrance; fatal if no free spot |
| `0x00493EE4` | `NewSpokeSegment_` | change map when `_gSegLoadSeg` `0x5D27E0` != `_gSpokeNumber` `0x5D27DC` |
| `0x00483038` | `LoadSpokeSegment_` | LOADS the map; reads `.BOL`/`.TOL` only if the save has no copy of it |
| `0x004E7024` / `0x004E7130` | `AddOList_` / `RemOList_` | object-grid INSERT / REMOVE; fatal outside cells 0..0x5F |
| `0x00458DB4` / `0x00458D80` | `Bsp2WorldTrans_` / `World2BspTrans_` | BSP-local to world / world to BSP-local (origin at bsp + `0x118EC`, scale 16) |
| `0x0048E6D4` | `GroupTheParty_` | JOINS nearby members: all take the leader's exact position |

## Screen refresh, spell history, typed words (doc 30)

| address | name | role |
|---|---|---|
| `0x0044CB00` | `CheckW95MsgOnly_` | the Windows message pump; called by `CheckW95Msg_` `0x44CB64`, which every screen loop calls each frame |
| `0x004391E4` | window procedure | message in EAX from `0x4391F5`; no focus handling of its own |
| `0x00423A48` | `Screen_Update_` | mark the whole canvas for repaint (skips the 3D view when one is showing); preserves registers |
| `0x0058BD28` / `0x0058BED5` | in `Card_RenderScene_` | lost-surface check; restores the surfaces but does not repaint |
| `0x00483EC4` | `InitSpoke_` | map unload; wipes the spell history (`0x4840E5`) and quick slot. When loading, runs BEFORE the save is read |
| `0x0048DE64` | `GetSpellOption_` | magic button: use quick slot `0x6B4448 + pc*4`, or open the spell list if it is -1 |
| `0x0048DDE0` | `AddSpellMemory_` | put a spell first in the history `0x6B3DC8 + pc*0x14` (5 dwords, -1 empty, saved) |
| `0x0048608A` | in `InputKeyStr_` | typed character (EDX) appended to `0x909094`; EBX = length so far |
