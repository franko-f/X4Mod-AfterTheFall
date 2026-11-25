/// Decision-level tests for the pure logic layer. These construct domain
/// records by hand (no XML, no baseline) and pin the RULES - multipliers,
/// exclusions, floors - rather than specific output values, so they survive
/// retuning of the constants in tuning.fs.
///
/// The last tests exercise the real data layer (they load the game files, so
/// the first one to run pays a few seconds of init).
module X4MLParser.Tests.LogicTests

open Xunit
open X4.Types

// ---------------------------------------------------------------------------
// Job processing rules (jobs.fs)
// ---------------------------------------------------------------------------

let private noQuota: JobQuota = {
    Galaxy = None
    Maxgalaxy = None
    Cluster = None
    Sector = None
    Wing = None
}

/// A minimal but complete job; tests override the fields they exercise.
let private makeJob id faction tags size quota : Job = {
    Id = id
    Category = Some { Faction = faction; Tags = tags; Size = size }
    Quota = quota
    Location = {
        Class = "galaxy"
        Macro = None
        Faction = Some faction
        Relation = None
        Comparison = None
    }
    Environment = None
    Name = None
    ShipSelect = Some { Faction = faction; Tags = Some tags; Size = size }
    HasLoadoutQuality = true
    Task = None
    HasSubordinateModifier = false
    SubordinateJobs = None
    Startactive = None
}

let private scaledBy multiplier value =
    Some(int (ceil (float value * multiplier)))

[<Fact>]
let ``xenon military XL quotas scale by the XL multiplier, rounding up`` () =
    let job =
        makeJob "t_xen_xl" "xenon" "[military]" (Some "ship_xl") {
            noQuota with
                Galaxy = Some 10
                Cluster = Some 3
        }

    match X4.Jobs.processJob job with
    | Some(ReplaceJobQuota(id, quota)) ->
        Assert.Equal("t_xen_xl", id)
        Assert.Equal(scaledBy X4.Tuning.Jobs.XenonMilitaryXLMultiplier 10, quota.Galaxy)
        Assert.Equal(scaledBy X4.Tuning.Jobs.XenonMilitaryXLMultiplier 3, quota.Cluster)
        Assert.Equal(None, quota.Maxgalaxy)
    | other -> failwith $"expected ReplaceJobQuota, got %A{other}"

[<Fact>]
let ``wing quotas are never scaled or emitted`` () =
    let job =
        makeJob "t_wing" "xenon" "[military]" (Some "ship_s") {
            noQuota with
                Galaxy = Some 4
                Wing = Some 2
        }

    match X4.Jobs.processJob job with
    | Some(ReplaceJobQuota(_, quota)) ->
        Assert.Equal(None, quota.Wing)
        Assert.True(quota.Galaxy.IsSome)
    | other -> failwith $"expected ReplaceJobQuota, got %A{other}"

[<Fact>]
let ``a job with only a wing quota produces no directive`` () =
    let job =
        makeJob "t_wing_only" "xenon" "[military]" (Some "ship_s") { noQuota with Wing = Some 2 }

    Assert.Equal(None, X4.Jobs.processJob job)

[<Fact>]
let ``subordinate jobs are left alone`` () =
    let job =
        { makeJob "t_sub" "xenon" "[military]" (Some "ship_s") { noQuota with Galaxy = Some 5 } with
            HasSubordinateModifier = true }

    Assert.Equal(None, X4.Jobs.processJob job)

[<Fact>]
let ``jobs not active at game start are left alone`` () =
    let job =
        { makeJob "t_inactive" "xenon" "[military]" (Some "ship_s") { noQuota with Galaxy = Some 5 } with
            Startactive = Some false }

    Assert.Equal(None, X4.Jobs.processJob job)

[<Fact>]
let ``mass traffic jobs are left alone`` () =
    let job =
        { makeJob "t_police" "xenon" "[military]" (Some "ship_s") { noQuota with Galaxy = Some 5 } with
            Task = Some "masstraffic.police" }

    Assert.Equal(None, X4.Jobs.processJob job)

