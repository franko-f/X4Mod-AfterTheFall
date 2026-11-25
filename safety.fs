/// <summary>
/// Economy safety v1 (docs/economy-safety-v1-spec.md): the generator's share.
///
/// Decides the three generated safety artefacts:
///   - the contents of md/atf_safety_init.xml (tunables, the highway ring triples, the
///     builder-guard job table and the F2 CV job lists that the core MD scripts read from
///     global.$ATF_Safety),
///   - builder loadout quality (spec section 8): every builder job of a non-excluded
///     faction is fitted at full quality,
///   - the builder-guard squad jobs (spec section 7), one squad per faction that has
///     builder jobs, with ship selections taken from the faction's own vanilla military
///     jobs and verified against the ShipDB. Every behavioural choice of a guard job
///     (orders, quota, location, modifiers, tags) is made here; the writer only renders.
///
/// Pure logic: works on the Job / ShipDbEntry records from the data layer and returns
/// directives; the data layer renders them (X4.Data.JobData, X4.Data.Safety).
/// </summary>
module X4.Safety

open X4.Types
open X4.Data
open X4.Utilities

module Tune = X4.Tuning.EconomySafety

// ---------------------------------------------------------------------------
// Shared rules
// ---------------------------------------------------------------------------

/// Factions the safety systems never help (player, Xenon, Kha'ak, pirates).
let isExcluded (faction: string) = List.contains faction Tune.ExcludedFactions

let private categoryTags (job: Job) =
    job.Category |> Option.map (fun category -> parseStringList category.Tags) |> Option.defaultValue []

let private categoryFaction (job: Job) = job.Category |> Option.map (fun category -> category.Faction)

let private categorySize (job: Job) = job.Category |> Option.bind (fun category -> category.Size)

/// A builder (construction vessel) job: its category tags contain 'builder'.
let isBuilderJob (job: Job) = categoryTags job |> List.contains "builder"

let private isMilitary (job: Job) = categoryTags job |> List.contains "military"

// ---------------------------------------------------------------------------
// Builder quality (spec section 8)
// ---------------------------------------------------------------------------

/// Full-quality loadouts for every builder job of a non-excluded faction (the pirate
/// scavenger CV stays vanilla). Every vanilla builder job carries a loadout quality;
/// one that doesn't would make the replace selector miss, so fail loudly instead.
let builderQualityDirectives (jobs: Job list) : JobDirective list = [
    for job in jobs do
        match categoryFaction job with
        | Some faction when isBuilderJob job && not (isExcluded faction) ->
            if not job.HasLoadoutQuality then
                failwith $"builder job {job.Id} has no <ship><loadout><quality> to replace"

            yield SetLoadoutQuality(job.Id, Tune.BuilderLoadoutQuality, 0.0)
        | _ -> ()
]

// ---------------------------------------------------------------------------
// Ship selection: what a job <select> resolves to in the ShipDB
// ---------------------------------------------------------------------------

/// The ShipDB entries a select can build: faction in the entry's list, every select
/// tag among the entry's tags, and matching size (when the select gives one).
let selectMatches (shipDb: ShipDbEntry list) (select: ShipSelect) =
    let factions = parseStringList select.Faction
    let tags = select.Tags |> Option.map parseStringList |> Option.defaultValue []

    shipDb
    |> List.filter (fun entry ->
        factions |> List.exists (fun faction -> List.contains faction entry.Factions)
        && tags |> List.forall (fun tag -> List.contains tag entry.Tags)
        && (select.Size.IsNone || select.Size = entry.Size))

// Two selects asking for the same thing (tag order and spacing ignored).
let private sameSelect (a: ShipSelect) (b: ShipSelect) =
    let set (value: string option) = value |> Option.map parseStringList |> Option.defaultValue [] |> Set.ofList
    Set.ofList (parseStringList a.Faction) = Set.ofList (parseStringList b.Faction)
    && set a.Tags = set b.Tags
    && a.Size = b.Size

// ---------------------------------------------------------------------------
// Builder guards (spec section 7)
// ---------------------------------------------------------------------------

