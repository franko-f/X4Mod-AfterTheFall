/// <summary>
/// The central home for all the hand tuned balance values in the mod.
///
/// Everything here shifts the game's balance away from vanilla: how much of each
/// faction's economy survives, how large the Xenon fleets are, what resources the
/// relocated factions receive, and how much salvage is scattered around the galaxy.
/// Tweak here, regenerate the mod, and every module picks up the new values.
///
/// Grouped by type: Economy (god.xml product quotas), Jobs (fleet sizes),
/// Resources (mining fields and resource areas), GateDefence (bastion stations),
/// and AbandonedShips (claimable wrecks and battlefields).
/// </summary>
module X4.Tuning


// ===== FACTION ECONOMY =====
// Scaling of the god.xml 'product' quotas that determine how many production
// factories each faction gets at game start.
module Economy =
    // only about a fifth of each faction's production factories will be left
    let ProductionRatio = 0.20

    // Xenon get 3 times as many solar factories as vanilla. So can, in theory, build much faster than before
    let XenonProductionRatio = 3

    // Every faction keeps at least this many dynamic factories per product, even after
    // the X4 9.0 prefab factory offset is subtracted (see X4.God.processProduct).
    let MinimumProductQuota = 1


// ===== JOBS (FLEET SIZES) =====
// Multipliers applied to the vanilla job quotas in jobs.xml.
module Jobs =
    // Xenon quota multipliers by ship class.
    let XenonMilitaryXLMultiplier = 2.5 // battleships and carriers
    let XenonMilitaryLMultiplier = 2.8 // destroyers: Added to Xenon in 9.0
    let XenonMilitarySMMultiplier = 3.8 // S and M military ships
    let XenonCivilianMultiplier = 4.6   // s & m civilian ships - High number cranks up the Xenon economy. We want them printing ships.

    // Reduce the number of pirates, as they're much more dangerous to the weakened economies.
    let PirateMilitaryMultiplier = 0.4


// ===== RESOURCES (MINING FIELDS) =====
// What mining resources the relocated factions get in their new home sectors.
// Each abstract resource name ("minerals", "ice", ...) grants BOTH a visual field
// region (resourceMap) and, since X4 9.0, the per-sector resource areas that fill
// it with minable yield (resourceAreaMap). The two maps must agree on wares.
module Resources =
    // Version stamped into the run-once resource retrofit flag (md.$AfterFallMod_DLCResourceRetrofit_v...).
    // Keep it at the release whose grants existing saves already received: a new flag
    // re-runs the full retrofit and duplicates resource areas. Change only together
    // with a delta-only retrofit (see dataRegions.fs writeResourceRetrofitMD).
    let RetrofitFlagVersion = "305"
    // lookup map to the region definitions from the XML that we will use to place extra resources
    // for factions now in sectors without resources.
    // As of X4 9.0 these regions provide only the VISUAL asteroid/gas fields; the minable
    // yields inside them come from the per-sector resource areas in resourceAreaMap below.
    let resourceMap = Map [
        "minerals", "atf_asteroid_field_high";     // ore, silicon and a little bit of nvidium
        "ice",      "atf_ice_field_high";          // ice
        "scrap",    "atf_wreckfield_xenon_battle"; // scrap
        "hydrogen", "atf_hydrogen_highyield_field";
        "helium",   "atf_helium_highyield_field";
        "methane",  "atf_methane_highyield_field"
    ]

    // One kind of 9.0 'resource area' to add to a sector: composed into a mapdefaults
    // ref of the form sphere_{size}_{ware}_{yieldTier}_{speed}, validated against the
    // vocabulary in libraries/regionyields.xml (see X4.Data.makeResourceAreaRef).
    type ResourceArea = {
        size: string      // tiny / small / medium / large / huge
        ware: string      // ore, silicon, ice, nividium, hydrogen, helium, methane, rawscrap, rawkhaakscrap
        yieldTier: string // verylow / low / medium / high / veryhigh ('yield' is an F# keyword)
        speed: string     // gather speed: veryslow / slow / average / fast / veryfast
        amount: int       // how many areas of this kind the sector gets
    }

    // X4 9.0: the minable resources each abstract resource name grants to a sector.
    // The mix (a few large, rich, slow areas plus smaller average ones) mirrors what
    // vanilla 9.0 gives resource-rich sectors, sized to keep rough parity with the old
    // high-yield atf_* region definitions.
    // INVARIANT: the wares listed for a resource here must be covered by the visual
    // fields of the region resourceMap assigns for the same name - regions without
    // matching resource areas give empty asteroids, and resource areas without a
    // matching region field have nothing to materialise in.
    let resourceAreaMap: Map<string, ResourceArea list> = Map [
        "minerals", [
            { size = "large"; ware = "ore";      yieldTier = "high";   speed = "slow";    amount = 3 }
            { size = "small"; ware = "ore";      yieldTier = "medium"; speed = "average"; amount = 4 }
            { size = "large"; ware = "silicon";  yieldTier = "high";   speed = "slow";    amount = 2 }
            { size = "small"; ware = "silicon";  yieldTier = "medium"; speed = "average"; amount = 3 }
            { size = "small"; ware = "nividium"; yieldTier = "medium"; speed = "average"; amount = 1 }
        ]
        "ice", [
            { size = "large"; ware = "ice";      yieldTier = "high";   speed = "slow";    amount = 3 }
            { size = "small"; ware = "ice";      yieldTier = "medium"; speed = "average"; amount = 3 }
        ]
        "scrap", [
            // the old wreckfield gave rawscrap at medhigh yield plus a little hydrogen
            { size = "medium"; ware = "rawscrap"; yieldTier = "high";   speed = "slow";    amount = 3 }
            { size = "small";  ware = "hydrogen"; yieldTier = "medium"; speed = "average"; amount = 2 }
        ]
        "hydrogen", [
            { size = "large";  ware = "hydrogen"; yieldTier = "high";   speed = "slow";    amount = 3 }
            { size = "medium"; ware = "hydrogen"; yieldTier = "medium"; speed = "average"; amount = 3 }
        ]
        "helium", [
            { size = "large";  ware = "helium";   yieldTier = "high";   speed = "slow";    amount = 3 }
            { size = "medium"; ware = "helium";   yieldTier = "medium"; speed = "average"; amount = 3 }
        ]
        "methane", [
            { size = "large";  ware = "methane";  yieldTier = "high";   speed = "slow";    amount = 3 }
            { size = "medium"; ware = "methane";  yieldTier = "medium"; speed = "average"; amount = 3 }
        ]
    ]

    // The standard resources that we'll use to populate the sectors. Two halves, one for each system.
    let standardResourcesGases = [ "hydrogen"; "helium"; "methane" ]
    let standardResourcesOres = [ "minerals"; "minerals"; "ice"; "scrap" ] // 2x minerals to make it more common

    // How far from the sector centre a generated visual mining field may be placed, in metres.
    let FieldPlacementOffsetXZ = 80000
    let FieldPlacementOffsetY = 5000