[<Fact>]
let ``pirate military quotas are reduced by the pirate multiplier`` () =
    let job =
        makeJob "t_pirate" "scaleplate" "[military]" (Some "ship_m") { noQuota with Galaxy = Some 10 }

    match X4.Jobs.processJob job with
    | Some(ReplaceJobQuota(_, quota)) ->
        Assert.Equal(scaledBy X4.Tuning.Jobs.PirateMilitaryMultiplier 10, quota.Galaxy)
    | other -> failwith $"expected ReplaceJobQuota, got %A{other}"

[<Fact>]
let ``faction civilian jobs are left alone`` () =
    let job =
        makeJob "t_civ" "argon" "[trade]" (Some "ship_l") { noQuota with Galaxy = Some 10 }

    Assert.Equal(None, X4.Jobs.processJob job)

[<Fact>]
let ``faction small military ships are left alone`` () =
    let job =
        makeJob "t_small" "argon" "[military]" (Some "ship_m") { noQuota with Galaxy = Some 10 }

    Assert.Equal(None, X4.Jobs.processJob job)

[<Fact>]
let ``faction capital military jobs become build-at-shipyard`` () =
    let job =
        makeJob "t_cap" "argon" "[military]" (Some "ship_xl") { noQuota with Galaxy = Some 10 }

    match X4.Jobs.processJob job with
    | Some(SetPreferBuild j) -> Assert.Equal("t_cap", j.Id)
    | other -> failwith $"expected SetPreferBuild, got %A{other}"

// ---------------------------------------------------------------------------
// Product quota rules (god.fs) - these touch prefabFactoryCounts, so the data
// layer loads on first use; fake wares keep the expectations data-independent.
// ---------------------------------------------------------------------------

let private makeProduct owner ware quota : GodProduct = {
    Id = "t_product"
    Owner = owner
    Ware = ware
    Type = "factory"
    LocationFaction = None
    QuotaGalaxy = quota
    QuotaSector = None
    QuotaCluster = None
}

[<Fact>]
let ``xenon production is multiplied`` () =
    match X4.God.processProduct (makeProduct "xenon" "energycells" 7) with
    | Some directive ->
        Assert.Equal(7 * X4.Tuning.Economy.XenonProductionRatio, directive.Quota)
        Assert.Equal("galaxy", directive.QuotaType)
    | None -> failwith "expected a directive for xenon"

[<Fact>]
let ``khaak products are untouched`` () =
    Assert.Equal(None, X4.God.processProduct (makeProduct "khaak" "energycells" 5))

[<Fact>]
let ``faction production is reduced by the production ratio`` () =
    // a ware with no 9.0 prefab factories, so no prefab offset applies
    match X4.God.processProduct (makeProduct "argon" "t_fake_ware" 100) with
    | Some directive ->
        Assert.Equal(int (ceil (100.0 * X4.Tuning.Economy.ProductionRatio)), directive.Quota)
    | None -> failwith "expected a directive for argon"

[<Fact>]
let ``reduced quotas never drop below the minimum`` () =
    match X4.God.processProduct (makeProduct "argon" "t_fake_ware" 1) with
    | Some directive -> Assert.Equal(X4.Tuning.Economy.MinimumProductQuota, directive.Quota)
    | None -> failwith "expected a directive for argon"

// ---------------------------------------------------------------------------
// Gate defence geometry (gates.fs) - pure quaternion/ring maths
// ---------------------------------------------------------------------------

[<Fact>]
let ``defence stations ring the gate at the configured distance`` () =
    let gate = {
        Sector = "t_sector"
        Zone = "t_zone"
        Faction = "argon"
        GateType = "zone"
        ConnectionType = "gates"
        ConnectionName = "t_conn"
        Position = { X = 1000.0; Y = 200.0; Z = -500.0 }
        Quaternion = Quaternion.Default
        Connection = None
    }

    let count = X4.Tuning.GateDefence.StationsPerGate
    let distance = X4.Tuning.GateDefence.StationDistance
    let locations = X4.Gates.getDefenseStationLocations gate count distance

    Assert.Equal(count, locations.Length)

    for position, _ in locations do
        let dx = position.X - gate.Position.X
        let dy = position.Y - gate.Position.Y
        let dz = position.Z - gate.Position.Z
        let actual = sqrt (dx * dx + dy * dy + dz * dz)
        Assert.InRange(actual, float distance - 1.0, float distance + 1.0)

    // all ring positions must be distinct
    let distinct = locations |> List.map fst |> List.distinct
    Assert.Equal(locations.Length, distinct.Length)