let private roleSuffix role =
    match role with
    | GuardLead -> "lead"
    | GuardL2 -> "l2"
    | GuardMedium -> "m"
    | GuardSmall -> "s"

/// The fixed job id of a faction's guard role: atf_<faction>_guard_<lead|l2|m|s>.
let guardJobId (faction: string) (role: GuardRole) = $"atf_{faction}_guard_{roleSuffix role}"

// What every role asks for: the category size and the select tags, in preference order.
// M asks for any medium military ship so the engine mixes frigates, corvettes and gunboats.
// S asks for any fighter, else heavy, else light fighters: the first whose ship groups hold
// no scout (Boron's fighter selection group draws scouts too, so Boron gets heavy fighters).
let private roleSelects role =
    match role with
    | GuardLead
    | GuardL2 -> "ship_l", [ "[military, destroyer]" ]
    | GuardMedium -> "ship_m", [ "[military, medium]" ]
    | GuardSmall -> "ship_s", [ "[military, fighter]"; "[military, fighter, heavy]"; "[military, fighter, light]" ]

/// The ship macros a select can build: the shipgroup macros of every ShipDB match.
let selectMacros shipDb (groupMacros: Map<string, string list>) (select: ShipSelect) =
    selectMatches shipDb select
    |> List.collect (fun entry ->
        entry.Group |> Option.bind (fun group -> Map.tryFind group groupMacros) |> Option.defaultValue [])
    |> List.distinct

let isScoutMacro (macro: string) = macro.Contains "_scout_"

// A select a role can use: it builds something, and an S wing never builds scouts.
let private fitsRole shipDb groupMacros role (select: ShipSelect) =
    not (List.isEmpty (selectMatches shipDb select))
    && (role <> GuardSmall || not (selectMacros shipDb groupMacros select |> List.exists isScoutMacro))

/// The factions that get a builder-guard squad: every faction with vanilla builder
/// jobs that is not excluded and exists in factions.xml, in job load order. The job
/// list covers the base game and the DLCs that make up the normal galaxy; the
/// Timelines scenario jobs (kaori's CV) are not part of it.
let guardFactions (jobs: Job list) (factionIds: Set<string>) =
    jobs
    |> List.filter isBuilderJob
    |> List.choose categoryFaction
    |> List.distinct
    |> List.filter (fun faction -> not (isExcluded faction) && Set.contains faction factionIds)

// The faction's own vanilla military jobs of a ship size (builders aside), in load order.
let private vanillaMilitaryJobs (jobs: Job list) faction size =
    jobs
    |> List.filter (fun job ->
        categoryFaction job = Some faction
        && isMilitary job
        && not (isBuilderJob job)
        && categorySize job = Some size)

// The select a role uses, or None when nothing the faction could build fits:
//   1. the first of the role's selects for the faction that fits the role;
//   2. otherwise the select the faction's own vanilla military jobs of that size use
//      most often (among those that fit the role).
// The second element says how it was chosen, for the generation log.
let private resolveDefaultSelect shipDb groupMacros (jobs: Job list) faction role =
    let size, tagChoices = roleSelects role
    let fits = fitsRole shipDb groupMacros role

    tagChoices
    |> List.map (fun tags -> { Faction = faction; Tags = Some tags; Size = Some size })
    |> List.tryFind fits
    |> Option.map (fun select -> select, "default")
    |> Option.orElseWith (fun () ->
        vanillaMilitaryJobs jobs faction size
        |> List.choose (fun job -> job.ShipSelect)
        |> List.filter fits
        |> List.countBy (fun select -> select.Faction, select.Tags, select.Size)
        |> List.sortByDescending snd // stable: ties keep load order
        |> List.tryHead
        |> Option.map (fun ((selectFaction, selectTags, selectSize), _) ->
            { Faction = selectFaction; Tags = selectTags; Size = selectSize },
            "FALLBACK to the faction's vanilla military select"))

