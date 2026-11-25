# NPC economy safety — design

Status: **v1 being built (2026-11-21).** The binding build contract is [economy-safety-v1-spec.md](economy-safety-v1-spec.md); where this document and the spec differ, the spec records the later decision. Last updated 2026-11-20 (seed-hash cohort, ring triples, always-on trickle, builder test by local forces, builder-guard group; gate-camping and defence fast-fill withdrawn).
Game version researched: X4 9.0. Unpacked data is in `X4_unpacked_data/9.0`; paths below are relative to it unless they start with a project file name.

## 1. Problem and goals

Long-running After the Fall games stagnate. NPC traders, miners and construction vessels (CVs) fly into or through Xenon-held or Xenon-infested space and die, and the faction economies never recover. Station builds stall because supplies and builders never arrive.

Goals:

1. Most NPC economy ships (target **75 %**) operate only in safe sectors: own space plus safe allied or neutral sectors. The rest (**25 %**) keep vanilla behaviour and take the risks.
2. S/M ships may cross a dangerous sector when they ride the local highway straight through it (§4.2).
3. NPC station building keeps working. Build storages can still be supplied, builders survive more often, and a collapsed economy can bootstrap itself back.
4. **Military jobs are untouched.** Invasions, patrols and defence behave as today.
5. Stay compatible with popular mods: small, add-only changes, and no edits to the "hot" vanilla trade scripts.

Non-goals:
- Player ships are never affected.
- Xenon and Kha'ak are never helped.
- Re-routing ships around dangerous sectors is out of scope (§5.5 explains why).

## 2. Decisions

| Decision | Choice | Why |
|---|---|---|
| Packaging | **One mod** (After the Fall), using only small `add`-only patches (§8) | User decision 2026-11-17 |
| Steering model | Cohort split: 75 % safe-only, 25 % vanilla | User decision 2026-11-17 |
| How the cohort is assigned | **Hash of the ship's persistent `seed`**, computed wherever it is needed: `abs(ship.seed) % 97 lt 24` means vanilla cohort. No stored state, no MD cohort script, no existing-save sweep. Jobs are not cloned | Cloning jobs breaks story job swaps, loses ships in existing saves, and is blind to other mods' job edits (§5.1). The hash idea is the user's (2026-11-20). *(Replaced 2026-11-23 by percent slots, see §10 and [v1 spec §4.1](economy-safety-v1-spec.md).)* |
| Danger detection | Ship presence (threat score) plus ownership, from a throttled sweep. No distress-call trigger in v1 | Xenon fleets roam sectors they do not own; attacks are too frequent to react to and do not by themselves mean danger (§4.1) |
| Build-storage supply | **Always trickle** wares into NPC non-Xenon build storages | User decision 2026-11-20 (§6.1) |
| Builder protection | **Dedicated builder-guard group per faction** (new jobs), used only for builds outside safe space, invisible to faction logic | User proposal 2026-11-20 (§6.4) |
| Route control | Refuse destinations whose route is unsafe. No engine blacklists | Blacklists need Lua with Protected UI Mode off, clash with Faction Enhancer, and cannot express the highway rule (§5.5) |
| Builder failsafe | Spawn a real job CV in safe space when a faction has none | User request |
| Highway rule | S/M transit through a dangerous ring sector is safe when entered and left by its two ring neighbours (sector triples) | User insight 2026-11-16; triples 2026-11-20 (§4.2) |
| Builder go/no-go | Decided by local forces only (`$outgunned`), not by ownership | 2026-11-20: ownership would block all expansion (§6.3) |
| Invasion-beachhead defence stations | No special handling: unless the subgoal has failed, the site is left standing as an ordinary NPC build site when the invasion moves on, and the normal trickle finishes it (§6.1) | Adversarial review 2026-11-20 |
| Vanilla bug fixes | Out of scope: the mod does not patch vanilla bugs such as the beachhead `'overtime'` typo | User 2026-11-20 |

**Decision log** (newest first)

| Date | Change |
|---|---|
| 2026-11-21 | User decisions for v1 (spec: `economy-safety-v1-spec.md`): own-faction sectors always safe; two safe tiers (MinThreat 15 / 30 by a second seed hash); `ClearTime` 4 min; trickle outside own territory after 90 min, inside only after 3 h, both aiming to finish by 4 h; F2 only when a faction owns zero CVs, cooldown 15 min, only factions with builder jobs; no cohorts and no B1 refusal for CVs; one builder-guard squad per faction (2 L incl. Boron Guppy, 4 M, 12 S, quality 1.0), leader and squad always spawned, losses reinforced at shipyards, L2 promoted when the leader dies, new squad when both L are lost, release follows the CV (no timeout); pirates excluded from everything; kill switch lives in the metrics probe mod (core off 4:00–5:00) |
| 2026-11-21 | Probe 1: ship seeds survive save, quit and reload (0 of 11,025 changed); the seed-hash cohort stands (§4.3) |
| 2026-11-21 | User: danger sweep scans one sector per frame, full pass every 3 min (§4.1, §10) |
| 2026-11-21 | User: no Xenon-station term in the danger rule; ownership covers 88 % of station kills (§4.1) |
| 2026-11-21 | Second probe run (new game, about 34 game minutes, all three probe mods). Settled 1, 2b, 3, 6, 12 (first data); 8 escort phase confirmed, release still unseen. Findings that touch the design: Xenon stations made 52 % of kills, mostly in Xenon space (§4.1), the sweep costs about 1 s of game time, `MinThreat`/`Ratio` provisional (§10). P10 had a ware-list bug (fixed) |
| 2026-11-21 | First probe run (about 34 game minutes, busy save, passive and active together). Settled: 2, 4, 5, 7, 9, B1; partly 3, 6, 8, 11. P1, P10, P12 and the later samples of P3/P6/P8 got no data (two MD structure bugs in the probes, fixed). Design changes: `iscommandeered` dropped as an exemption (§4.3); trickle caps at the remaining need because `add_cargo` has no limit (§6.1) |
| 2026-11-21 | Phase 0 probes built in `probes/`: passive set (1, 2, 4, 5, 9–12, B1) for real saves, active set (3, 6, 7, 8) for throwaway saves; probes 9–12 and B1 added |
| 2026-11-20 | User: vanilla bug fixes are out of scope; the beachhead `'overtime'` typo stays unpatched (§6.1, §11 question 4 removed) |
| 2026-11-20 | Beachhead corrected after adversarial review: "almost never complete" was wrong. The invasion goal itself rarely finishes the station, but most sites are left standing as normal build sites (§6.1). Found a vanilla typo (`'failed'` where `'overtime'` was meant) |
| 2026-11-20 | Beachhead defence-station timing sent for an independent adversarial check after the user challenged it |
| 2026-11-20 | Builder protection: the user's dedicated builder-guard group replaces "borrow existing military" as the recommendation |
| 2026-11-20 | Withdrawn: gate-camping exposure. Local highways connect directly to ring gates |
| 2026-11-20 | Withdrawn: near-instant fill for defence stations. Normal defence stations (Hold Space) have no deadline |
| 2026-11-20 | Trickle is always on, with no fill stage (user) |
| 2026-11-20 | Cohort from a seed hash instead of a stored roll (user idea); no existing-save sweep needed |
| 2026-11-20 | Dropped the distress-call trigger for danger rescans: attacks are too frequent and not proof of danger (user) |
| 2026-11-17 | One mod with add-only hooks; engine blacklists rejected as the main mechanism |
| 2026-11-17 | 75/25 safe/vanilla cohort split (user); job cloning rejected |

## 3. What the game actually does (research summary)

Verified in the 9.0 files unless marked *unverified*.

**Job ships and their home sector**
- `<location>` in `libraries/jobs.xml` defines which sectors are valid *homes* for a job.
- The job engine assigns each ship a home (`jobmainsector`) before it is built. The shipyard is then chosen by price and by distance to that home (`md/job_helper.xml` ~124–175). New territory becomes eligible automatically.
- Trader and miner orders use the home as the anchor of their range. Vanilla economy jobs use `maxbuy`/`maxsell` = 5 gate jumps.
- Military job homes are also moved by `RedeployJobShips` (`md/factionlogic.xml:1202`). Economy homes are not.