// ---------------------------------------------------------------------------
// Integration: the real data layer + decision aggregates
// ---------------------------------------------------------------------------

[<Fact>]
let ``jobs load from the core game and all DLCs`` () =
    Assert.True(X4.Data.JobData.allJobs.Length > 100, $"only {X4.Data.JobData.allJobs.Length} jobs loaded")

[<Fact>]
let ``every gate bastion is backed by a generated construction plan`` () =
    let planDirectives, bastions = X4.God.gateBastions ()

    Assert.True(bastions.Length > 0, "no bastions generated")
    Assert.Equal(0, bastions.Length % X4.Tuning.GateDefence.StationsPerGate)

    let planIds = planDirectives |> List.map (fun plan -> plan.NewId) |> Set.ofList

    for bastion in bastions do
        Assert.Contains(bastion.PlanId, planIds)

// ---------------------------------------------------------------------------
// Economy safety (safety.fs): builder quality, builder-guard jobs, ring
// ---------------------------------------------------------------------------

let private builderJob id faction =
    makeJob id faction "[factionlogic, builder]" (Some "ship_xl") { noQuota with Galaxy = Some 3 }

[<Fact>]
let ``pirates, xenon, khaak and the player are excluded from economy safety`` () =
    for faction in [ "player"; "xenon"; "khaak"; "scaleplate"; "loanshark"; "scavenger"; "buccaneers" ] do
        Assert.True(X4.Safety.isExcluded faction, $"{faction} should be excluded")

    Assert.False(X4.Safety.isExcluded "argon")

[<Fact>]
let ``excluded factions never get builder guard jobs`` () =
    let jobs = [
        builderJob "t_arg_cv" "argon"
        builderJob "t_xen_cv" "xenon"
        builderJob "t_sca_cv" "scavenger"
        builderJob "t_loan_cv" "loanshark"
        makeJob "t_bor_patrol" "boron" "[military]" (Some "ship_l") noQuota // military, not a builder
    ]

    let factionIds = set [ "argon"; "xenon"; "scavenger"; "loanshark"; "boron" ]
    Assert.Equal<string list>([ "argon" ], X4.Safety.guardFactions jobs factionIds)

[<Fact>]
let ``no real guard job belongs to an excluded faction`` () =
    let squads =
        X4.Safety.guardSquads X4.Data.JobData.allShipDbEntries X4.Data.JobData.shipGroupMacros X4.Data.JobData.allJobs X4.Data.JobData.allFactionIds

    Assert.NotEmpty(squads)

    for faction, squad in squads do
        Assert.False(X4.Safety.isExcluded faction, $"{faction} got guard jobs")

        for job in squad do
            Assert.False(X4.Safety.isExcluded job.Faction)
            Assert.False(X4.Safety.isExcluded job.Select.Faction)

[<Fact>]
let ``builder quality covers every builder job of a non-excluded faction and nothing else`` () =
    let jobs = X4.Data.JobData.allJobs
    let directives = X4.Safety.builderQualityDirectives jobs

    let covered =
        directives
        |> List.map (fun directive ->
            match directive with
            | SetLoadoutQuality(id, quality, variation) ->
                Assert.Equal(X4.Tuning.EconomySafety.BuilderLoadoutQuality, quality)
                Assert.Equal(0.0, variation)
                id
            | other -> failwith $"unexpected directive %A{other}")
        |> Set.ofList

    let expected =
        jobs
        |> List.filter (fun job ->
            X4.Safety.isBuilderJob job
            && not (X4.Safety.isExcluded (job.Category |> Option.map (fun c -> c.Faction) |> Option.defaultValue "")))
        |> List.map (fun job -> job.Id)
        |> Set.ofList

    Assert.True(expected.Count >= 30, $"only {expected.Count} builder jobs found")
    Assert.Equal<Set<string>>(expected, covered)
    Assert.DoesNotContain("scavenger_construction_vessel_xl", covered)