// ===== GATE DEFENCE STATIONS =====
// The ring of bastion stations placed around each unsafe gate.
module GateDefence =
    let StationsPerGate = 6
    // Distance from the gate in metres. Give them almost overlapping fields of fire for long range plasma.
    let StationDistance = 15000

    // Bastions used to be plain copies of each faction's standard defence station, but
    // 9.0's more dangerous Xenon capital ships were pummelling them. Each bastion is now
    // this many copies of the faction's defence station stacked into a single
    // construction plan (2 = twice the modules: twice the turrets, shields and hull).
    let BastionStrengthMultiplier = 2
    // Vertical clearance in metres between the physical hulls of stacked copies. The
    // lift applied to each copy is the plan's physical vertical span (module anchor
    // positions extended by each module's body, measured from its hull hardpoint
    // geometry) plus this value, so plans of any height get the same daylight between
    // decks. The hardpoint-derived extents are a lower bound on the real meshes, so
    // keep this generous.
    let BastionCopyClearance = 700.0

    // Minimum equipment fill level (0..1) for a bastion's <loadout><level> (see god.fs
    // bastionLoadoutLevel). A cloned defence entry with no level, or a lower one, is
    // raised to this; higher levels (terran 1.0) are kept. Without a level the game fits
    // only ~47 % of a defence station's turret slots (measured in a 3.0.5 save).
    // 1.0 = fully fitted.
    let BastionLoadoutLevel = 0.8
    // Factions whose defence plan hand-crafts a full loadout per module (spl_defence):
    // their bastions get no level, since a level replaces the plan's own loadout.
    // SPLIT ONLY: the 61 h test run (2026-11-27 analysis) proved the plan loadout is
    // only applied when the station owner is the plan's native faction. Freesplit
    // bastions stayed at the ~47 % no-level generated fit even with the shield grant
    // below, so freesplit now takes the BastionLoadoutLevel path like everyone else
    // (~98 % M / ~74 % L measured at level 0.8).
    let PlanLoadoutFactions = [ "split" ]
    // Initial repair drones written into the stacked bastion plan of each
    // PlanLoadoutFactions faction, as a per-entry <upgrades><ammunition><unit> block
    // (the same way vanilla's ter_supportstation plan carries drones, and the same
    // form the engine writes spawned stations' loadouts back to saves in). A plan
    // loadout carries no units otherwise, and no god <loadout> level applies, so
    // these bastions would spawn with zero repair drones (engineer.ai repairs at
    // repair-drone speed). 12 is in the band other factions' bastions spawn with at
    // level 0.8-1.0 (teladi 9, terran 12, paranid 24). Initial fit on new games
    // only; vanilla never restocks any NPC station's drones, so this is parity, not
    // an ongoing mechanism. Vanilla (non-bastion) defence stations are untouched.
    let PlanLoadoutRepairDrones = 12

    // Equipment ware ownership granted to factions via a wares.xml diff, as
    // (faction, ware id) pairs. The game fills a <loadout> level only with wares the
    // owning faction has in wares.xml, and hatikvah's vanilla list holds a single L
    // combat turret - the pulse laser - so without a grant even a full loadout mounts
    // nothing stronger. Plasma only, deliberately not beam.
    // Freesplit does not own the two Split mk2 station shields; keep the grants so
    // their generated level fill mounts them (confirmed working in the 61 h run).
    let FactionWareGrants = [
        "hatikvah", "turret_arg_l_plasma_01_mk1"
        "freesplit", "shield_spl_m_standard_02_mk2"
        "freesplit", "shield_spl_l_standard_01_mk2"
    ]


