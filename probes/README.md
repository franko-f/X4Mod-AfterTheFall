# Phase 0 probes (economy-safety design)

In-game experiments that answer the open questions in
[docs/economy-safety-design.md](../docs/economy-safety-design.md) §11 before anything is implemented.
**Not shipped.** Two extensions:

| Folder | Changes the game? | Use on |
|---|---|---|
| `atf_probes/` | No. Observes and writes CSV files. Adds two logging hooks to AI scripts. | A real After the Fall save |
| `atf_probes_active/` | **Yes.** Spawns 3 construction vessels and a test freighter, fills one NPC build storage, re-orders up to 2 NPC warships, assigns a Lua blacklist. | A throwaway save. Quit **without saving**. |
| `atf_probe_repairdrones/` | No. Logs every NPC station's drones. | Any save; a new game shows what stations spawn with. See "Repair drone probe" below. |
| `atf_probe_bastionplan/` | No. Logs every defence station's modules and construction sequence. | Any save. See "Bastion plan probe" below. |
| `atf_probe_plantest/` | **Yes.** Spawns 10 test stations in Argon Prime from stacked and plain defence plans, logs them, destroys them after 3 minutes. | A throwaway save. Quit **without saving**. |

Both have `save="0"`, so a save never depends on them.

## Running

1. Copy (or symlink) the folder(s) into the game's `extensions/` folder next to `after_the_fall`.
2. Add launch options in Steam: `-scriptlogfiles -debug scripts -logfile debuglog.txt`
   - `-scriptlogfiles` is required: without it the game writes no CSV files at all.
   - The other two put `[ATF-PROBE]` summary lines and script errors into `debuglog.txt`.
3. For probe 7 only: Settings → Extensions → turn **Protected UI Mode off** (otherwise P7 reports "no Lua reply" and stops; nothing else is affected).
4. Load a save.
   - **Passive:** let the game run (SETA is fine) for at least 10 game hours. Longer gives better P11/P12 data.
   - **Active:** run for at least 45 game minutes: P8 escorts for 30 minutes from minute 6 and then releases the ship, which is the part still unanswered. P3's last two samples, which show whether a requested CV times out, come at about 1 hour and 2 hours, so run 2 hours to cover everything. Quit without saving. Every load runs the active set again.
5. Copy the output folder and run the analyser:
   ```bash
   python3 probes/analyse.py "<user folder>/logs/atf_probes" --out probes/report.md
   ```
   The user folder is `Documents/Egosoft/X4/<id>` on Windows or `~/.config/EgoSoft/X4/<id>` on Linux (inside the Proton prefix if run through Proton).

**One expected error.** `debuglog.txt` will contain one patch error mentioning `atf_probe5_no_such_node`. That selector is deliberately broken; it *is* probe 5.