[<Fact>]
let ``guard job ids follow atf_faction_guard_role`` () =
    Assert.Equal("atf_argon_guard_lead", X4.Safety.guardJobId "argon" GuardLead)
    Assert.Equal("atf_argon_guard_l2", X4.Safety.guardJobId "argon" GuardL2)
    Assert.Equal("atf_argon_guard_m", X4.Safety.guardJobId "argon" GuardMedium)
    Assert.Equal("atf_argon_guard_s", X4.Safety.guardJobId "argon" GuardSmall)

[<Fact>]
let ``every guard squad is a lead with its three escort jobs, sized from tuning`` () =
    let squads =
        X4.Safety.guardSquads X4.Data.JobData.allShipDbEntries X4.Data.JobData.shipGroupMacros X4.Data.JobData.allJobs X4.Data.JobData.allFactionIds

    for faction, squad in squads do
        let byRole role = squad |> List.find (fun job -> job.Role = role)
        let lead = byRole GuardLead

        Assert.Equal(4, squad.Length)
        Assert.Equal<string list>(
            [ X4.Safety.guardJobId faction GuardL2; X4.Safety.guardJobId faction GuardMedium; X4.Safety.guardJobId faction GuardSmall ],
            lead.Subordinates)
        Assert.Equal({ noQuota with Wing = Some X4.Tuning.EconomySafety.GuardL2Count }, (byRole GuardL2).Quota)
        Assert.Equal({ noQuota with Wing = Some X4.Tuning.EconomySafety.GuardMediumWing }, (byRole GuardMedium).Quota)
        Assert.Equal({ noQuota with Wing = Some X4.Tuning.EconomySafety.GuardSmallWing }, (byRole GuardSmall).Quota)

        for job in squad do
            Assert.Matches("^atf_[a-z]+_guard_(lead|l2|m|s)$", job.Id)
            Assert.Equal(faction, job.Faction)
            Assert.Equal(X4.Tuning.EconomySafety.GuardLoadoutQuality, job.LoadoutQuality)
            // every select must resolve to at least one ShipDB entry
            Assert.NotEmpty(X4.Safety.selectMatches X4.Data.JobData.allShipDbEntries job.Select)

    // the Boron L2 is pinned to the Guppy
    match squads |> List.tryFind (fun (faction, _) -> faction = "boron") with
    | Some(_, squad) ->
        let l2 = squad |> List.find (fun job -> job.Role = GuardL2)
        let macros =
            X4.Safety.selectMatches X4.Data.JobData.allShipDbEntries l2.Select
            |> List.collect (fun entry -> X4.Data.JobData.shipGroupMacros.[entry.Group.Value])
            |> List.distinct

        Assert.Equal<string list>([ X4.Tuning.EconomySafety.GuardL2Macros.["boron"] ], macros)
    | None -> failwith "boron has no guard squad"

[<Fact>]
let ``ring triples close the ring with each sector's previous and next`` () =
    let ring = [ "a"; "b"; "c"; "d" ]
    let triples = X4.Safety.ringTriples ring

    Assert.Equal(4, triples.Length)
    Assert.Equal({ Sector = "a"; Previous = "d"; Next = "b" }, triples.[0])
    Assert.Equal({ Sector = "d"; Previous = "c"; Next = "a" }, triples.[3])
    Assert.Equal(12, (X4.Safety.ringTriples X4.Tuning.EconomySafety.RingSectors).Length)

[<Fact>]
let ``the safety tunables never include the kill switch`` () =
    Assert.DoesNotContain("Enabled", X4.Safety.tunables |> List.map (fun tunable -> tunable.Key))

// ---------------------------------------------------------------------------
// Economy safety review fixes (spec section 11)
// ---------------------------------------------------------------------------

let private realSquads =
    lazy
        (X4.Safety.guardSquads
            X4.Data.JobData.allShipDbEntries
            X4.Data.JobData.shipGroupMacros
            X4.Data.JobData.allJobs
            X4.Data.JobData.allFactionIds)