// ===== ABANDONED SHIPS =====
// How many claimable wrecks are scattered around the galaxy, and where.
module AbandonedShips =
    // Ships placed in random UNSAFE (mostly Xenon) sectors.
    let UnsafeMilitaryXL = 4
    let UnsafeMilitaryL = 6
    let UnsafeMilitaryM = 6
    let UnsafeMilitaryS = 6
    let UnsafeEconomyXL = 3
    let UnsafeEconomyL = 12
    let UnsafeEconomyM = 8
    let UnsafeEconomyS = 6

    // Battlefields: clusters of military wrecks near a single point in an unsafe sector.
    // Each entry is the number of (XL, L, M, S) ships in one battlefield.
    let Battlefields = [
        1, 3, 2, 2
        0, 3, 3, 0
        0, 1, 3, 4
        0, 0, 3, 6
        0, 0, 6, 3
    ]

    // Ships placed in random SAFE sectors, for an accessible early game salvage start.
    let SafeMilitaryM = 5
    let SafeEconomyM = 6
    let SafeMilitaryS = 6
    let SafeEconomyS = 8
    let SafeEconomyL = 2

    // Random placement ranges within a sector, in KM offset from the sector centre.
    let SectorScatterX = 160
    let SectorScatterY = 10
    let SectorScatterZ = 180

    // Battlefield wrecks are clustered within this many KM of the battlefield's centre point.
    let BattlefieldSpread = 5