// A role pinned to one ship macro (Tuning GuardL2Macros, e.g. the Boron Guppy): the
// first of the faction's vanilla ship-size selects (then the role defaults) whose every
// ShipDB match draws from shipgroups containing only that macro. Selecting by ShipDB
// tags, as vanilla does, keeps the entry's pilot, crew and drops.
let private resolvePinnedSelect shipDb (groupMacros: Map<string, string list>) (jobs: Job list) faction role macro =
    let size, tagChoices = roleSelects role

    let onlyThisMacro (entry: ShipDbEntry) =
        match entry.Group |> Option.bind (fun group -> Map.tryFind group groupMacros) with
        | Some macros -> not (List.isEmpty macros) && macros |> List.forall (fun m -> m = macro)
        | None -> false

    let candidates =
        (vanillaMilitaryJobs jobs faction size |> List.choose (fun job -> job.ShipSelect))
        @ (tagChoices |> List.map (fun tags -> { Faction = faction; Tags = Some tags; Size = Some size }))

    candidates
    |> List.tryFind (fun select ->
        let matches = selectMatches shipDb select
        not (List.isEmpty matches) && List.forall onlyThisMacro matches)
    |> Option.map (fun select -> select, $"pinned to {macro}")

// Generic job name texts (page 20204) for a role no same-select vanilla job names:
// 3301 "Patrol Destroyer"; 2901 "Fighter Squadron", which vanilla's M and S escort jobs use.
let private genericRoleName role =
    match role with
    | GuardLead
    | GuardL2 -> "{20204,3301}"
    | GuardMedium
    | GuardSmall -> "{20204,2901}"

// The job name text of a guard role: from the faction's vanilla military job of that size
// that uses the same select, else the generic role text.
let private roleName (jobs: Job list) faction role size (select: ShipSelect) =
    vanillaMilitaryJobs jobs faction size
    |> List.tryFind (fun job -> job.Name.IsSome && job.ShipSelect |> Option.exists (sameSelect select))
    |> Option.bind (fun job -> job.Name)
    |> Option.defaultValue (genericRoleName role)

// The default order of each role, copied from vanilla: the leader patrols like
// argon_destroyer_patrol_l_sector_phase2 (range one sector); the escorts use the
// formations of argon_destroyer_escort_l (L), argon_frigate_escort_m (M) and
// argon_fighter_escort_s (S).
let private roleOrder role : JobOrder =
    let escort formation extra = {
        Order = "Escort"
        Params = [ "formation", formation ] @ extra @ [ "overrideformationskill", "true" ]
    }

    match role with
    | GuardLead -> { Order = "Patrol"; Params = [ "range", "class.sector" ] }
    | GuardL2 -> escort "formationshape.invvshape" []
    | GuardMedium -> escort "formationshape.dartvertical" [ "formationparam", "2500m" ]
    | GuardSmall -> escort "formationshape.pointguard" []

let private quota galaxy maxgalaxy wing : JobQuota = {
    Galaxy = galaxy
    Maxgalaxy = maxgalaxy
    Cluster = None
    Sector = None
    Wing = wing
}