[<Fact>]
let ``the guard lead is an active MD-requested job, the escorts inactive subordinate wings`` () =
    for _, squad in realSquads.Force() do
        for job in squad do
            Assert.False(job.Commandeerable, $"{job.Id} is commandeerable")
            Assert.Equal("[military]", job.Tags)

            if job.Role = GuardLead then
                // vanilla's MD-requested pattern (argon_staticdefense_engineer_m): never built by
                // the engine, accepted by request_job_ship
                Assert.True(job.Startactive, $"{job.Id} must be active")
                Assert.Equal({ noQuota with Galaxy = Some 0; Maxgalaxy = Some 1 }, job.Quota)
                Assert.False(job.Subordinate)
                Assert.Equal("Patrol", job.Order.Order)
                Assert.Equal(Some "self", job.Location.Relation)
            else
                Assert.False(job.Startactive, $"{job.Id} must be inactive")
                Assert.True(job.Subordinate)
                Assert.True(job.BuildAtShipyard)
                Assert.True(job.Quota.Wing.IsSome && job.Quota.Galaxy.IsNone)
                Assert.Equal("Escort", job.Order.Order)
                Assert.Empty(job.Subordinates)

[<Fact>]
let ``every guard job has a name, and none is a non-military role text`` () =
    for _, squad in realSquads.Force() do
        for job in squad do
            Assert.Matches(@"^\{20204, ?\d+\}$", job.Name)

    let pioneersM =
        realSquads.Force()
        |> List.find (fun (faction, _) -> faction = "pioneers")
        |> snd
        |> List.find (fun job -> job.Role = GuardMedium)

    Assert.NotEqual<string>("{20204,7001}", pioneersM.Name) // "Freelancer"

[<Fact>]
let ``no guard S select can build a scout, for any faction`` () =
    for faction, squad in realSquads.Force() do
        let small = squad |> List.find (fun job -> job.Role = GuardSmall)
        let macros = X4.Safety.selectMacros X4.Data.JobData.allShipDbEntries X4.Data.JobData.shipGroupMacros small.Select

        Assert.NotEmpty(macros)
        Assert.DoesNotContain(macros, fun macro -> X4.Safety.isScoutMacro macro)

    // Boron's fighter selection group draws scouts, so its select must not be the plain one
    let boronS =
        realSquads.Force() |> List.find (fun (f, _) -> f = "boron") |> snd |> List.find (fun job -> job.Role = GuardSmall)

    Assert.NotEqual(Some "[military, fighter]", boronS.Select.Tags)

[<Fact>]
let ``a fighter select whose group holds scouts falls back to one without`` () =
    let entry id group tags : ShipDbEntry = {
        Id = id
        Group = Some group
        Factions = [ "testf" ]
        Tags = tags
        Size = Some "ship_s"
    }

    let shipDb = [
        entry "t_fighter_s" "t_fighter_s" [ "military"; "fighter"; "selection" ]
        entry "t_fighter_heavy_s" "t_fighter_heavy_s" [ "military"; "fighter"; "heavy" ]
        entry "t_destroyer_l" "t_destroyer_l" [ "military"; "destroyer" ] |> fun e -> { e with Size = Some "ship_l" }
        entry "t_medium_m" "t_medium_m" [ "military"; "medium" ] |> fun e -> { e with Size = Some "ship_m" }
    ]

    let groups =
        Map [
            "t_fighter_s", [ "ship_t_s_heavyfighter_01_a_macro"; "ship_t_s_scout_01_a_macro" ]
            "t_fighter_heavy_s", [ "ship_t_s_heavyfighter_01_a_macro" ]
            "t_destroyer_l", [ "ship_t_l_destroyer_01_a_macro" ]
            "t_medium_m", [ "ship_t_m_frigate_01_a_macro" ]
        ]

    match X4.Safety.guardSquad shipDb groups [ builderJob "t_cv" "testf" ] "testf" with
    | Ok squad ->
        let small = squad |> List.find (fun job -> job.Role = GuardSmall)
        Assert.Equal(Some "[military, fighter, heavy]", small.Select.Tags)
        // no vanilla job names it: the generic role texts apply
        Assert.Equal("{20204,2901}", small.Name)
        Assert.Equal("{20204,3301}", (squad |> List.find (fun job -> job.Role = GuardLead)).Name)
    | Error reason -> failwith reason