**How destinations are chosen**
- `aiscripts/lib.find.sectors.inrange.xml` builds the candidate sector list for TradeRoutine, MiningRoutine, Middleman and SalvageRoutine, all of which are civilian orders.
- NPC ships without a blacklist take the branch that only filters on gate distance (lines 116–165).
- The file has one `<return value="$spaces"/>` (line 201) and contains no `<wait>`, so it never sits half-run inside a save.
- The trade routine only checks hostility after a failed search (`order.trade.routine.xml` ~693–720).
- Miners avoid enemy-*owned* sectors. NPC miners deliberately fall back to a hostile sector when nothing else is found (`order.mining.routine.xml` ~1399–1412).
- Job order params that exist:
  - `maxbuy` / `maxsell`
  - `buyfromfactions` / `selltofactions` (filters the trade partner's owner, not the sector)
  - mining `preferownspace`
  - builder `maxjumps` / `ownfactiononly`

**Routes**
- Paths are plain shortest jump paths (`move.generic.xml` ~843–873).
- `get_jump_path` and `move_to` accept only a blacklist. NPC moves drop the blacklist when no path exists (`$strictblacklist` is only true for player ships).
- `order.trade.perform` aborts a trade whose target is blacklisted only for player ships (`$internalorder = this.isplayerowned`, line 72; checks at 156 and 300). So NPC ships never abort a trade mid-trip, blacklist or not.
- Blacklists cannot be created or assigned from MD or AI scripts. They can be created and assigned to NPC ships through Lua FFI (`CreateBlacklist2`, `UpdateBlacklist2`, `SetControllableBlacklist`), which is how Faction Enhancer does it (§7).
  - The `BlacklistInfo2` struct carries an explicit sector macro list, a faction list, a `relation` (evaluated relative to the player) and `hazardous`.
  - Lua from extensions only works with Protected UI Mode off. The setting exists in 9.0 (text ids 12723–12727 in `t/0001-l044.xml`).

**Danger information**
- Sector `owner`, `iscontested` and `contestingfactions` reflect stations only.
- Faction logic keeps `tag.border` on its own sectors that border enemy space, and `global.$FactionManagers.{$f}.$ClaimedSectors`. Both are refreshed about every 28 s.
- There is no precomputed threat value per sector. Ship scans are needed: `find_ship … primarypurpose="purpose.fight" multiple="true"`, summing `.threatscore`. `md/factiongoal_patrolcoordinationservice.xml:121–133` already does this.
- Every attacked ship signals `player.galaxy` with `'ship_in_distress'` (param2 = victim, param3 = attacker) from `aiscripts/interrupt.attacked.xml:234/259/268`. Vanilla's patrol coordination listens to it (`factiongoal_patrolcoordinationservice.xml:71–77`). It is a cheap, global, immediate event.

**Station building**
- NPC build storages are supplied only by:
  - free traders, which get a +300 000 trade-value bonus for build-storage offers (`trade.find.free.xml:554–558`);
  - freighters commandeered by the economy logic and anchored on the request sector.
  
  There is no vanilla cheat.
- A build storage asks for a CV only once all wares are present (`build.buildstorage.xml:195–233`).
  - Any faction's CV with dock relation within 5 clusters can answer.
  - The CV's acceptance handler is in `order.build.find.task.xml`, lines 30–57.
- Faction logic removes stalled builds after these timeouts (`parameters.xml:1715–1722`; logic in `factionlogic_economy.xml:584–606`):

  | Build type | Removed if not started after | Removed if started but unfinished after |
  |---|---|---|
  | Factory | 15 h | 10 h |
  | Production expansion | 5 h | 5 h |
- Xenon and Yaki builds need no CV (`modulesets.xml:18–20`, `constructionvesselrequired="false"`).
- NPC shipyards need a ship's build wares physically in stock to rebuild a lost CV (`build.shiptrader.xml:504–525`). A starved economy therefore never replaces its builders.
- The builder job's loadout is quality 0.71 with variation 0.5 (`jobs.xml:1788–1809`).

**Escort precedents**
- Vanilla deep-space mining fleets: one lead miner, 2–3 sub-miners, and one S-fighter escort group per miner.
- Boron L universal traders: each has 2 corvettes, and each corvette a gunboat.
- No vanilla builder has escorts.
- Commandeer pattern: `find_ship_by_true_owner commandeerable="true"`, then `commandeer_object`, give orders, and `release_commandeered_object` (`md/factionsubgoal_defendarea.xml` ~410–844).

## 4. Shared building blocks

### 4.1 Danger map (new MD file)

A global table `global.$ATF_Danger` keyed by sector.

**Slow sweep.** One cue walks the galaxy **one sector per frame**, using the throttling pattern of vanilla `RedeployJobShips`: process one sector, `<delay exact="1ms"/>`, reset. A full pass starts every `SweepInterval` (3 min).

- Skip the scan for sectors owned by Xenon or Kha'ak. They are dangerous by ownership, and they are most of the map. This roughly halves the work.
- *Probe 12 (2026-11-21):* a full 152-sector scan at 3 sectors per frame took 1.1–1.3 s of game time with about 12,000 ships. **Decision (user, 2026-11-21):** spend that headroom on smoothness, not frequency: one sector per frame, so no single frame does more than one sector's scan, and a full pass every 3 minutes instead of 3–5.

**No distress-call trigger in v1.** Every attacked ship that flees or calls for help broadcasts `'ship_in_distress'` to `player.galaxy` (`interrupt.attacked.xml:234/259/268`). There is no per-ship throttle, and attacks are constant in this mod. An attack also does not by itself make a sector dangerous: the defenders may easily handle the raiders.

If sweep latency later proves to cost ships, the listener may only *queue a priority rescan*:
- an O(1) check that the attacker is Xenon or Kha'ak;
- skip if the sector was scanned within `RescanCooldown` (e.g. 2 min) or is already queued;
- the rescan applies the normal threat rule, so a raid the defenders outgun leaves the sector safe.

That bounds the extra work to one scan per sector per cooldown, however many attacks happen.

Stored per sector:

| Field | Source |
|---|---|
| `$xenonthreat` | sum of `.threatscore` of Xenon and Kha'ak `purpose.fight` ships in the sector |
| `$defthreat` | sum of `.threatscore` of fight ships owned by factions hostile to Xenon |
| `$xenonowned` | sector owner is Xenon or Kha'ak, or `iscontestedby` Xenon |
| `$dangerous` | the rule below, with hysteresis; used by the trader/miner filter |
| `$outgunned` | threat part of the rule only (no ownership), with the same hysteresis; used by builders (§6.3) |
| `$since` | time the flag last changed |
| `global.$ATF_DangerVersion` | incremented whenever any flag changes; used to invalidate caches |

**Rule.** `dangerous = xenonowned or (xenonthreat ≥ MinThreat and xenonthreat > Ratio × defthreat)`.

*Probe data (second run, 2026-11-21):*
- 241 of 295 combat losses (82 %) were in Xenon-owned sectors, so ownership carries most of the rule.
- Xenon stations killed 153 of the 295 economy ships, but 135 of those kills (88 %) were in Xenon-owned sectors, which ownership already covers. Territory follows station ownership, so Xenon stations outside Xenon space are rare (8 of 80 non-Xenon sectors; 18 kills). **Decision (user, 2026-11-21): no separate station term.** Xenon ships are what the threat rule has to catch outside Xenon space: they made 30 of the kills there, against 18 by stations.
- Xenon fight ships were present in 57 of the 80 non-Xenon sectors, so a low `MinThreat` flags most of the map.
- Defender threat was small (median 20 against a Xenon median of 59), so `Ratio` made almost no difference between 1.0 and 2.0.
- `Ratio` starts at 1.2, one reading of "Xenon more than 20 % stronger than the defenders". Tune it in play.
- Threat score already weights S/M/L/XL, so no hand-made size points are needed.
- Hysteresis: a sector stays dangerous until it has tested safe for `ClearTime`, so a passing fleet does not flip it back and forth.

**At query time** a sector is unsafe for a ship if `$dangerous` is set, or the sector owner is an enemy of the ship's owner (`hasrelation.enemy`, checked live because relations differ per faction).

### 4.2 Highway transit rule

What the user calls the "superhighway" is a **local highway** in the game files: defined in `zonehighways.xml`, placed in `sectors.xml`, and usable by S/M ships only. The files' own "superhighways" (`sechighways.xml`, placed in `clusters.xml`) link sectors within one cluster. They give no transit cover, because the middle sector still has a 100–400 km leg in normal space.

- **Highway riders are immune at script level.** Target selection skips any ship inside a highway (`lib.target.selection.xml:106`), and every `fight.attack.*` script disengages when its target enters one.
- **The ring.** Vanilla has one closed ring of 12 sectors where the highway runs gate to gate in both directions. These highways plug straight into the jump gates: the `gate` class has `highwayentry`/`highwayexit` connections (`libraries/defaults.xml:1372–1377`), and `move.gate.xml:159` skips the normal gate approach for gates with an entry or exit highway. A ship goes highway → gate → highway with no leg in normal space, which matches what is seen in play. The mod changes no gates or highways.
  - Ring order: Argon Prime, Second Contact II, True Sight, Holy Vision, Pontifex's Claim, Pious Mists II, Unholy Retribution, Trinity Sanctum III, Bright Promise, Profit Center Alpha, Silent Witness I, Hatikvah's Choice I.
  - Argon and Paranid space are joined by the ring in both directions. Argon Prime to Trinity Sanctum III is 5 jumps via Hatikvah's Choice I, which is within the vanilla range of 5. Teladi space is off the ring.

**Danger lives on sectors; highway cover lives on passages.** The danger map stays a per-sector value. Highway cover is a property of a *passage* through a sector: which neighbour the ship enters from and which it leaves to. The two are combined only in the route check, never in the danger map.

**Rule.** On a path with sector sequence `… A, B, C …`, a dangerous intermediate sector B is covered when all of these hold:
1. The ship is S or M.
2. The ship is not a formation leader. Formation leaders do not use local highways (`move.generic.xml:84`), so **never escort S/M safe-cohort ships**. CVs are XL, so this does not affect builder escorts.
3. The triple `(A, B, C)` is in the static ring table: B is a ring sector and A and C are its two ring neighbours, in either order.

The start and destination sectors must still be safe in their own right.

**Why sector triples rather than gates.** Every pair of adjacent ring sectors is joined by exactly one jump gate (checked in `maps/xu_ep2_universe/galaxy.xml`). So "entered from A, left to C" already identifies the two ring gates. That removes the dependency on `gate.exithighway` and on the exact element layout of `get_jump_path`. The route check maps each path element to its `.sector` and drops consecutive duplicates, as `order.restock.subordinates.xml:165–171` does.

The table has 24 entries (12 sectors × 2 directions). Hand-write it, or have the generator emit it from `dataUniverse.fs`. A transit through the same cluster via a superhighway (e.g. Hatikvah's Choice III → I) is correctly not covered, because its neighbour is not a ring neighbour.

**Ring sectors and their gate counts.** True Sight, Pontifex's Claim, Unholy Retribution and Profit Center Alpha have only their two ring gates, so every transit through them is covered. The other eight have 3–6 gates, and transits using a non-ring gate are exposed.

**Hidden complexities**
- **No gate-camping exposure.** An earlier draft assumed about 0.7 km of open space at each ring gate. That figure was only the offset of the highway's attach point in the zone data; the highway connects directly to the gate, so Xenon parked at a ring gate cannot catch a highway rider.
- **The checked path may not be the flown path.** When two routes have equal jump counts, `get_jump_path` may return a different one from the route the engine flies. Around the ring there is no tie (5 jumps one way, 7 the other). Elsewhere it is an accepted approximation.
- **Highways cover only transit.** If a dangerous ring sector is the destination, or the ship's home, the ship leaves the highway there and is exposed. The rule therefore never applies to the first or last sector of a path.
- **Formation status can change.** A ship that gains a formation follower after the check stops using highways. This is rare for job traders, so it is accepted.

*Unverified (Phase 0):* that S/M job ships on a gate-to-gate ring passage really ride the highway, by watching a few in game.

### 4.3 Cohorts (no state, computed in the filter)

The 75/25 split is kept. What was rejected earlier is splitting it by *cloning jobs* (§5.1), not the split itself.

**Assignment by hash** (the user's idea).
- Every component has a persistent `seed` (`scriptproperties.xml:48`, type `largeint`). Vanilla already derives stable per-object choices from it: `abs(event.object.seed) % 29` in `md/conversations.xml:351`, with the comment "modulo odd number to prevent hidden dependencies between pseudo-random values".
- The filter script computes the cohort on the spot: `abs(this.ship.seed) % 97 lt 24` (≈ 24.7 %) means vanilla cohort; everything else is safe-only. Using an odd prime modulus keeps us uncorrelated with vanilla's and other mods' `% 2/3/4` uses.
- *(Replaced 2026-11-23: the `% 97 lt 24` vanilla hash and the separate `% 89 lt 45` tier hash became percent slots, `(abs(seed) % 100 + offset) % 100`: `VerySafeShipPct` 40 / `SafeShipPct` 25, the rest (35 %) vanilla, with the offset rotating over 10 h. See [v1 spec §4.1](economy-safety-v1-spec.md).)*
- Benefits over a stored roll:
  - no MD cohort script and no `event_job_ship_activated` listener;
  - no existing-save sweep: every ship already has a seed;
  - nothing is left behind on uninstall;
  - any other script (B1, debug readouts) can compute the same answer.
- `idcode` (the `AAA-123` string) cannot be used instead: MD strings support formatting only, with no substring or character-code operations.
- *Caveat:* the doc string says `seed` has its "highest level of randomness" for NPCs and docking bays, so ship seeds may be less random. Phase 0 checks the distribution of `abs(seed) % 97` over all NPC traders and miners. If it is badly skewed, fall back to a stored random roll (`$ship.$ATF_Cohort`), assigned lazily the first time the filter sees the ship. That needs no sweep either.

**Who is eligible.** Non-player job ships that are not Xenon or Kha'ak, with `primarypurpose` of `purpose.trade` or `purpose.mine`. Ships expose no job-tags property, so filter on purpose. Military, builder and auxiliary ships are excluded automatically.

**Exemptions.** A safe-cohort ship is treated as vanilla while its commander is a build storage. These ships must be able to reach a build site in any sector. Station-subordinate traders and miners stay in the cohort.

*Changed after the first probe run (2026-11-21):* `iscommandeered` is **not** usable as an exemption on its own. It is true for miners and traders assigned to a station: of the 1,879 non-Xenon hook calls in probe 9, 767 came from commandeered ships, and 734 of those had a station as commander. Exempting `iscommandeered` would exempt most station miners. The other 33 calls came from 12 commandeered free miners and traders with no commander, running their normal Mining/Trade routines; whether those are economy-logic supply runs is not clear yet. If supply runs need an exemption, test "commandeered and no commander", not `iscommandeered` alone.

## 5. Economy ships

### 5.1 Clone jobs (rejected)

Cloning would add 376 jobs, and has these problems:
- 165 of those jobs have a galaxy quota under 4, so a 75/25 split is lumpy.
- The Trinity merger swaps job ids by name (`md/story_paranid.xml` ~19756–19871), so clones would never be swapped.
- The pirate story picks shakedown targets by literal job id (`ego_dlc_pirate/md/story_criminal.xml:3739`).
- Lowering the originals' quotas makes the engine remove surplus ships in existing saves.
- Other mods' quota edits by job id would miss the clones.

### 5.2 MD-only steering via `edit_order_param` (not needed)

This was the fallback for a core mod without AI-script hooks.

- How it works: move each safe ship's `range` anchor inland and clamp `maxbuy`/`maxsell`. `edit_order_param` restarts a non-critical order (common.xsd:34307; precedent `md/encounters.xml:426–428`).
- Too coarse to keep: it controls the radius, not the route, and it cannot use the highway rule.
- It also has to be re-applied whenever job orders are restored.

With single-mod packaging it is dropped. It stays the plan B if the hook in §5.3 ever has to be removed.

### 5.3 Sector filter hook (chosen)

One `<add>` to `aiscripts/lib.find.sectors.inrange.xml`:

```xml
<add sel="/aiscript/attention/actions/do_else/return[@value='$spaces']" pos="before">
  <run_script name="'atf.lib.filter.sectors'" result="$spaces">
    <param name="spaces" value="$spaces"/>
    <param name="refsector" value="$refsector"/>
  </run_script>
</add>
```

`atf.lib.filter.sectors` returns `$spaces` unchanged unless all of these hold:
- `@global.$ATF_Safety.$Enabled` is set;
- the ship is eligible and its seed hash puts it in the safe cohort (§4.3);
- the ship is not exempt (§4.3).

Otherwise it:
1. Drops candidate sectors that are unsafe for this ship (§4.1).
2. Drops candidates whose jump path from `$refsector` crosses an unsafe sector that the highway rule does not cover (§4.2).
3. If nothing survives, returns the anchor if it is safe, else the nearest safe sector. If neither exists it returns the vanilla result unchanged, so a ship is never stranded.

**Route-check cache.** Results are cached in `global.$ATF_RouteCache.{$refsector}.{$candidate}.{sizeclass}` and dropped whenever `$ATF_DangerVersion` changes.
- Anchors are few (home sectors), so the hit rate should be high.
- On a miss the cost is one `get_jump_path` per candidate.
- If the path layout probe fails, a conservative check using distances alone works instead: candidate D is unsafe if any unsafe sector X satisfies `gd(A,X) + gd(X,D) == gd(A,D)`, with `gd` the engine's `gatedistance`. That check cannot apply the highway rule.

**Scope**
- The distance-table return at line 181, used by Middleman and Salvage, is left alone. Those orders are not in the cohort.
- The library runs for every NPC trader and miner, including Xenon ones. Non-flagged ships exit after one check, so the added cost is negligible.

**Save safety.** Neither the vanilla file nor the new script contains a `<wait>`. No ship can be saved mid-way through the patched code, so inserting a node cannot corrupt saved script positions.

**Known approximations**
- The route checked is anchor → candidate, not the ship's real route (current position → seller → buyer). This is close inside a compact safe region.
- If losses in transit persist, a second hook in `trade.find.free.xml` could check the real buy→sell leg. That file is hot (§8), so only add it if needed.

### 5.4 Mid-trip danger (known gap)

A ship already under way does not react when a sector on its route turns dangerous. That is vanilla behaviour: NPCs never abort a trade over a blacklist either (§3). Its own attack handler still flees.

A possible later addition: when the fast path flags a sector, restart safe-cohort ships that are flying through it with `edit_order_param`. Only worth doing if long-run tests show losses from this.

### 5.5 Engine blacklists, re-examined

FWEE's source shows that Lua *can* assign a sector-travel blacklist to NPC ships. It was compared with the danger-map filter as a full alternative, using a heat-map-driven sector list (`UpdateBlacklist2`) instead of FWEE's faction list.

| | Engine blacklist (Lua) | Danger map + filter hook (chosen) |
|---|---|---|
| Re-routes around danger | **Yes, verified (probe 7, 2026-11-21).** An NPC freighter given a Lua sector-travel blacklist planned the 3-jump detour and flew it without entering the blocked sector. The forum report that route generation ignores NPC blacklists did not hold here | No. Only refuses destinations whose shortest path is unsafe |
| Destination filtering | Native: the blacklist branch of `lib.find.sectors.inrange` already drops blacklisted sectors | One `add` hook |
| Highway rule | Not expressible per transit. Approximation: give S/M ships a travel list that omits ring sectors and an activity list that includes them. Transits entering a ring sector from a non-ring gate would then be wrongly allowed | Exact, per transit |
| Per-faction relations | No: one shared list for everybody, and the `relation` field is player-relative | Yes, checked live |
| Mid-trip abort | No: vanilla only aborts player trades (§3) | No |
| Runtime cost | Lowest; the engine does the work | Cached path checks |
| Works out of the box | **No.** Needs Protected UI Mode off; otherwise it silently does nothing | Yes |
| Other mods | Conflicts with Faction Enhancer: one blacklist slot per type per ship, and Faction Enhancer re-assigns its own on every move | No known conflict (§8) |
| Visibility | The blacklists appear in the player's blacklist menu, unless hidden by overriding UI helpers as Faction Enhancer does, which is fragile with UI mods | Invisible |
| Uninstall | The saved blacklist stays assigned to NPC ships with its last sector list frozen | Clean: the hook disappears with the mod |

**Verdict: keep the filter hook as the only mechanism.** The one real advantage of blacklists is detours around danger. It is worth revisiting only if Phase 2 testing shows refused destinations cost too much trade. In that case it could be added as an opt-in layer for players who already run with Protected UI Mode off, with the filter skipping its route check for ships that hold the blacklist.

Phase 0 includes a cheap probe of NPC-blacklist pathing, so that decision can be made on evidence.

### 5.6 Effects to expect

- Safe-cohort L/XL traders stay inside contiguous safe space, since they get no highway cover. Safe S/M traders keep Argon–Paranid ring trade at the vanilla range of 5.
- Isolated factions stop trading with each other. Wares they cannot make locally may run short. The build failsafe (§6.1) covers station construction, not production chains.
- Fewer civilian losses means less demand for hull parts and ships. That is intended, but watch the shipyards' economies.
- Each faction's safe region needs mineable resources under the 9.0 resource areas. The generator could assert this at build time.
- The vanilla NPC-miner fallback to a hostile sector only picks from the gathering list, which the filter has already cleaned.

## 6. Station building

### 6.1 F1: always-on build-storage trickle (MD only)

**Status in the base game.** Vanilla does *not* trickle wares into NPC builds. The drip code exists only inside one mission, `md/rml_supplybuildstorage.xml:211–219` (`AssistedSupply_IncrementalWareIncrease`), which adds 10 % of each missing ware (minimum 1) every 15 min while that mission is running. F1 is our feature; it reuses that mission's two lines of logic.

**Behaviour (user decision 2026-11-20): always trickle.** Every NPC, non-Xenon, non-Kha'ak build storage that is waiting for resources receives a steady trickle, regardless of the sector's danger. Traders still deliver as usual; the trickle only guarantees an eventual finish. Whether a builder then comes is a separate decision (§6.3), so the economy can *prepare* a build in a dangerous place without risking its traders.

**Sweep.** Every `TrickleInterval` (15 min):
- `find_object class="class.buildstorage" space="player.galaxy" multiple="true"`.
- Skip player, Xenon and Kha'ak owners in the find itself: `<match owner="[...]" negate="true"/>` and `negateownerfilter="true"` both work (probe 4: same 840 of 1,226 build storages as a script filter, none wrongly included).
- Act only when `buildprocessor.iswaitingforresources` is true.

**Rate.** Linear, not vanilla's 10 %-of-remainder, which decays geometrically and leaves a long tail of 1-unit top-ups.
- On first sight, store the need per ware as `$bs.$ATF_Need`, and raise it if the need grows (new modules queued).
- *Probe 6 (2026-11-21):* `neededsequenceresources` is the **remainder**, not the total: adding 10× one ware's need dropped that need to 0. So the stored value is what was missing when first seen, and each tick re-reads the current need for its cap.
- *Probe 6:* `add_cargo` has **no capacity limit** on a build storage (it accepted 10× the need; free space read about 2 billion) and accepts wares the build does not use. Its `result` cannot detect a full storage, so the trickle must cap every add at the current remaining need itself.
- Each tick add `ceil(need / (TrickleDuration / TrickleInterval))` of each missing ware, capped at the current remaining need (`add_cargo` would accept any amount; see probe 6 above).
- `TrickleDuration` is the time the trickle alone would take to complete the build: **4 h** for economy builds. That is under the 5 h expansion timeout and well under the 10/15 h factory timeouts. Read the whole sequence (`neededsequenceresources`), not just one module, because the 10 h completion timeout counts from the first module.

**Defence stations use the same trickle.** Both faction goals that build defence stations go through `md/factionsubgoal_buildstation.xml`:
- **Hold Space** (`factiongoal_hold_space.xml` ~905–975) is the normal path: up to 2 defence stations in each sector the faction holds, including contested ones. It passes `$DesiredEndTime = null`, so the subgoal stays "preparing" with **no deadline** (`factionsubgoal_buildstation.xml:261–262`). The station waits for traders and a CV for as long as it takes, which is exactly what the trickle helps with.
- **Invasion beachhead** (`factiongoal_invade_space.xml` ~1117–1245) only runs during an invasion, and never for expedition forces (`and not $ExpeditionForce`, line 1120). Verified by an independent adversarial review (2026-11-20):
  1. At the start of the beachhead phase the subgoal creates the station in construction state, about 5 km in front of the arrival gate. Its deadline is the end of the phase, at most **10 min** later.
  2. The subgoal counts as "performing" only once a CV is *deployed* at the site (`buildmodule.constructionvessel` is the "Deployed construction vessel", `scriptproperties.xml:1042`). No defence station can be supplied and reached by a CV that fast, so the invasion goal itself almost never sees a finished station.
  3. When the phase ends, the goal switches to "retreat" and puts the subgoal into **standby** (`factiongoal_invade_space.xml:1324–1333`). In standby the deadline check is skipped (`not $InStandby`, `factionsubgoal_buildstation.xml:264`), so the result stays "preparing".
  4. About 10 min later the goal hands off, and the subgoal's Cleanup destroys the station **only if the result is "failed"** (`factionsubgoal_buildstation.xml:470–475`). With "preparing", the station and its build storage **survive as an ordinary NPC build site**, which traders and a CV can still complete later. Once finished, the sector becomes contested and Hold Space takes over.
  5. The exception is a timing race. If the subgoal's own 10–20 s evaluation timer fires after the deadline but before the goal's next check, the goal reads "failed" and the site is destroyed.
  6. **Vanilla typo:** at `factionsubgoal_buildstation.xml:266–271` both branches of the overtime check set `'failed'`. The documented states (line 239) include `'overtime'`, which the else-branch clearly meant. "Overtime" does not trigger a handoff, so fixing it would remove the race. It would not lengthen the invasion phase. **Not fixed by this mod:** vanilla bug fixes are out of scope (user decision 2026-11-20).

**What this means for us.** The ordinary 4 h trickle is exactly what finishes these left-behind sites. Safe-cohort traders avoid hostile sectors, so without it they may sit unbuilt. A leftover unfinished site also blocks the next invasion of that sector from creating a new one (the planned-station check counts unfinished stations), so finishing it matters. No near-instant fill is needed.

Identify defence-station build storages, if ever needed, with `find_station_by_true_owner … planneddefencestation="true"`, as vanilla does. `isdefencestation` is unreliable for these, because non-Xenon defence stations use the `factory` module set (`factiongoal_hold_space.xml`: "non-Xenon races use the 'factory' set").

**Cost.** Wares come from nothing, bounded by the build itself. This is intended as an economy bootstrap and an expansion enabler. Tunables let it be slowed or switched off per type.

### 6.2 F2: builder failsafe (MD only)

**Trigger.** All of these hold:
- a build module of faction F has `iswaitingforconstructionvessel` and no `constructionvessel` for more than `CVWait`;
- the site passes the builder danger test (§6.3);
- F owns **zero** CVs. Count `find_ship_by_true_owner faction=F primarypurpose="purpose.build" class="class.ship_xl"`, plus `find_waiting_job_ship` for CVs already queued for building.

**Action (a real job CV).**
1. Choose F's builder job whose `maxjumps` covers the distance from the spawn sector to the site. Use `get_suitable_job faction=F tags=tag.builder size=class.ship_xl multiple="true"`; the normal builder job has 6 jumps, the focused one 3.
2. `request_job_ship job=$job requester=$safeSector`.
3. `spawn_waiting_job_ship ship=$cv dock=$station` docked at F's own shipyard, wharf or trade station in the safe sector, so it looks freshly built. Fall back to `sector=` with `<safepos>`. Precedent: `md/story_diplomacy_intro.xml:4933–4937`.
4. `activate_waiting_job_ship`. *Probe 3 (2026-11-21):* all three variants (dock only, dock + activate, sector + activate) spawned with `FindBuildTasks` as their order straight away, so it does not appear to be needed. Later samples (does the requested ship time out?) were lost to a probe bug and are being re-run.

The CV then runs its job's FindBuildTasks and answers the build storage's request itself. No shipyard capacity or wares are involved.

**Fallback.** Use the debug pattern in `md/mainmenu.xml:89–104`: `create_ship` with a builder macro and 25 build drones, an AI pilot, a `FindBuildTasks` default order, then `signal_objects 'request construction vessel'`. This ship is not a job ship and never expires.

**Safe spawn sector.** The nearest sector to the site that is owned by F or an ally, is not contested, does not carry `border`, and is not dangerous.

**Guards.**
- At most one spawn per faction per `CVCooldown`.
- Never for the player, Xenon or Kha'ak.
- Optional widening: also fire if no CV has answered for `CVStarve` (e.g. 4 h) even when F has CVs. They may all be stuck far away. Off by default; it goes beyond the user's "zero CVs" rule.

### 6.3 B1: builders wait until the site is defended (hook)

**The test must use local forces, not ownership.** Expansion sites are by definition outside the faction's own space. Invasion defence stations sit in sectors that the enemy owns until the station is built. A builder rule based on ownership, or on the full danger flag (which includes `$xenonowned`), would block every expansion. The builder test therefore uses only the threat part of the danger map:

`site is defended = xenonthreat < MinThreat or defthreat × Ratio ≥ xenonthreat` (§4.1, same values).

- An invasion fleet holding the beachhead passes this test.
- A site the Xenon currently outgun does not.

One `<add>` into the CV's acceptance handler. It is placed after every existing `check_value`, so positional selectors other mods use (Faction Enhancer's `check_value[2]`) are not shifted:

```xml
<add sel="//interrupts/handler[@comment='Requested for build']/conditions/set_value[@name='event.param2.container.tradenpc.$construction_vessel_response'][@exact='true']" pos="before">
  <check_value value="this.isplayerowned or not @global.$ATF_Safety.$Enabled or not @global.$ATF_Danger.{event.param2.sector}.$outgunned"/>
</add>
```

The danger map stores `$outgunned` (the threat-only result) next to `$dangerous`.

- The CV does not answer while the site is outgunned, and the build storage asks again every 1–2 min.
- Either the military wins locally, or the vanilla timeout removes the site. For invasions, the invasion fails, which is the correct outcome when the Xenon outgun the invasion force.
- Handler conditions are not saved mid-way, so this is save-safe.
- A CV already deployed when the sector turns dangerous is not affected; it relies on vanilla flee behaviour. B2 is the insurance against that.

**Optional lever.** Set `ownfactiononly="true"` and a lower `maxjumps` on builder jobs (a jobs.xml param change). That stops CVs crossing Xenon belts to help other factions. It should not be needed once B1 and the filter work.

### 6.4 B2: builder escorts

CVs are XL and never use local highways, so escorting them costs nothing (the no-escort rule in §4.2 only concerns S/M traders and miners).

| Option | How | Ships added | Main risk |
|---|---|---|---|
| **Dedicated builder-guard group (recommended; user proposal 2026-11-20)** | New jobs per faction: one guard leader (L destroyer) with subordinate M/S escorts, using the vanilla subordinate pattern. They idle on patrol in a safe home sector and are assigned by our MD only to CVs building outside safe space (details below) | about 6 per faction (≈ 80–90 galaxy-wide) | Needs in-game checks on giving orders to job ships and restoring them (§11) |
| Commandeer existing military | Borrow F's commandeerable military job ships near the site, give them `Escort` on the CV, release afterwards | none | Competes with vanilla defend and hold goals for the same, already scarce, ships; strips border defence. Must release on every exit path |
| Static subordinates | Mining-fleet pattern on builder jobs | about 2 per CV (+44 for Argon) | Permanent ships |
| Spawned temporary escort | `create_ship`, then `set_object_commander` and `Escort`, removed afterwards (`md/cpu_ship_manager.xml`) | temporary | Ships appear from nowhere and leak if tracking fails |

**Builder-guard group design**
- **Jobs.** Hand-written or generated per faction, e.g. `atf_argon_builderguard_l` plus subordinate jobs `atf_argon_builderguard_m` / `_s`. The subordinate jobs use `startactive="false"`, `<modifiers subordinate="true"/>` and a per-leader `wing` quota, as vanilla fleets do. Leader quota: 1 per faction, more for large factions.
- **Invisible to faction logic.** Every vanilla system that borrows or moves military ships filters on `commandeerable="true"` and/or job tags `[military, factionlogic]`. That covers RedeployJobShips (`factionlogic.xml:1233`), patrol coordination (`factiongoal_patrolcoordinationservice.xml:300–555`), defend area (`factionsubgoal_defendarea.xml:410`), staging and recon. So the guard jobs use `<modifiers commandeerable="false"/>` and category tags `[military]` without `factionlogic`.
- **Recognised by job id.** Our MD identifies guards with `$ship.job` (a string), so no custom tag is needed.
- **Idle.** The leader's job default order is a `Patrol` with `range=class.sector` in a safe home sector (`<location … relation="self" comparison="exact">`). Its subordinates follow it by default.
- **Assign.** When a CV of faction F gets `DeployToStation` (`event_object_order_ready` on a group of F's CVs) for a site that is not F-owned, or is `border` or contested, pick F's nearest idle guard leader. Give it an `Escort` order on the CV (`set_object_commander … assignment="assignment.defence"`); its subordinates follow automatically, so only one ship is ordered.
- **Never used in safe space.** Builds inside F's own non-border sectors get no guard.
- **Release** on `event_build_finished`, on the CV's destruction, or after a timeout: `remove_object_commander`, then `activate_job_ship_orders` to restart the job's own orders (`common.xsd:23532`, "Trigger the orders for this ship's job to start").
- **When busy.** If all of F's guard groups are in use, the CV goes unescorted, still subject to B1.
- **Losses.** Guards are job ships, so the job engine rebuilds them at F's shipyards when wares allow, and leaders restock their own subordinates.
- **Generator note.** `jobs.fs` treats any job tagged `military` as military (`isMilitaryJob`), so the existing L/XL prefer-build rule would also apply to the guard leader. That is harmless, but the generator should know these jobs exist.

With B1 in place, CVs only deploy to sites that are not currently outgunned. Guards are insurance against Xenon arriving mid-build, and they matter most for builds in contested sectors. Ship them after the other steps, and only if CV losses remain high.

### 6.4a How the pieces let a faction expand while protecting its economy

| Who | In a dangerous expansion or defence-station sector |
|---|---|
| Safe-cohort traders and miners (75 %) | Never go there (§5.3) |
| Vanilla-cohort traders (25 %) and commandeered supply freighters | May still deliver, taking the risk as today |
| Trickle (F1) | Supplies the build regardless, completing it in about 4 h on its own |
| CV (B1) | Commits only while local defenders are not outgunned. With B2, its faction's builder-guard group escorts it when the site is outside safe space |
| Hold Space / invasion goals (vanilla) | Unchanged. They decide where to build; our pieces only make the build achievable |

### 6.5 Tougher builders (new, cheap)

Raise the builder jobs' loadout quality from 0.71 (variation 0.5) to 1.0 (variation 0). Better shields and engines buy CVs time to flee.

- This is an id-keyed `jobs.xml` change, which is the mod's existing practice.
- It affects only builder jobs and costs no extra ships.
- It only affects CVs built after the change.

### 6.6 Build-supply exemption

Covered by §4.3. Commandeered supply runs, and ships whose commander is a build storage, bypass the filter. Together with the 25 % vanilla cohort and F1, build sites stay supplied.

## 7. Faction Enhancer (Mysterial): what we learned

**Source.** v5.71 (2026-06-10, compatible with 9.0), downloaded from the official link in the forum thread.
- It ships `.cat/.dat` archives; they were extracted read-only.
- The local reference copy is in a temporary scratchpad that may be cleared: `/private/tmp/claude-501/-Users-franko-dev-X4-modding-X4MLParser/c3e18f99-c9c8-44d3-a085-40f6e97f65a9/scratchpad/fwee_src/x/`.
- **There is no licence.** Re-implement ideas with credit, and ask the author (address in its `content.xml`) before copying any code.

**Xenon avoidance**
- A Lua sector-travel blacklist whose faction list is `xenon` is attached to every non-player trade, mining or build ship from a `move.generic` prepend (`econ_ai/aiscripts/move.generic.xml:3–25`, `econ_ai/ui/npc_blacklist.lua:77–123`).
- Its `lib.find.sectors.inrange.xml` patch keeps blacklisted sectors as destinations, so only travel *through* them is avoided.
- It uses ownership only and depends on Lua.
- Bug: after one hit, its filter skips the blacklist check for the rest of the loop.

**Build help**
- CVs refuse enemy-owned sites unless friendly ships are present.
- Freighters are attached to build storages that have waited more than 3 h.
- A one-off fill of every NPC build storage at 40 h game age.
- Build-drone top-ups for all builders, including the player's.
- Bugs:
  - the sign error `$StartTime - player.age`;
  - an undefined `$OrderShip`;
  - a malformed `libraries/wares.xml`.

**Catch-up.** Production bonuses and supply convoys for factions losing on military threat and production, done with `add_cargo` and `create_ship`.

**Worth reusing**
- Recycle traders that find nothing for 1 h.
- Attach supply freighters to build storages.
- `silent="true"` on selectors that only exist with a DLC.

**To avoid**
- Lua dependence.
- Detecting danger by ownership only.
- Broad cheats that also hit player ships.

**Coexistence.** The two mods' hooks use different anchors. Faction Enhancer's blacklist only acts with Protected UI Mode off, and while it does, its routing and our filter simply stack. Its 40 h fill overlaps harmlessly with F1. Test the combination once.

## 8. Compatibility (single mod)

### 8.1 Patch footprint

The complete set of vanilla changes:

| File | Change | Other known patchers | Collision analysis |
|---|---|---|---|
| `aiscripts/lib.find.sectors.inrange.xml` | 1 `add` before `return[@value='$spaces']` | Faction Enhancer only (anchors inside the blacklist loop) | different node; coexists |
| `aiscripts/order.build.find.task.xml` | 1 `add` before the `set_value … @exact='true'` in the build handler | KUDA AI Tweaks, Vardath Living Factions, Faction Enhancer | KUDA's `add` on the same anchor stacks; the `playeronly` replaces and Faction Enhancer's `check_value[2]` are untouched |
| `libraries/jobs.xml` | id-keyed builder loadout quality (§6.5) | many | same practice as the mod's existing quota edits |

New files only:
- `aiscripts/atf.lib.filter.sectors.xml`
- MD files for the danger map, F1, F2 and B2 (the cohort needs no file: the filter computes it from the seed)
- a generated MD init file with tunables

Never touched: the hot files `order.trade.routine`, `trade.find.free`, `trade.find.commander`, `move.generic`, `order.mining.routine`, all `md/factionlogic*.xml` and `md/job_helper.xml`.

### 8.2 Rules

- Only `add` ops, anchored on structure or `@name`. Never anchor on `@value` text that other mods rewrite, and never use positional indexes.
- All logic lives in files the mod owns.
- Global kill switch `global.$ATF_Safety.$Enabled`, read with `@`, so a missing table means "off". It also gives a debug-console off switch for bug reports.
- Optional dependencies only for load order, if testing shows a need (Faction Enhancer `ws_1668473070`, KUDA `DeadAirAITweaks_kuerteeAttackAITweaks`).
- Diffs stack in load order. A failed selector skips only its own op (probe 5, 2026-11-21: the ops either side of a deliberately bad selector both applied).
- A mod that ships a full copy of `lib.find.sectors.inrange.xml` and loads after this one would silently disable the filter. None is known. If it happens, F1/F2/B1 still work.
- An in-game options menu (SirNukes Simple Menu API or kuertee UI Extensions, both as *optional* dependencies, the KUDA pattern) can be added at any time.

## 9. Implementation steps

The work follows the project architecture: `types.fs` contract, data/logic split, deterministic output.
- Hand-written XML goes in `mod_xml/` (copied by `copy_templates_to_mod`).
- Tunables are generated from `tuning.fs` into one MD init file, so there is a single source of truth.
- The builder-loadout change is a new id-keyed job directive in `dataJobs.fs` / `jobs.fs`.

| Step | Content | Vanilla files patched |
|---|---|---|
| **0. Probes** | Two debug extensions in `probes/` (passive and active), not shipped, that check the open questions in §11 | none |
| **1. Danger map** | Sweep, `$dangerous`/`$outgunned`, version counter, and a debug readout (log or map-overlay text) for tuning | none |
| **2. F1 + F2** | Always-on trickle and builder failsafe | none |
| **3. Filter** | `atf.lib.filter.sectors` (seed-hash cohort, destination check, route check with the ring-triple highway rule, cache, fallbacks) and the hook | `lib.find.sectors.inrange.xml` |
| **4. B1** | CV refuses outgunned sites | `order.build.find.task.xml` |
| **5. Tougher builders** | Loadout quality on builder jobs | `jobs.xml` (id-keyed) |
| **6. B2** | Builder-guard group jobs per faction plus the assign/release MD, only if CV losses remain high | `jobs.xml` (new jobs, added by id) |
| later | Mid-trip restart (§5.4), opt-in blacklist layer (§5.5), static highway table (only if the probes require it), options menu | none |

Steps 1 and 2 already help on their own: builds finish and builders are replaced.

**Verification**
- Extend `verification/simulate.py` to apply AI-script diffs. Check that both selectors resolve against vanilla 9.0, and again with Faction Enhancer's diffs applied first (source in the scratchpad).
- Add `aiscripts.xsd` validation for the new library script, next to the existing `md.xsd` validation.
- Add tests and golden-file lines for the generated tunables and the builder-loadout directive.

**In-game evaluation per step.** Run 10–20 h of game time with the feature on and off, and compare per faction: civilian losses, station completions, trade volume, and CV count.

### 9.1 Task list

Tick items here as they land. Nothing is implemented yet.

**Design**
- [x] Research the job, AI-script and MD levers (§3)
- [x] Choose packaging: one mod, add-only hooks (§8)
- [x] Choose cohort mechanism: seed hash (§4.3)
- [x] Choose builder protection: builder-guard group (§6.4)
- [x] Resolve the invasion-beachhead defence-station question (adversarial review; §6.1)
- [x] Decide on the vanilla `'overtime'` typo fix: not fixed, out of scope (2026-11-20)
- [ ] Answer the design questions in §11

**Step 0: probes** (`probes/`, debug extensions, not shipped; see `probes/README.md`)
- [x] Build the probe extensions, the offline checks and `probes/analyse.py` (2026-11-21)
- [x] First run, passive and active together, about 34 game minutes on a busy save (2026-11-21)
- [x] Fix the two probe bugs that run exposed (sub-cues run during the parent's delay; value-only conditions need `checkinterval`), and add `probes/lint_md.py` to catch both (2026-11-21)
- [x] Second run: new game, all three probe mods, about 34 game minutes (2026-11-21)
- [ ] Passive run on a real After the Fall save, at least 10 game hours, with one save and reload
- [ ] Active run of at least 45 minutes, so probe 8 reaches its release step
- [x] Seed distribution (probe 1): chi-square 99.3 over 97 buckets (5 % critical value 120), 25.8 % vanilla cohort of 2,054 eligible ships
- [x] Seed stability across save, quit and reload (probe 1, 2026-11-21): 11,025 ships matched by id code, job and class; 0 changed seed, so 0 changed cohort. Component ids are renumbered on load, so match ships by id code, never by component id
- [x] Jump-path elements map to sectors: 4,360 elements, 0 unmapped; classes gate, highwayentrygate, highwayexitgate (probe 2b)
- [x] Gate highway chain matches the 24-entry triple table: 24 of 24 (probe 2a, both runs)
- [x] S/M ships ride the ring highway: 414 passages, median 0 s outside the highway, 2.9 % over 10 s; 0 of 295 losses on a highway (probe 2c, probe 11)
- [x] `spawn_waiting_job_ship dock=` works without `activate_waiting_job_ship`; no requested CV expired within 30 minutes, and one deployed at a site after about 30 minutes (probe 3)
- [x] Negated owner list in `find_object` works, both forms (probe 4, both runs)
- [x] Bad selector skips only its own op (probe 5, both runs)
- [x] `add_cargo` is unlimited and `neededsequenceresources` is the remainder; a full fill ended the wait for resources, a CV accepted the site 2 minutes later and deployed within 10 minutes (probe 6)
- [x] NPC blacklist pathing works with Protected UI Mode off (probe 7, both runs)
- [ ] Orders on `commandeerable="false"` job ships: escort held for 30 minutes and the ship stayed with the CV, with no interference from its job; still to see whether `activate_job_ship_orders` restores the job (probe 8)
- [x] Hook traffic and anchor (probe 9) and B1 anchor: both resolve, variables in scope (both runs)
- [ ] Build-storage wait times (probe 10). States recorded; the ware list had a bug (fixed)
- [ ] Baseline economy losses and CV census over 10+ hours (probe 11). Two 34-minute samples recorded
- [ ] Pick `MinThreat` and `Ratio` from the threat-vs-loss table (probe 12). Provisional numbers in §10; decide after the long run
- [x] Xenon stations: no separate term in the danger rule; ownership covers them (user, 2026-11-21; §4.1)
- [ ] Fold the remaining answers back into this document

**Step 1: danger map**
- [ ] Tunables generated from `tuning.fs` into an MD init file
- [ ] Throttled sweep with `$xenonthreat`, `$defthreat`, `$xenonowned`, `$dangerous`, `$outgunned`, hysteresis, version counter
- [ ] Debug readout for tuning

**Step 2: build failsafes**
- [ ] F1: always-on linear trickle for NPC non-Xenon build storages
- [ ] F2: builder spawn when a faction has zero CVs

**Step 3: sector filter**
- [ ] `aiscripts/atf.lib.filter.sectors.xml`: cohort hash, exemptions, destination check, route check with ring triples, cache, fallbacks
- [ ] Ring triple table (24 entries)
- [ ] Hook in `lib.find.sectors.inrange.xml`

**Step 4: builders wait for defended sites**
- [ ] B1 hook in `order.build.find.task.xml`

**Step 5: tougher builders**
- [ ] Builder loadout-quality job directive (`types.fs`, `dataJobs.fs`, `jobs.fs`)

**Step 6: builder guards** (only if CV losses remain high)
- [ ] Guard leader and subordinate jobs per faction
- [ ] Assign/release MD

**Verification**
- [ ] `simulate.py` applies AI-script diffs; selectors resolve on vanilla and on vanilla plus Faction Enhancer
- [ ] `aiscripts.xsd` validation for new scripts
- [ ] Tests and golden-file lines
- [ ] Long-run in-game comparison per step

## 10. Tunables (initial values)

| Name | Default | Meaning |
|---|---|---|
| `MinThreat` | TBD (about one M fighter's threat score). Provisional from 34 min of probe 12 data: in non-Xenon sectors, 10 flagged 26 of 80 sector-hours and caught 46 of 80 losses; 59 (the median Xenon threat) flagged 4 and caught 11. Decide after the long run | Xenon presence below this is ignored |
| `Ratio` | 1.2 | Xenon threat must exceed defender threat × Ratio |
| `ClearTime` | 10 min | hysteresis before a sector becomes safe again |
| `SweepPerTick` | 1 sector | danger-map throttle: sectors scanned per frame |
| `SweepInterval` | 3 min | time between full danger-map passes |
| `CohortModulus` / `VanillaBelow` | 97 / 24 | `abs(seed) % 97 lt 24` → vanilla cohort (≈ 25 %). **Replaced 2026-11-23** by `VerySafeShipPct` 40 / `SafeShipPct` 25 (rest, 35 %, vanilla) on a `% 100` slot rotating over 10 h (`CohortRotationPeriod`); see [v1 spec §4.1](economy-safety-v1-spec.md) |
| `RescanCooldown` | 2 min | only if the optional distress rescan is added (§4.1) |
| `TrickleInterval` | 15 min | F1 sweep for economy builds |
| `TrickleDuration` | 4 h | time for the trickle alone to complete an economy build |
| `GuardGroupsPerFaction` | 1 (2 for large factions) | B2 builder-guard leaders per faction |
| `GuardTimeout` | 3 h | B2 release if the build has not finished |
| `CVWait` | 20 min | F2 trigger delay |
| `CVCooldown` | 2 h | F2 limit per faction |
| `CVStarve` | off (4 h if enabled) | F2 optional widening |
| `BuilderQuality` | 1.0 | §6.5 |
| `GuardMaxJumps` | 6 | B2: farthest idle guard group to send |

## 11. Open questions and Phase 0 probes

**Probes**

| # | Question |
|---|---|
| 1 | Is `abs(seed) % 97` evenly spread over NPC traders and miners (histogram)? Decides seed hash vs stored roll (§4.3) |
| 2 | Does every `get_jump_path` element map cleanly to a `.sector`, and do S/M job ships on a ring passage actually ride the highway? |
| 3 | Does `spawn_waiting_job_ship` with `dock=` work, and is `activate_waiting_job_ship` needed afterwards? |
| 4 | Does a negated owner list in `find_object` work? |
| 5 | Does a deliberately bad selector skip only its own op? |
| 6 | Does `add_cargo` respect build-storage capacity (check its `result`)? |
| 7 | With Protected UI Mode off, does an NPC ship holding a sector-travel blacklist route around a blocked sector, or straight through it? This settles §5.5. |
| 8 | Can MD give a non-commandeered, `commandeerable="false"` job ship an `Escort` order and a commander, and does `activate_job_ship_orders` cleanly restore its job orders afterwards? Does the job engine ever re-assert job orders on its own mid-escort? (B2) |
| 9 | What does `lib.find.sectors.inrange` offer NPC traders and miners today (candidates, Xenon-owned, enemy-owned), and do the hook anchor and its variables work? (§5.3) |
| B1 | Does the B1 anchor resolve, how often do CVs reach it, and is `event.param2.sector` usable? (§6.3) |
| 10 | Is `neededsequenceresources` the total or the remainder as wares arrive, and how long do NPC builds really wait for wares and CVs? (§6.1) |
| 11 | Where and by whom are NPC traders, miners and builders destroyed today, and how often does a faction have zero CVs? (baseline; §6.2) |
| 12 | Per-sector Xenon vs defender threat over time, scored against P11 losses, to choose `MinThreat` and `Ratio`; and the cost of a throttled sweep (§4.1) |

All probes are built (`probes/`, 2026-11-21). Run instructions and how to read each answer: `probes/README.md`.

**First run (2026-11-21, about 34 game minutes, busy save).**
- **2:** 323 gates, 24 with an exit highway, forming exactly the 24 expected ring triples. S/M job ships on ring triples spent a median 0 s outside the highway (127 passages); L/XL ships and S/M ships on other passages were exposed for minutes.
- **3:** every spawn variant produced a CV with `FindBuildTasks` at once.
- **4, 5:** both work as hoped (§6.1, §8.2).
- **6:** `add_cargo` is unlimited and `neededsequenceresources` is the remainder (§6.1).
- **7:** NPC blacklists route and fly around the blocked sector (§5.5).
- **8:** `Escort` plus `set_object_commander` took effect at once on a `commandeerable="false"` police frigate (its 7 subordinates followed) and on an ordinary destroyer.
- **9:** 6,558 hook calls; 4,679 (71 %) from Xenon miners and about a quarter of all calls from player ships, so the filter must exit early for both. For every non-Xenon faction, 50–72 % of the candidate sectors offered were Xenon-owned. Station miners are `iscommandeered` (§4.3).
- **B1:** the anchor resolves and `event.param2.sector` is usable. The CV owner is not always the site owner (an Argon CV accepted a Pioneers site, a Ministry CV a Paranid one).
- **11:** 52 economy ships lost in 34 minutes: 41 in Xenon or Kha'ak sectors, 46 killed by Xenon, none on a local highway, all in low-attention (out-of-sector) combat. Cohort split of the trader/miner losses 12 / 39, close to the expected 25 / 75. Factions with trade or mining ships but no CV: buccaneers, hatikvah, scaleplate, loanshark.
- **1, 10, 12** and the later samples of 3, 6 and 8 recorded nothing, because of two probe bugs (now fixed).

**Second run (2026-11-21, new game, about 34 game minutes, all three probe mods).**
- **1:** `abs(seed) % 97` is uniform (chi-square 99.3, df 96). Per-faction shares range widely only for factions with few ships (Hatikvah 0 of 4). The seed hash stays. *(Replaced 2026-11-23 by percent slots, see §10 and [v1 spec §4.1](economy-safety-v1-spec.md).)*
- **2b:** every path element maps to a sector. 130 of 590 paths cross more sectors than `gatedistance + 1` (superhighways); `uselocalhighways` changed the route for 6 of 295 pairs.
- **3:** no requested CV expired in 30 minutes; one deployed at a site.
- **6:** after the full fill the build stopped waiting for resources and requested a CV. A Free Families CV accepted the Split site 2 minutes later and deployed within 10 minutes.
- **8:** a `commandeerable="false"` Free Families ship kept its `Escort` order for 30 minutes and closed from 45,000 km to within about 5 km of the CV. The release step came after the run ended.
- **9:** Xenon miners were 43 % of calls and player ships almost none (new game). Station-assigned ships again showed `iscommandeered=1` (1,014 calls). For a median caller, half the candidate sectors were Xenon-owned.
- **10:** of 1,083 build storages, 9 were waiting for resources, 2 for a CV and 20 building at the last snapshot.
- **11:** 295 combat losses in 34 minutes (26 recycled ships left out). 241 in Xenon-owned sectors; killers: Xenon stations 153, Xenon S 69, M 49, XL 22. 110 of the 124 losses in ring sectors were in Xenon-owned ring sectors, in normal zones. None on a highway. Cohort split 78 / 217 (26 %). The job column was still empty (keyed by the destroyed component; now keyed by `idcode`).
- **12:** see §4.1 and §10.

**Design questions for the user**
1. Should the 25 % vanilla cohort still avoid *Xenon-owned* destinations, or be fully vanilla? Currently fully vanilla.
2. Should Middleman and Salvage ships join the cohort logic? Currently excluded.
3. Do pirate-flavoured economies (scaleplate, loanshark, scavenger) count as protected NPC factions? Currently yes for F1/F2.

## 12. Sources

**Game files:** see the inline references.

**Research reports (subagents, 2026-11-16/17):**
- jobs.xml
- AI trade and mining scripts
- build pipeline
- highways
- mining fleets
- MD failsafes
- the 75/25 split in the generator
- mod conflicts
- Faction Enhancer source

**External**
- Egosoft forum:
  - Xenon blacklist save-edit thread (p=5190600)
  - DeadAir mods (p=5133442)
  - Faction Enhancer thread (t=413122 / p=4836247)
  - load order (p=5059504, p=5179159)
- GitHub repositories:
  - kuertee/x4-mod-da-ku-ai-tweaks
  - DeadAirRT/deadair_eco
  - DeadAirRT/deadair_scripts
  - DeadAirRT/TaterTrader
  - Vectorial1024/v1024_logistics_guidance
  - runekn/x4-reactive-docking
  - Vardath (Living Factions and Builders)
