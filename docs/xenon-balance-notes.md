# Xenon offensive balance: how it works, and levers for future tuning

Status (2026-11-24): **no tuning planned yet.** The mod is probably challenging enough; revisit after a long
run with the 3.1.2 changes (Boron Xenon jobs working, draftable fleets, solars at stranded wharfs,
long-range energy traders, unsafe-build gate parse fix). This note records how Xenon assaults actually
work in vanilla X4 9.0, what a 10.5 h run of the previous build showed, and which levers exist.

## 1. How a Xenon invasion works (vanilla, unchanged by the mod)

Sources: `md/factionlogic.xml` (EvaluateGoals ~795-835, UpdateData ~955-985),
`md/factiongoal_invade_space.xml`, `md/factionsubgoal_defendarea.xml`.

- **Targets.** Every 28 s each faction lists candidates: every sector it does not own that is reached from
  one of its sectors through an active gate or superhighway, and that is owned or contested by a faction
  at war with it, or ownerless with faction logic on. Sectors it already contests get a hold-space goal
  instead. One goal (of any type) starts per tick, chosen by weighted random; a target with a running
  invasion is skipped. Result: about one invasion per valid border target at all times (24 for Xenon at
  20 h of an earlier run), restarting as each ends.
- **Phases.** `prepare_for_invasion` (10 min to 1 h) -> `beachhead` if ready strength >= MinimumStrength
  (46), else hand-off and end -> `beachhead` (5-10 min) builds a defence platform at the entry gate ->
  hand-off once a claiming station is operational, else `retreat` (10 min) -> end. A platform takes
  0.6-3.2 h to build, so the goal that builds it usually logs "retreat"; the sector flips later.
- **Recruitment** (`defendarea.xml` ~296-430). Each invasion has 3 DefendArea sub-goals. Every 17-25 s
  while preparing, each one searches the sectors within **2 clusters of its target** for Xenon ships that
  are commandeerable, job-tagged `factionlogic, military`, purpose fight, and commandeers them until it
  has its wanted strength. A commandeered ship is reserved: no other goal can find it until that
  sub-goal ends (release / hand-off), the ship changes owner or dies. If still short, the sub-goal orders
  new job ships from shipyards, up to a quarter of its wanted strength.
- **Hold-space goals** (one per owned sector; Xenon had 89) recruit the same way, through the same
  sub-goals and filter, and never time out, so they keep what they take.
- **Shipyard choice for job ships** (`md/job_helper.xml`): any yard galaxy-wide that can build the ship
  and has a free build slot, scored by its resource prices and gate distance (capped at 4 jumps),
  weighted random. Queue length and stock are not checked. Observed: median 7 jumps between a job's
  sector and the yard building for it.

## 2. The natural balance this creates

- **Expansion turns attackers into garrisons.** Each new Xenon sector adds a hold goal that recruits from
  the same small pool of draftable ships and keeps them. The pool does not grow with territory (it is set
  by job quotas), so the further Xenon spread, the less is free for assaults. 10 h save: hold goals held
  ~545 ships, all 25 invasions together 13.
- **Spread thin.** An invasion only sees draftable ships within 2 clusters of its target. Most of the
  ~7,400 Xenon warships are escorts or zone patrols that cannot be drafted, and the draftable ones count
  only if they are near that front and not already taken by the local hold goals.
- **Reinforcement from afar is limited** to the quarter-strength job-ship orders, which depend on Xenon
  yards actually building (energy-starved wharfs often were not).
- Expedition invasions (galaxy-wide recruitment, max 2) never happen for Xenon in this setup.

## 3. What the 10.5 h run (build before 3.1.2) showed

From the debug log's economy-verbose `#FL#` goal lines plus the probe's `territory_changes.csv`.

| | Goals | Beachheads | Sectors taken |
|---|---|---|---|
| Xenon | 324 | 46 (21 vs faction space, 25 vs ownerless) | 17, all ownerless |
| Other factions | 353 | 23 (11 into Xenon space) | 0 |