[<Fact>]
let ``CV jobs exclude player-only jobs and list non-focused first`` () =
    let jobs = [
        builderJob "t_cv_focused" "argon"
        builderJob "t_cv_playeronly" "argon"
        builderJob "t_cv" "argon"
        makeJob "t_patrol" "argon" "[military]" (Some "ship_l") noQuota
    ]

    Assert.Equal<string list>([ "t_cv"; "t_cv_focused" ], X4.Safety.cvJobs jobs "argon")

    let real = X4.Safety.factionCVJobs X4.Data.JobData.allJobs X4.Data.JobData.allFactionIds
    Assert.NotEmpty(real)

    for entry in real do
        Assert.False(X4.Safety.isExcluded entry.Faction)
        Assert.NotEmpty(entry.Jobs)
        Assert.DoesNotContain(entry.Jobs, fun id -> id.EndsWith "_playeronly")
        let firstFocused = entry.Jobs |> List.tryFindIndex (fun id -> id.EndsWith "_focused")
        let lastPlain = entry.Jobs |> List.tryFindIndexBack (fun id -> not (id.EndsWith "_focused"))

        match firstFocused, lastPlain with
        | Some focused, Some plain -> Assert.True(plain < focused, $"{entry.Faction}: focused job before a plain one")
        | _ -> ()

[<Fact>]
let ``the init MD guards every faction lookup and uses ClearScans`` () =
    let directive = X4.Safety.safetyInitDirective ()
    let md = X4.Data.Safety.renderSafetyInitMD directive
    let text = md.ToString()
    let keys = directive.Tunables |> List.map (fun tunable -> tunable.Key)

    Assert.Contains("ClearScans", keys)
    Assert.DoesNotContain("ClearTime", keys)
    Assert.Contains("GuardRespawnCooldown", keys)
    Assert.Contains("TrickleLateTicks", keys)
    Assert.Contains("global.$ATF_Safety.$ClearScans", text)
    Assert.DoesNotContain("ClearTime", text)

    // every faction reference is a null-safe lookup...
    Assert.DoesNotMatch(@"(?<!@)faction\.[a-z]", text)

    // ...and every element that uses one sits inside a do_if on that same lookup
    let attrs (element: System.Xml.Linq.XElement) = element.Attributes() |> Seq.map (fun a -> a.Value) |> String.concat " "

    for element in md.Descendants() do
        if element.Name.LocalName <> "do_if" then
            for lookup in System.Text.RegularExpressions.Regex.Matches(attrs element, @"@faction\.([a-z]+)") do
                let parent = element.Parent
                Assert.True(
                    parent.Name.LocalName = "do_if" && parent.Attribute(System.Xml.Linq.XName.Get "value").Value = lookup.Value,
                    $"{lookup.Value} in <{element.Name.LocalName}> is not guarded")

    // the DLC factions are all there, guarded
    for faction in [ "boron"; "terran"; "pioneers"; "split"; "freesplit" ] do
        Assert.Contains($"$CVJobs.{{@faction.{faction}}}", text)
        Assert.Contains($"$GuardJobs.{{@faction.{faction}}}", text)

    // nothing left in the including cue's namespace: every local set is removed
    let localsSet =
        md.Descendants()
        |> Seq.filter (fun e -> e.Name.LocalName = "set_value" || e.Name.LocalName = "find_sector")
        |> Seq.map (fun e -> e.Attribute(System.Xml.Linq.XName.Get "name").Value)
        |> Seq.filter (fun name -> name.StartsWith "$")
        |> Seq.map (fun name -> name.Split('.').[0])
        |> Set.ofSeq

    let removed =
        md.Descendants()
        |> Seq.filter (fun e -> e.Name.LocalName = "remove_value")
        |> Seq.map (fun e -> e.Attribute(System.Xml.Linq.XName.Get "name").Value)
        |> Set.ofSeq

    Assert.NotEmpty(localsSet)
    Assert.Equal<Set<string>>(localsSet, removed)

// ---------------------------------------------------------------------------
// Diff operation shapes (writeModfiles.fs, dataJobs.fs): vanilla elements are edited
// attribute by attribute, and an edit that changes nothing is never written.
// ---------------------------------------------------------------------------

let private opShape (op: System.Xml.Linq.XElement) =
    let attr (name: string) =
        op.Attribute(System.Xml.Linq.XName.Get name) |> Option.ofObj |> Option.map (fun a -> a.Value)

    op.Name.LocalName, attr "sel" |> Option.defaultValue "", attr "type", op.Value