/// The four guard jobs of one faction, or an explanation of why the faction gets none
/// (a role nothing in the ShipDB can fill).
///   - lead: active with quota galaxy 0 / maxgalaxy 1, vanilla's pattern for MD-requested
///     jobs (argon_staticdefense_engineer_m): the engine never builds it, request_job_ship
///     accepts it. Patrols the faction's own space (location relation self, as the vanilla
///     sector patrols). Not commandeerable; [military] only, so no factionlogic use.
///   - escorts: inactive subordinate wings, built at shipyards so losses are reinforced.
let guardSquad shipDb groupMacros (jobs: Job list) (faction: string) : Result<GuardJob list, string> =
    let roles = [ GuardLead; GuardL2; GuardMedium; GuardSmall ]

    let resolve role =
        match role, Map.tryFind faction Tune.GuardL2Macros with
        | GuardL2, Some macro -> resolvePinnedSelect shipDb groupMacros jobs faction role macro
        | _ -> resolveDefaultSelect shipDb groupMacros jobs faction role

    let resolved = roles |> List.map (fun role -> role, resolve role)

    match resolved |> List.filter (fun (_, selection) -> selection.IsNone) with
    | (missing, _) :: _ -> Error $"no ShipDB ship for role {roleSuffix missing}"
    | [] ->
        Ok [
            for role, selection in resolved do
                let select, how = Option.get selection
                let size, _ = roleSelects role
                let isLead = role = GuardLead

                printfn
                    "  GUARD JOB %-28s select faction=%s tags=%s size=%s (%s; ShipDB: %s)"
                    (guardJobId faction role)
                    select.Faction
                    (Option.defaultValue "-" select.Tags)
                    (Option.defaultValue "-" select.Size)
                    how
                    (selectMatches shipDb select |> List.map (fun entry -> entry.Id) |> String.concat ", ")

                yield {
                    Id = guardJobId faction role
                    Name = roleName jobs faction role size select
                    Faction = faction
                    Role = role
                    Startactive = isLead
                    Order = roleOrder role
                    Tags = "[military]"
                    Size = size
                    // one squad per faction: the core MD (atf_builders.xml) assumes it
                    Quota =
                        match role with
                        | GuardLead -> quota (Some 0) (Some 1) None
                        | GuardL2 -> quota None None (Some Tune.GuardL2Count)
                        | GuardMedium -> quota None None (Some Tune.GuardMediumWing)
                        | GuardSmall -> quota None None (Some Tune.GuardSmallWing)
                    Location = {
                        Class = "galaxy"
                        Macro = Some "xu_ep2_universe_macro"
                        Faction = if isLead then Some faction else None
                        Relation = if isLead then Some "self" else None
                        Comparison = if isLead then Some "exact" else None
                    }
                    BuildAtShipyard = true
                    Subordinate = not isLead
                    Commandeerable = false
                    Select = select
                    LoadoutQuality = Tune.GuardLoadoutQuality
                    Subordinates =
                        if isLead then
                            [ GuardL2; GuardMedium; GuardSmall ] |> List.map (guardJobId faction)
                        else
                            []
                }
        ]

/// Every faction's guard squad, skipping (and reporting) factions that cannot field one.
let guardSquads shipDb groupMacros (jobs: Job list) (factionIds: Set<string>) =
    guardFactions jobs factionIds
    |> List.choose (fun faction ->
        match guardSquad shipDb groupMacros jobs faction with
        | Ok squad -> Some(faction, squad)
        | Error reason ->
            printfn "  WARNING: no builder guards for %s: %s" faction reason
            None)

// ---------------------------------------------------------------------------
// The init MD (spec section 2)
// ---------------------------------------------------------------------------

/// The ring triples of a closed ring: every sector with its previous and next sector.
let ringTriples (ring: string list) : RingTriple list =
    let sectors = List.toArray ring
    let count = sectors.Length

    [
        for index in 0 .. count - 1 ->
            {
                Sector = sectors.[index]
                Previous = sectors.[(index + count - 1) % count]
                Next = sectors.[(index + 1) % count]
            }
    ]