// ===== ECONOMY SAFETY (v1) =====
// Keeping NPC traders, miners and builders out of Xenon space (docs/economy-safety-v1-spec.md).
// The generator writes every value here into md/atf_safety_init.xml, which copies them into
// global.$ATF_Safety on every new game AND every load, so a mod update retunes existing saves.
// Times are in seconds (rendered as e.g. 180s in MD).
module EconomySafety =
    // -- danger map (md/atf_danger.xml) --
    // Time between two full danger passes. The sweep scans one sector per frame, so this is a
    // ceiling on how stale a sector's flags can be, not a cost driver.
    let SweepInterval = 180
    // A flagged sector clears only after this many consecutive safe scans (two sweeps in a row),
    // so one lucky scan while a Xenon fleet is jumping through cannot clear it.
    let ClearScans = 2
    // Xenon threat must exceed the defenders' threat by this factor before a sector is flagged:
    // a sector the locals are holding is not dangerous.
    let Ratio = 1.2
    // Minimum Xenon threat before a sector can be flagged, per safety tier (index 1 = tier 1).
    // Tier 1 (the cautious half) flags at about one destroyer, tier 2 only at a sizeable fleet.
    let MinThreat = [ 15; 50 ]

    // -- cohorts: every NPC trader and miner sits in one of 100 slots (a percentage) --
    // slot = (abs(seed) % 100 + offset) % 100. The first VerySafeShipPct slots are 'very safe'
    // (tier 1, MinThreat.[0]), the next SafeShipPct slots 'safe' (tier 2, MinThreat.[1]); every
    // other slot is vanilla: the control group the metrics probe compares against.
    // 40 + 25 = 65 % protected (about two thirds), 35 % vanilla. A sum of 100 or more leaves no
    // vanilla ships.
    let VerySafeShipPct = 40
    let SafeShipPct = 25
    // The offset (the only stored state) advances by 1 slot every CohortRotationPeriod / 100
    // seconds, so ships slowly move through the cohorts instead of keeping one for life (vanilla
    // ships die faster, which would otherwise shrink the control group). Seconds for one full
    // rotation (36000 = 10 h); each tick moves ~1 % of ships, so changes are small and smooth.
    // 0 disables rotation.
    let CohortRotationPeriod = 36000

    // -- F1 build-storage trickle (md/atf_builders.xml) --
    // Time between two trickle ticks.
    let TrickleInterval = 900
    // Build age before the trickle starts (outside / inside own territory). Both 8 h.
    // Vanilla's faction economy removes a requested factory whose construction has not started 15 h
    // after the request (md/factionlogic_economy.xml, request_factory_build_wait_time in
    // libraries/parameters.xml), so the trickle aims to finish well before that and leave time for
    // a construction vessel to arrive.
    let TrickleStartOutside = 28800
    let TrickleStartInside = 28800
    // Build age by which the trickle aims to have delivered everything still missing
    // (outside / inside own territory). Both 12 h; kept separate so they can be tuned apart.
    let TrickleFinishByOutside = 43200
    let TrickleFinishByInside = 43200
    // After its FinishBy (or after the core was last switched on, e.g. an old save or the end of the
    // kill window) the rest is delivered over this many ticks: about 1/N of what is needed per tick.
    let TrickleLateTicks = 8

    // -- F2 construction vessel failsafe --
    // Time between two checks for factions left without any CV.
    let CVCheckInterval = 300
    // Minimum time between two failsafe CV spawns for one faction, so a CV killed on the way does
    // not turn into a CV stream.
    let CVCooldown = 900
    // Unsafe build gate: a build station that has cost this many CVs in a row on the way (deaths
    // while it was the CV's DeployToStation target; a CV deploying there resets the count) stops
    // being offered to CVs.
    let CVSiteFailLimit = 3
    // Block length once the limit is reached, doubling with every further death.
    let CVSiteBlockBase = 1800
    // Longest block.
    let CVSiteBlockMax = 3600
    // A site's death count is forgotten this long after its last death.
    let CVSiteFailForget = 21600

    // -- B2 builder guards --
    // Time between two assign/release/respawn checks.
    let GuardCheckInterval = 120
    // Minimum time between losing a faction's whole squad (lead and L2 dead) and spawning the next.
    let GuardRespawnCooldown = 1800
    // Minimum time between two vanilla 'resupply' signals to one faction's squad leader, when the squad
    // is alive but short of its L2 / M / S wing and not escorting a CV (the leader then flies to a
    // shipyard and has the missing ships built). 0 = off.
    let GuardResupplyInterval = 1800

    // Factions that are never helped and never filtered: the player, the Xenon and Kha'ak, and
    // the pirates (scaleplate, loanshark, scavenger, buccaneers), who prey on the economy we are
    // trying to protect.
    let ExcludedFactions = [ "player"; "xenon"; "khaak"; "scaleplate"; "loanshark"; "scavenger"; "buccaneers" ]

    // The 12-sector local-highway ring, in ring order. The ring is closed: each sector's ring
    // neighbours are the previous and the next entry (wrapping around). An S/M ship riding the
    // highway through a dangerous ring sector, entering and leaving by its two ring neighbours,
    // is considered safe.
    let RingSectors = [
        "cluster_14_sector001_macro"
        "cluster_13_sector001_macro"
        "cluster_12_sector001_macro"
        "cluster_24_sector001_macro"
        "cluster_11_sector001_macro"
        "cluster_22_sector001_macro"
        "cluster_10_sector001_macro"
        "cluster_18_sector001_macro"
        "cluster_09_sector001_macro"
        "cluster_34_sector001_macro"
        "cluster_08_sector001_macro"
        "cluster_29_sector001_macro"
    ]

    // Builder-guard squad, one per faction: the leader (an L destroyer) plus these escorts.
    // Two L ships so the squad survives losing its leader (the core MD spawns a replacement leader).
    let GuardL2Count = 1
    let GuardMediumWing = 4 // mixed M classes: frigates, corvettes, gunboats
    let GuardSmallWing = 12 // fighters, to screen the CV against Xenon S/M swarms
    // Guards and CVs are rare, high-value ships: fit them fully, no random downgrade.
    let GuardLoadoutQuality = 1.0
    let BuilderLoadoutQuality = 1.0
    // The L2 escort of these factions is this specific ship (instead of another destroyer).
    // Boron: the Guppy carrier, whose drones add a second layer of defence.
    let GuardL2Macros = Map [ "boron", "ship_bor_l_carrier_01_a_macro" ]