[<Fact>]
let ``attribute ops replace changed values, add missing ones, remove unlisted ones and skip equal ones`` () =
    let current = System.Xml.Linq.XElement.Parse """<quota galaxy="4" maxgalaxy="9" zone="1" />"""

    let ops =
        X4.WriteModfiles.attributeOps "//q" current [ "galaxy", "4"; "maxgalaxy", "12"; "sector", "2" ] true
        |> List.map opShape

    Assert.Equal<(string * string * string option * string) list>(
        [
            "replace", "//q/@maxgalaxy", None, "12"
            "add", "//q", Some "@sector", "2"
            "remove", "//q/@zone", None, ""
        ],
        ops
    )

    // without removeUnlisted the other attributes are left alone; a full match is no op at all
    Assert.Empty(X4.WriteModfiles.attributeOps "//q" current [ "galaxy", "4" ] false)

[<Fact>]
let ``release zip version follows content.xml version digits`` () =
    Assert.Equal("3.1.0", X4.WriteModfiles.releaseVersion "310")
    Assert.Equal("3.0.5", X4.WriteModfiles.releaseVersion "305")
    Assert.Equal("12.0.1", X4.WriteModfiles.releaseVersion "1201")

let private vanillaJob id =
    X4.Data.JobData.allJobs |> List.find (fun (job: Job) -> job.Id = id)

[<Fact>]
let ``builder quality edits exactly the vanilla quality and variation values`` () =
    for directive in X4.Safety.builderQualityDirectives X4.Data.JobData.allJobs do
        match directive with
        | SetLoadoutQuality(id, quality, _) ->
            let selector = $"//jobs/job[@id='{id}']/ship/loadout/quality"

            Assert.Equal<(string * string * string option * string) list>(
                [
                    "replace", selector + "/@exact", None, quality.ToString("0.0##", System.Globalization.CultureInfo.InvariantCulture)
                    "replace", selector + "/variation/@exact", None, "0.0"
                ],
                X4.Data.JobData.jobDirectiveOps directive |> List.map opShape
            )
        | other -> failwith $"unexpected directive %A{other}"

[<Fact>]
let ``preferbuild only adds or replaces the two environment flags`` () =
    let directives =
        X4.Data.JobData.allJobs
        |> List.choose X4.Jobs.processJob
        |> List.filter (fun directive ->
            match directive with
            | SetPreferBuild _ -> true
            | _ -> false)

    Assert.NotEmpty(directives)

    for directive in directives do
        let ops = X4.Data.JobData.jobDirectiveOps directive |> List.map opShape
        Assert.NotEmpty(ops)

        for tag, sel, addType, value in ops do
            Assert.Equal("true", value)

            match tag, addType with
            | "add", Some("@preferbuilding" | "@buildatshipyard") -> Assert.EndsWith("/environment", sel)
            | "replace", None ->
                Assert.True(sel.EndsWith "/environment/@preferbuilding" || sel.EndsWith "/environment/@buildatshipyard", sel)
            | _ -> failwith $"unexpected preferbuild op {tag} {sel} {addType}"

[<Fact>]
let ``job quota edits touch only changed attributes, drop zone quotas and skip no-op scalings`` () =
    let opsFor id =
        match X4.Jobs.processJob (vanillaJob id) with
        | Some(ReplaceJobQuota _ as directive) -> X4.Data.JobData.jobDirectiveOps directive |> List.map opShape
        | other -> failwith $"expected ReplaceJobQuota for {id}, got %A{other}"

    // a pirate job whose scaled quota is already the vanilla one: nothing written
    Assert.Empty(opsFor "scaleplate_patrol_l_cluster_anarchy_port")

    // a xenon zone patrol: scaled galaxy/maxgalaxy replaced, the zone quota removed
    let zoneOps = opsFor "xenon_fighter_patrol_s_zone"
    let selector = "//jobs/job[@id='xenon_fighter_patrol_s_zone']/quota"
    Assert.Contains(("remove", selector + "/@zone", None, ""), zoneOps)

    for tag, sel, addType, _ in zoneOps do
        Assert.True(sel.StartsWith(selector + "/@"), sel)
        Assert.True(tag <> "add" || addType.IsSome, sel)