- About **6.6 beachheads per hour** overall; **~2 per hour are Xenon assaults on faction space**
  (Zyarth's Dominion IV/X, Mars, Venus, Cardinal's Redress, Brennan's Triumph, Ianamus Zura IV/VII,
  Hewa's Twin II, Rolk's Demise, Hatikvah's Choice I, ...), ~1 per hour faction counter-attacks.
  Beachheads per hour fell from ~9.6 (h 0-4) to ~4.2 (h 5-9).
- Xenon took ownerless space at ~3.6 sectors/h for 2.5 h, then ~1.4/h; later sectors needed 5-10 goals.
- **No faction-owned sector changed hands** in 10.5 h. Claim platforms alone did not flip faction
  sectors (most likely because the owner's stations keep the claim; not confirmed).
- Gameplay reading: steady front-line pressure across most factions, rarely a breakthrough — arguably
  the right feel for a player-driven war.

## 4. Levers, if Xenon should push harder (or softer)

Ordered from least to most invasive. All are data/job changes unless noted.

1. **Draftable fleets near chosen fronts** (`mod_templates/jobs.xml`, `atf_xenon_draft_*`):
   commandeerable + `factionlogic, military`. Caveat: the local hold goals take them first, so place them
   one or two clusters beyond the hold sectors, toward the target front, or add more than the hold goals
   absorb.
2. **Quotas of vanilla draftable jobs** (`xenon_fighter_patrol_s_zone`, `xenon_destroyer_patrol_xl_cluster`,
   `xenon_carrier_patrol_xl_border_cluster`) via jobs.xml replace ops: a bigger pool for both hold and
   invade goals.
3. **Supply at front-line wharfs/shipyards** so the invasions' own job-ship orders get built: solar
   stations next to wharfs (`territories.fs` `newXenonStations`), energy-trader coverage (sector traders
   `atf_xenon_*_trader_*`, the 30-jump `atf_xenon_trader_m_energy_longrange`).
4. **Fewer hold goals hoarding ships** — vanilla MD patch territory (e.g. lower hold-goal desired
   strength in interior sectors). Fragile across game updates; avoid unless needed.
5. **Invasion parameters** — vanilla MD patches: MinimumStrength (46), prepare max time (1 h), beachhead
   length (5-10 min), the 2-cluster recruitment radius (`invade_space.xml` ~226), or a cap on concurrent
   invasions (a single insertion after the shuffle in the `Evaluate` library was worked out: count
   running Invade goals in `$Goals`, empty `$EvaluationSectors` at the cap). Most powerful, most
   fragile; deliberately not done (2026-11-23: "the jobs etc. should be sufficient without changing the
   vanilla logic").

To make Xenon *softer*, reverse 1-3 (fewer draftable/near-front fleets, weaker front-line supply).

## 5. How to measure after a change

- Enable economy-verbose logging (the run already writes `#FL#` lines to the debug log) and count
  `beachhead` per hour by attacker / target owner, plus sector flips from `territory_changes.csv`. The
  analysis scripts used for section 3 are in the 2026-11-24 session scratch (`inv/parse_fl.py`); worth
  folding into `probes/analyse_metrics.py` if this becomes a regular check.
- Watch for faction-owned sectors changing hands, the rate of Xenon assaults on faction space
  (baseline ~2/h), and faction counter-attacks (baseline ~1/h).

## 6. 61 h run baseline (2026-11-27 analysis; first long run with economy safety v1)

New game 2026-11-24 on the 3.1.2 build. Debug log (`#FL#`) covers h19.2-60.9.

- **Invasion funnel (Xenon):** ~22 prepares/h steady; beachheads **2.42/h vs faction space**
  (101 in 41.7 h), ~0 vs ownerless (expansion is done: 93 ownerless sectors taken by h39, 73->93).
  Conversion prepares->beachhead is RISING as the run ages: 9.3 % (h20-30) -> 11.0 % (h40-50) ->
  15.7 % (h50-60). Recruitment increasingly reaches MinimumStrength; pressure builds, not fades.
- **Faction counter-attacks collapsed:** 2 beachheads into Xenon space in 41.7 h (was ~1/h in the
  10.5 h pre-3.1.2 run). Factions prepare (~3/h each) but almost never reach strength. Accepted for
  now (fits the mod's premise); it means factions will not reclaim space on their own.
- **No faction-owned sector changed hands in 61 h** (137 true-owner changes, all ownerless->someone,
  plus one argon reclaim that reverted). Beachheads reached Argon Prime (2x), Mars (3x), Venus —
  claim platforms never held. Hottest targets: Zyarth's Dominion X (15x), Windfall (16x),
  Cardinal's Redress (10x), Trinity Sanctum III (9x).
- **Bastion attrition at 60 h** (fitted turrets vs the ~98 % M / ~74-80 % L level-0.8 spawn
  baseline; median across each faction's bastions, from `analyse_save.py`):
  - argon: M 76 %, L 47 % — the only faction under heavy sustained wear (all 3 Argon Prime
    gate-pairs front-line; 21 module-rebuild events; rebuilt modules refit lean). **User verdict
    2026-11-27: this is the desired balance** — by 60 h the player should be ramping up and argon's
    thinning line is "something to do". Treat ~0.4-0.5 pp/h L-fill erosion at a hot front as the
    reference rate, not a bug.
  - antigone L 74 (min 69), teladi L 76 (min 66, a couple of worn gates), paranid L 81,
    holyorder L 80, loanshark L 74, hatikvah L 74, boron/pioneers/terran/split: at spawn level —
    no measurable attrition.
  - freesplit measured 47/47 — a loadout bug, not attrition (fixed 2026-11-27: freesplit moved off
    PlanLoadoutFactions to the 0.8 level; verified in a 2026-11-27 fresh start at 98 % M / 98 % L
    turret fill with a normal drone complement). Split bastions keep the plan's hand-crafted 100 %
    fit but spawn with ZERO drones, accepted trade-off: a `<unit>` in the plan's
    `<upgrades><ammunition>` does NOT grant units — the fresh start showed the engine zeroes it
    (`exact="0"` in the saved sequence: sequence ammunition is a current-stock snapshot, not an
    initial grant, which also explains vanilla ter_supportstation's dumped `exact="0"` repair line).
    The 12-repair-drone plan entry was removed again; no scripts, vanilla stations untouched.