**Before changing any probe MD**, run `python3 probes/lint_md.py <file>`. It checks two engine rules the schema cannot: sub-cues start while their parent is still waiting on its `<delay>` (so a sub-cue must not rely on the parent's actions), and value-only conditions need `checkinterval`. The first in-game run broke on both.

**The CSV files append across runs.** Delete or move `logs/atf_probes*` before a new run, or the analyser mixes runs (session numbers restart in a new game).

**Check first.** Search `debuglog.txt` for `atf_probes` and `ATF_Probes`. Errors other than the one above mean a probe line needs fixing: the XML validates against the game's schemas, but property names inside expressions cannot be checked offline.

## What each probe answers

Probe numbers 1–8 match the design doc. 9–12 and B1 are new (see "Added probes" below).

| # | Question | Where | Read the answer in |
|---|---|---|---|
| 1 | Is `abs(seed) % 97` evenly spread over NPC traders and miners, and is each ship's seed stable across saves? Decides seed hash vs stored roll (§4.3). | passive, 60 s after load then every 2 h | report P1: chi-square, per-faction and per-job shares, "ships changed seed" (must be 0) |
| 2a | Does `gate.exithighway → highway.exitjumpgate → gate.exit.sector` describe the ring, and does it match the static 24-entry triple table? | passive, 90 s | report P2: "matching" should be 24 of 24 |
| 2b | Does every `get_jump_path` element map to a `.sector`? Which element classes appear? | passive, 120 s | report P2: "do not map to a sector" must be 0 |
| 2c | Do S/M job ships on a ring passage actually ride the highway? Seconds spent outside it per passage, with L/XL ships and formation leaders as controls. | passive, continuous | report P2 passage table: S/M single on ring triples should show near-zero exposure |
| 3 | Does `spawn_waiting_job_ship dock=` work, and is `activate_waiting_job_ship` needed? Variants A (dock only), B (dock + activate), C (sector + safepos + activate), watched for 2 h, including whether the requested job ship times out. | active, 2 min | `p3_jobship.csv`: compare `defaultorder` of A vs B vs C over time |
| 4 | Does a negated owner list in a find work? Tests both `negateownerfilter="true"` and `<match owner="[...]" negate="true"/>` against a script filter. | passive, 150 s | `summary.log` P4 line: counts should equal the script count with 0 wrongly included |
| 5 | Does a bad selector skip only its own op? One diff with good, bad, good ops. | passive (hook) | `summary.log` P5 line verdict |
| 6 | Does `add_cargo` respect build-storage capacity, what does `result=` report, are unrelated wares accepted, and does a full fill make the build request a CV? | active, 4 min | `p6_addcargo.csv` and the P6 watch lines |
| 7 | With Protected UI Mode off, does an NPC ship with a sector-travel blacklist plan *and fly* around the blocked sector? Route Silent Witness I → (Profit Center Alpha blacklisted) → Bright Promise; the detour is 3 jumps. | active, 8 min | `summary.log` "P7 RESULT": entered blacklisted X must be 0 for blacklists to be usable |
| 8 | Can MD give a non-commandeered military job ship an `Escort` order and a commander, does the job engine interfere during 30 min, and does `activate_job_ship_orders` restore its job orders? Uses a `commandeerable="false"` ship if one exists, plus an ordinary one with subordinates. | active, 6 min | `p8_escort.csv`: `_before` vs `_after_release_t3` default orders; `subsfollowing` while escorting |

### Added probes

| # | Question | Why it matters | Read in |
|---|---|---|---|
| 9 | What does `lib.find.sectors.inrange` actually hand traders and miners? Per call: candidates, how many Xenon-owned, enemy-owned, contested; caller's cohort hash. Also proves the hook anchor resolves and that `$refsector`/`$thisship` are in scope. | Sizes the effect of the filter before building it; confirms the hook point. | report P9 |
| B1 | Does the planned B1 anchor in `order.build.find.task.xml` resolve, how often do CVs reach it, and is `event.param2.sector` usable? | B1 hook (§6.3). | `summary.log` B1 line |
| 10 | NPC build storages every 10 min: needed vs delivered wares, waiting states, CV presence, defence vs economy. Is `neededsequenceresources` the total or the remainder? | Trickle maths and `TrickleDuration` (§6.1); how long builds really wait. | report P10 |
| 11 | Every destroyed NPC trader, miner and builder: where (sector owner), by whom, on a highway or not, would-be cohort; plus an hourly per-faction census and factions with zero CVs. | The baseline for the whole design, the before/after measure for later steps, and how often F2's "zero CVs" trigger would fire. | report P11 |
| 12 | Per sector every 30 min: Xenon/Kha'ak fight threat, defender threat, other fight ships, economy ships, stations; and how long a throttled sweep takes. | Choosing `MinThreat` and `Ratio` (§4.1) from data: the report scores rule settings by loss rate in flagged vs unflagged sectors. Also the danger-map sweep cost. | report P12 |

## Repair drone probe

`atf_probe_repairdrones/` answers one question: do bastions have repair drones, how many, and are lost ones replaced? Vanilla station repair (`aiscripts/engineer.ai.xml`) works about 10 times slower than with a single mk1 repair drone when none are flying, so this decides whether bastions can repair at all under fire.

- Independent of the other probe extensions; install it alone or alongside them.
- Snapshots 30 s after each load, 10 minutes later, then every 30 minutes. Each logs one row per NPC station to `logs/atf_probe_repairdrones/repairdrones.csv`, with a one-line summary in `summary.log` (also in `debuglog.txt` as `[ATF-PROBE-RD]`).
- Columns include stored, available and flying repair drones, defence/transport/build drones, unit capacity, module loadout level, last attack time, destroyed modules, and the number of modules built versus the entries in the station's construction sequence (bastion plans stack two copies, so a bastion should have twice the vanilla module count).
- For the spawn question, start a new game and wait for the first snapshot (30 s). For the "are they replaced" question, keep playing a few hours where bastions are under attack.
- Analyse:
  ```bash
  python3 probes/analyse_repairdrones.py "<user folder>/logs/atf_probe_repairdrones" --out probes/repairdrones_report.md
  ```
  Bastions are recognised by their god entry id (`..._bastion_<n>`) and compared with vanilla defence stations and ordinary stations.

## Bastion plan probe and save analysis

The repair drone probe found every bastion with exactly one copy's worth of modules and drone capacity (Argon 18 modules / 170 units of a 36-entry, two-copy plan), while bastions have been seen in game with both copies. Two independent checks:

- **`atf_probe_bastionplan/`** (read-only). 30 s after load, then 10 and 20 minutes later, then hourly, for every defence station: module counts by state, a separate component search (`find_object_component` for modules, defence modules, turrets), every module's height above the station, the current and planned construction sequences entry by entry, staged-construction flags and the build storage state. Analyse:
  ```bash
  python3 probes/analyse_bastionplan.py "<user folder>/logs/atf_probe_bastionplan" --out probes/bastionplan_report.md
  ```
- **`analyse_save.py`** reads a savegame directly (no game running, no probe needed):
  ```bash
  python3 -I probes/analyse_save.py "<user folder>/save/<name>.xml.gz" --out probes/save_analysis
  ```
  It reports every station's modules and their heights, construction-sequence entry counts, and how the save names bastions, and writes the full XML of the first bastion to `first_bastion.xml`. The save format is undocumented, so it is exploratory: it also lists the element and attribute names it found, and has a fallback that needs no bastion id (defence stations with modules more than 500 m up).

## Plan test probe

The first save analysis (2026-11-21, a new game saved at 43 s) settled *what* happens: every bastion's built modules **and** its stored construction sequence hold only the first copy of the stacked plan (Argon 18 of 36). `atf_probe_plantest/` tests *why*, in a throwaway game:

- `make_plans.py` writes `libraries/constructionplans.xml`: the vanilla Argon defence plan as a control, and copies of it with the second copy 1994 m up (identical to the mod's `atf_bastion_arg_defence`), 1400 m up, 3500 m up, 1994 m down, and 4000 m to the side.
- 60 s after load the probe spawns one operational station per plan in Argon Prime, plus the mod's real plan, plus two in construction state (their queued build shows how many entries the game holds for a plan before placing anything). It logs them 15 s and 3 minutes later, then destroys them.
- Read `logs/atf_probe_plantest/summary.log`: one line per test station with its module count, height range and sequence sizes.

## Economy safety v1 metrics probe

`atf_probe_metrics/` measures the economy safety v1 feature ([spec](../docs/economy-safety-v1-spec.md) §9) for the first long test run and answers the §10 test cases. It is read-only **except the kill switch**: from game age 4:00:00 to 5:00:00 it sets `global.$ATF_Safety.$Enabled = false`, then back to `true` (`$KillStart` / `$KillEnd` at the top of the MD file; a load inside the window re-applies `false` within 10 s). From 5:00:00 on, the first check after a load also sets `$Enabled` back to `true` if it is `false`, even if this probe did not disable it (once per save). All of these are in `summary.log`. `save="0"`, but its state (per-ship records keyed by seed) lives in the savegame, so expect a slightly larger save.

**Run plan**
1. Install only `after_the_fall` and `atf_probe_metrics` in `extensions/` (`atf_probe_repairdrones` may be added; it is independent). **Do not install `atf_probes`** for this run: it hooks the same trade/mine sector search the core filters (`lib.find.sectors.inrange`), which skews the performance numbers, and writes about 30 MB of its own data. Launch options as above (`-scriptlogfiles` is required).
2. Move away old `logs/atf_probe_metrics` output, then start a **new game**.
3. **Within 15 game minutes**, open `summary.log` and find the `TRADE EVENTS` line (written after the first 10-minute fleet pass of every load). `TRADE EVENTS OK: n ...` means trade counting works. `WARNING: TRADE EVENTS MISSING` means the per-sector `event_trade_completed` listeners never fired: every trade column will be empty. A `TRADE LISTENERS: armed n sectors` line shows when listeners were added (the first load; on a save made with an older probe, the first load with this one should arm them too — expected, but not yet verified in game). Stop and report it; the rest of the run is still useful, but the trade questions stay open.
4. At about 1 h game time: save, quit to the desktop, restart and load that save (tests that all state survives).
5. Keep running to at least 10 h (15 h is better). SETA is fine. After the window, do not load a save made before 4 h: the window would run again and mix into the data.
6. Analyse:
   ```bash
   python3 probes/analyse_metrics.py "<user folder>/logs/atf_probe_metrics" --out probes/metrics_report.md
   ```
   `--kill START END` (game seconds) overrides the window if it was changed. The analyser stops with an error if the folder is missing or holds no probe rows, and prints a **TRADE DATA MISSING** banner (and leaves the trade columns out) if no trade event was seen.

**Never keep playing a save made between 4:00 and 5:00 without this probe installed.** The core stays switched off in that save (`$Enabled = false` is stored in it) until the probe turns it back on. If it happens, reinstall the probe and load the save: past 5:00 it restores `$Enabled` within 10 s and logs `KILL SWITCH RESTORED`.

**Check first** in `summary.log`: `session start` lines show the core table and guard job count; the `TRADE EVENTS` line (step 3); the `LISTENER CUES: TradeSetup=… TradeSector=… CVSpawnLogged=… CVAttacked=… GuardAttacked=… GuardKill=… CVSector=…` self-test written at every load (each listener should be `waiting`; TradeSetup is a one-shot and reads `complete` once it has run; `null` means the cue does not exist in this save — the engine did not create a cue added after the save was made — and its CSV files stay empty); `COHORT SLOT: back-filled …` on the first load of a save from an older probe whose ship records lacked the cohort slot; a `WARNING: game age ... is past the kill window end` line means the save was already past 5:00 when the probe first ran in it, so there is no kill-window data.

**Loads.** Every CSV row and summary line starts with `session;load`. `session` counts loads of the save line and is stored in the save, so it repeats when the same save is loaded twice; `load` (`YYYYmmdd-HHMMSS-s<session>`, wall-clock time of the load) is unique. The analyser orders loads by it and, for each load, drops the rows of earlier loads from that load's starting game time on (a reload of an older save or autosave replaces that stretch of history). The overview lists every load and how many rows were dropped.

**Files** (all in `logs/atf_probe_metrics/`; rows per game hour, roughly): `ships.csv` registry of every tracked NPC trader, miner, CV and builder guard (about 5,000 at start, then a few hundred), `ship_snap.csv` per-ship trade counts and idle samples every 30 min (about 10,000), `losses.csv` every tracked ship destroyed with cohort, place, danger flags and killer (hundreds), `fleet.csv` per owner × role × cohort every 10 min: idle states, trades, losses, unsafe-sector entries (about 1,000), `dangerentries.csv` safe-cohort ships entering a sector unsafe for them, `stations.csv` product and input stock fill per NPC station every 30 min (about 2,000), `territory.csv` / `territory_changes.csv`, `builds.csv` active build storages every 10 min (last 12 columns: build progress `modsbuilt modscon seqcount stage stages curmod elapsedstep steptime elapsedtotal totaltime slotwares slotunits`), `build_events.csv` builds started / finished / cancelled, `cvs.csv` (columns `tgtmodsbuilt tgtmodscon cvwork`: the target station's module counts and whether its build processor is building; then the escort-effect columns `cvhull cvshield` (%), `escdistkm` (distance CV to its escorting guard, -1 if unescorted or in another sector), `escortrole` (guard_lead / guard_l2; the guard's id code is the older `escortby`), `cvorderage` (seconds since the probe first saw this DeployToStation target: the game exposes no order start time), `noescort` = `escorted`, `na` (no DeployToStation order, current or queued), `safe` (site sector not flagged tier 2: the core escorts only to tier-2 flagged sites), `hostile` (flagged, but owned by an NPC faction hostile to the CV's: the core never escorts there), `disabled` (kill switch), `nosquad`, `assigned_notattached` (the faction squad's `$cv` is this CV but its guard is not escorting it yet), `squadbusy` (squad assigned to another CV), or `unassigned` (free squad that has not picked this CV: assignment latency)). `target` and the target columns come from the CV's DeployToStation order, current or queued (the core's `CVDeployOrder` lookup: current order, else `.orders`, the default order as a last resort); `order` is the current order and `guards.csv` every 5 min (`cvdeploying` = CVs with a DeployToStation order, current or queued), `cvtrips.csv` one row per CV trip (CV seed + target station) when it ends (`outcome` reached / died_enroute / died_deployed / retargeted / cancelled; a queued deploy keeps the trip open while the current order is something else; a new target after the CV was seen deployed closes the trip as `reached`, before deployment as `retargeted`; start, duration, samples and escorted samples before deployment, `firstesc` time first seen escorted, `maxdanger` 0 none / 1 tier-2 flagged / 2 xenon-owned or contested (`$xenowned`: owned by Xenon or Kha'ak, or contested by Xenon) over the sectors it entered (`sectors`, `dangersectors`), target owner and sector owner, killer owner and method on a death; `cancelled` may include a CV that deployed and finished inside one 5-min sample, and a trip's start is when the probe first saw the order), `combat.csv` a tracked CV or guard ship attacked (at most one row per victim per 60 s: role, victim hull / shield %, attacker class / owner / macro, `escorted` for a CV, `guardassigned` for a guard = its faction squad's `$hascv` (the squad has a CV; not proof that this guard escorts it), `subs` = live subordinates), `guardkills.csv` a guard ship killed a ship or station (`event_object_killed_object`; per-killer running `killcount`, `xenonvictim`), `cvspawns.csv` one row per F2 CV failsafe attempt (from the core's `md.ATF_Builders.CVSpawnLog` signal), `danger.csv` / `danger_flips.csv` every 3 min, `stats.csv` (`global.$ATF_Safety.$Stats`) and `perf.csv` every 10 min.

**Notes.** Trades come from one `event_trade_completed` listener per sector (a single `space="player.galaxy"` listener never fires: trade events do not bubble up to the galaxy). A save reloaded with this probe part-way through a run counts trades from that load on; the analyser then leaves trades out of the whole-run tables (they say `trade columns left out of whole-run tables: trades were only counted from h X`) and reports them in section 12, without the hour after the kill window (recovery), as in the A/B tables. `TRADE DATA MISSING` appears only when no trade was seen at all. Trades count both sides of a trade, so a trader's buy and sell are two trades and a miner selling is one. Cohorts are percent slots: `slot = (abs(seed) % 100 + offset) % 100`, the first `VerySafeShipPct` (40) slots are `tier1` ('very safe'), the next `SafeShipPct` (25) `tier2` ('safe'), the rest `vanilla` (35 %); `ships.csv` logs `seed100` = `abs(seed) % 100`. The cohort and tier are not fixed for life: the core rotates the slot (`global.$ATF_Safety.$CohortOffset`), and every CSV row carries the cohort at that moment (losses: at death); `fleet.csv` logs the offset in its last column `cohoff`. Per-ship tables that attribute a ship to one cohort (first row seen) are therefore approximate on long runs. Ships are keyed by seed in the probe and matched across sessions by id code, job and class in the analyser. Idle means the ship is in its default routine (`TradeRoutine`, `MiningRoutine`, ...) with no trade order. A loss counts as a combat loss only when a killer is known or the kill method is a hit (bullet, missile, bomb, mine, area damage) or a low-attention attack; `removed` (recycling, script despawns), `timedout`, `targetpointdiscarded` and the other non-combat methods never count. Per-ship trade statistics in the A/B tables use only the trades made in core-on time (before the window and from 1 h after it), with a lost ship's final count taken from its loss row. "Player ships untouched" can only be checked indirectly, from the player's own traders' idle share and trade rate. Section 7b (CV escort effect) groups trips by escort share: `not observed before arrival` (no 5-min sample before the CV was seen deployed: escort unknown) is kept apart from `never escorted`, and only combat-like deaths (the same killer / kill-method test as losses) count as `died_*`; removed, timed out and other non-combat ends show as `removed (not combat)`. If 7b has no rows, the probe is older than these metrics or the listener cues are missing in that save (see `LISTENER CUES`).

## Files written

All in `logs/atf_probes/`, `;`-separated. A `#cols;` line before each block names the columns.

`summary.log`, `p1_seeds.csv`, `p2_gates.csv`, `p2_paths.csv`, `p2_pathelems.csv`, `p2_passages.csv`,
`p9_findsectors.csv` (capped at 20 000 rows per session), `p10_buildstorages.csv`, `p10_wares.csv`,
`p11_losses.csv`, `p11_census.csv`, `p12_threat.csv`, and from the active set `p3_jobship.csv`,
`p6_addcargo.csv`, `p7_blacklist.csv`, `p8_escort.csv`.

## Checked offline

- All MD and AI-script files validate against the game's `md.xsd` / `aiscripts.xsd` (xmllint).
- `verification/simulate.py --mod probes/atf_probes` applies the diffs to vanilla 9.0. Every selector resolves to exactly one node except the deliberate P5 one.
- The P7 Lua runs under LuaJIT with the game functions stubbed (struct layout, event flow, cleanup).
- `analyse.py` runs on synthetic data of the same shape.

**Not checkable offline:** property names inside expressions (for example `isdeployedconstructionvessel`, `exithighway.exitjumpgate`), what the game prints for times and booleans, and whether a destroyed ship's properties are still readable in `event_object_destroyed`. The first in-game run will show any of these as script errors or `null` columns.