/// The tunables copied into global.$ATF_Safety on every start and load ($Enabled is
/// not among them: the init MD sets it only when missing).
let tunables: SafetyTunable list = [
    { Key = "SweepInterval"; Value = SafetyTime Tune.SweepInterval }
    { Key = "ClearScans"; Value = SafetyInt Tune.ClearScans }
    { Key = "Ratio"; Value = SafetyFloat Tune.Ratio }
    { Key = "MinThreat"; Value = SafetyIntList Tune.MinThreat }
    { Key = "VerySafeShipPct"; Value = SafetyInt Tune.VerySafeShipPct }
    { Key = "SafeShipPct"; Value = SafetyInt Tune.SafeShipPct }
    { Key = "CohortRotationPeriod"; Value = SafetyTime Tune.CohortRotationPeriod }
    { Key = "TrickleInterval"; Value = SafetyTime Tune.TrickleInterval }
    { Key = "TrickleStartOutside"; Value = SafetyTime Tune.TrickleStartOutside }
    { Key = "TrickleStartInside"; Value = SafetyTime Tune.TrickleStartInside }
    { Key = "TrickleFinishByOutside"; Value = SafetyTime Tune.TrickleFinishByOutside }
    { Key = "TrickleFinishByInside"; Value = SafetyTime Tune.TrickleFinishByInside }
    { Key = "TrickleLateTicks"; Value = SafetyInt Tune.TrickleLateTicks }
    { Key = "CVCheckInterval"; Value = SafetyTime Tune.CVCheckInterval }
    { Key = "CVCooldown"; Value = SafetyTime Tune.CVCooldown }
    { Key = "CVSiteFailLimit"; Value = SafetyInt Tune.CVSiteFailLimit }
    { Key = "CVSiteBlockBase"; Value = SafetyTime Tune.CVSiteBlockBase }
    { Key = "CVSiteBlockMax"; Value = SafetyTime Tune.CVSiteBlockMax }
    { Key = "CVSiteFailForget"; Value = SafetyTime Tune.CVSiteFailForget }
    { Key = "GuardCheckInterval"; Value = SafetyTime Tune.GuardCheckInterval }
    { Key = "GuardRespawnCooldown"; Value = SafetyTime Tune.GuardRespawnCooldown }
    { Key = "GuardResupplyInterval"; Value = SafetyTime Tune.GuardResupplyInterval }
    { Key = "GuardMediumWing"; Value = SafetyInt Tune.GuardMediumWing }
    { Key = "GuardSmallWing"; Value = SafetyInt Tune.GuardSmallWing }
    { Key = "ExcludedFactions"; Value = SafetyFactionList Tune.ExcludedFactions }
]

/// A faction's NPC builder jobs for the F2 failsafe ($CVJobs): its builder jobs except the
/// player-only ones, non-focused before focused (each group in load order).
let cvJobs (jobs: Job list) (faction: string) =
    let npcJobs =
        jobs
        |> List.filter (fun job ->
            isBuilderJob job && categoryFaction job = Some faction && not (job.Id.EndsWith "_playeronly"))
        |> List.map (fun job -> job.Id)
        |> List.distinct

    let focused, plain = npcJobs |> List.partition (fun id -> id.EndsWith "_focused")
    plain @ focused

/// $CVJobs for every non-excluded faction with builder jobs.
let factionCVJobs (jobs: Job list) (factionIds: Set<string>) : FactionCVJobs list =
    guardFactions jobs factionIds
    |> List.map (fun faction -> { Faction = faction; Jobs = cvJobs jobs faction })
    |> List.filter (fun entry -> not (List.isEmpty entry.Jobs))

let private squadJobs (faction: string, _: GuardJob list) : GuardSquadJobs = {
    Faction = faction
    Lead = guardJobId faction GuardLead
    L2 = guardJobId faction GuardL2
    Medium = guardJobId faction GuardMedium
    Small = guardJobId faction GuardSmall
}

// ---------------------------------------------------------------------------
// Entry points
// ---------------------------------------------------------------------------

// Computed once: both the jobs file and the init MD need the squads.
let private allGuardSquads =
    lazy
        (printfn "ECONOMY SAFETY: builder-guard squads"
         guardSquads allShipDbEntries shipGroupMacros allJobs allFactionIds)

/// The safety additions to libraries/jobs.xml: builder quality, then the guard jobs.
let jobDirectives () : JobDirective list =
    builderQualityDirectives allJobs
    @ (allGuardSquads.Force() |> List.collect (fun (_, squad) -> squad |> List.map AddGuardJob))

/// What md/atf_safety_init.xml writes, from the real game data.
let safetyInitDirective () : SafetyInitDirective =
    // Every ring macro must name a real sector, or the ring would silently lose a link.
    for sector in Tune.RingSectors do
        if (X4.Data.Universe.findClusterFromSector sector).IsNone then
            failwith $"economy safety ring sector {sector} is not a known sector"

    {
        Tunables = tunables
        RingTriples = ringTriples Tune.RingSectors
        GuardSquads = allGuardSquads.Force() |> List.map squadJobs
        CVJobs = factionCVJobs allJobs allFactionIds
    }

/// Write md/atf_safety_init.xml.
let generate_safety_init_file (filename: string) =
    safetyInitDirective () |> X4.Data.Safety.writeSafetyInitMD filename
