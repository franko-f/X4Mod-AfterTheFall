/// <summary>
/// The jobs.xml side of the data layer: loads the vanilla job definitions from the
/// core game and every DLC (two file formats: plain jobs files and diff files) and
/// exposes them as the pure Job records.
/// Also renders and writes the mod's jobs.xml from the job directives.
/// </summary>
[<AutoOpen>]
module X4.Data.JobData

open System.Xml.Linq
open FSharp.Data
open X4.Types
open X4.Data.Xml

let X4JobFileCore = X4UnpackedDataFolder + "/libraries/jobs.xml"

let X4JobFileTerran =
    X4UnpackedDataFolder + "/extensions/ego_dlc_terran/libraries/jobs.xml"

let X4JobFilePirate =
    X4UnpackedDataFolder + "/extensions/ego_dlc_pirate/libraries/jobs.xml"

[<Literal>] // split will be the template for normal job files, as the core game file doesn't use some tags (eg, 'preferbuilding')
let X4JobFileSplit =
    X4UnpackedDataFolder + "/extensions/ego_dlc_split/libraries/jobs.xml"

[<Literal>] // We're going to use the boron as a template for diff/Add Job format file. Not all DLC use this format (eg, split, above).
let X4JobFileBoron =
    X4UnpackedDataFolder + "/extensions/ego_dlc_boron/libraries/jobs.xml"

// two job file formats to parse:
// One normal game XML file, and the other is a DIFF file with jobs inside an 'add' selector tag.
type X4Job = XmlProvider<X4JobFileSplit>
type X4JobMod = XmlProvider<X4JobFileBoron> // Use this as a sample file so we can parse the DLC jobs files that use the DIFF format.

// Since we're dealing with different job file formats between the base game and different mods, we need
// to convert them all to one canonical format for processing. We cheat a little, knowing that the type
// provider just puts a loose wrapping on top of the underlying XElement. IT's not strictly typesafe
// but it's safe within the scope of the data we're reading, and saves us writing something more complicated.
let private getJobsFromDiff (diff: X4JobMod.Add[]) =
    let jobsAdd = Array.filter (fun (add: X4JobMod.Add) -> add.Sel = "/jobs") diff

    [|
        for jobs in jobsAdd do
            for job in jobs.Jobs do
                yield new X4Job.Job(job.XElement)
    |]

// Conversion from the provider type to the pure Job record: every field the job
// processing logic reads, flattened. Environment keeps the provider-parsed element
// as its Source so the preferbuild writer can edit just the flags that change.
// Optional attribute of a raw element (the provider types infer optionality from the
// sample file, which is too narrow for the fields read this way).
let private attrOpt (name: string) (element: XElement) =
    element.Attribute(XName.Get name) |> Option.ofObj |> Option.map (fun attribute -> attribute.Value)

let private childOpt (name: string) (element: XElement) =
    element.Element(XName.Get name) |> Option.ofObj

let private toJob (job: X4Job.Job) : Job = {
    Id = job.Id
    Name = attrOpt "name" job.XElement
    Category =
        job.Category
        |> Option.map (fun category -> {
            Faction = category.Faction
            Tags = category.Tags
            Size = category.Size
        })
    Quota = {
        Galaxy = job.Quota.Galaxy
        Maxgalaxy = job.Quota.Maxgalaxy
        Cluster = job.Quota.Cluster
        Sector = job.Quota.Sector
        Wing = job.Quota.Wing
    }
    Location = {
        Class = job.Location.Class
        Macro = job.Location.Macro
        Faction = job.Location.Faction
        Relation = job.Location.Relation
        Comparison = job.Location.Comparison
    }
    Environment =
        job.Environment
        |> Option.map (fun environment -> {
            Preferbuilding = environment.Preferbuilding
            Buildatshipyard = environment.Buildatshipyard
            Source = XmlSource.ofElement environment.XElement
        })
    ShipSelect =
        job.XElement
        |> childOpt "ship"
        |> Option.bind (childOpt "select")
        |> Option.map (fun select -> {
            Faction = attrOpt "faction" select |> Option.defaultValue ""
            Tags = attrOpt "tags" select
            Size = attrOpt "size" select
        })
    HasLoadoutQuality =
        job.XElement
        |> childOpt "ship"
        |> Option.bind (childOpt "loadout")
        |> Option.bind (childOpt "quality")
        |> Option.isSome
    Task = job.Task |> Option.map (fun task -> task.Task)
    HasSubordinateModifier =
        job.Modifiers
        |> Option.exists (fun modifiers -> Option.isSome modifiers.Subordinate)
    SubordinateJobs =
        job.Subordinates
        |> Option.map (fun subordinates -> subordinates.Subordinates |> Array.map (fun subordinate -> subordinate.Job))
    Startactive = job.Startactive
}

// Load all the job data from the core game and expansions, and merge in to one list.
// ORDER MATTERS for reproducible output: core, split, pirate, terran, boron -
// the generated jobs.xml diff operations appear in this processing order.
let private vanillaJobs: X4Job.Job list =
    let plainJobFiles = [ X4JobFileCore; X4JobFileSplit; X4JobFilePirate ] // split and pirate don't use diff files
    let diffJobFiles = [ X4JobFileTerran; X4JobFileBoron ]

    (plainJobFiles |> List.collect (fun file -> X4Job.Load(file).Jobs |> Array.toList))
    @ (diffJobFiles |> List.collect (fun file -> getJobsFromDiff (X4JobMod.Load(file).Adds) |> Array.toList))

let allJobs: Job list = vanillaJobs |> List.map toJob

// The writer's view of the vanilla <job> elements, by id: the attribute-level edits
// are computed against the element the game will patch. (No DLC diff touches the
// quota, environment or loadout of an existing job, so the element as defined in
// its own file is the one the game patches.) An id defined twice can't be patched
// by a single-target selector, so it fails loudly instead of picking one.
let private vanillaJobElements: Map<string, XElement list> =
    vanillaJobs
    |> List.groupBy (fun job -> job.Id)
    |> List.map (fun (id, jobs) -> id, jobs |> List.map (fun job -> job.XElement))
    |> Map.ofList

let private vanillaJobChild (id: string) (path: string list) : XElement option =
    match Map.tryFind id vanillaJobElements with
    | Some [ job ] -> path |> List.fold (fun element name -> element |> Option.bind (childOpt name)) (Some job)
    | Some _ -> failwith $"job {id} is defined more than once in vanilla; its selectors would be ambiguous"
    | None -> failwith $"job {id} is not a vanilla job"


// ==== SHIP SELECTION LIBRARIES ====
// What a job's <ship><select> resolves against: the ShipDB (libraries/ships.xml) entries,
// the shipgroups.xml groups their macros are drawn from, and the faction ids. Read from
// the core game and every DLC in load order. Some DLC files are diffs (<diff><add
// sel="/ships">...), so entries are collected from anywhere in the document.

let private contentLibraryFiles (relPath: string) =
    ContentDirectories
    |> List.map (fun dlc -> if dlc = "" then X4UnpackedDataFolder + "/" + relPath else extensionPath dlc relPath)
    |> List.filter System.IO.File.Exists

let private parseBracketList = X4.Utilities.parseStringList

/// Every ShipDB entry with a <category>, in load order.
let allShipDbEntries: ShipDbEntry list =
    contentLibraryFiles "libraries/ships.xml"
    |> List.collect (fun file ->
        XDocument.Load(file).Descendants(XName.Get "ship")
        |> Seq.choose (fun ship ->
            match attrOpt "id" ship, childOpt "category" ship with
            | Some id, Some category ->
                Some {
                    Id = id
                    Group = attrOpt "group" ship
                    Factions = attrOpt "faction" category |> Option.map parseBracketList |> Option.defaultValue []
                    Tags = attrOpt "tags" category |> Option.map parseBracketList |> Option.defaultValue []
                    Size = attrOpt "size" category
                }
            | _ -> None)
        |> Seq.toList)

/// shipgroups.xml: group name -> the ship macros it selects from.
let shipGroupMacros: Map<string, string list> =
    contentLibraryFiles "libraries/shipgroups.xml"
    |> List.collect (fun file ->
        XDocument.Load(file).Descendants(XName.Get "group")
        |> Seq.choose (fun group ->
            attrOpt "name" group
            |> Option.map (fun name ->
                name,
                group.Elements(XName.Get "select") |> Seq.choose (attrOpt "macro") |> Seq.toList))
        |> Seq.toList)
    |> List.fold
        (fun groups (name, macros) ->
            Map.add name ((Map.tryFind name groups |> Option.defaultValue []) @ macros) groups)
        Map.empty

/// Every faction id defined in factions.xml (core and DLCs).
let allFactionIds: Set<string> =
    contentLibraryFiles "libraries/factions.xml"
    |> List.collect (fun file ->
        XDocument.Load(file).Descendants(XName.Get "faction") |> Seq.choose (attrOpt "id") |> Seq.toList)
    |> Set.ofList


// ==== WRITER ====
// The mod's jobs.xml is produced here from the pure JobDirective values decided by
// the jobs logic. The XML construction is inherited verbatim from the original code.

// The attribute-level edits that turn a job's vanilla <quota> into the scaled one.
// Important note: stations and products have a QUOTAS section containing a list of quotas, but JOBS
// have only a single QUOTA element, and no quotas list.
// The resulting element is: galaxy (0 if the job never set one), plus maxgalaxy, cluster
// and sector when set - and nothing else: wing (and the odd zone quota) is dropped.
// Only the attributes that actually change are touched, e.g.
//   <replace sel="//jobs/job[@id='xen_energycells']/quota/@galaxy">42</replace>
//   <remove sel="//jobs/job[@id='...']/quota/@zone" />
// and a job whose scaled quota equals vanilla gets no edit at all.
let private replaceQuotaXml (id: string) (quota: JobQuota) =
    let target = [
        yield "galaxy", string (quota.Galaxy |> Option.defaultValue 0)
        for name, value in [ "maxgalaxy", quota.Maxgalaxy; "cluster", quota.Cluster; "sector", quota.Sector ] do
            match value with
            | Some value -> yield name, string value
            | None -> ()
    ]

    let vanilla =
        vanillaJobChild id [ "quota" ]
        |> Option.defaultWith (fun () -> failwith $"job {id} has no <quota> to scale")

    let ops = X4.WriteModfiles.attributeOps $"//jobs/job[@id='{id}']/quota" vanilla target true

    if List.isEmpty ops then
        printfn "     JOB QUOTA %s already at gal:%A maxGal:%A clust:%A sect:%A - no edit" id quota.Galaxy quota.Maxgalaxy quota.Cluster quota.Sector
    else
        printfn "     REPLACING JOB QUOTA %s with gal:%A maxGal:%A clust:%A sect:%A" id quota.Galaxy quota.Maxgalaxy quota.Cluster quota.Sector

    ops


// Build XML that will set the 'prefer build' and 'build at shipyard' flags.
// We want to force many jobs for factions to be built at shipyards, rather than get spawned in automatically.
// Means the factions will start weaker, but, given time, will build up their fleets.
// I had considered the approach of splutting every job in two, one with preferbuild, the other without.
// this would spawn half of the ships, weakening the faction nicely, but it's more complicated and adds
// a lot of jobs. Instead, we're jjst going to target L and XL ships, and resupply ships.
let private setPreferBuildXml (job: Job) =
    let jobSelector = $"//jobs/job[@id='{job.Id}']"
    let flags = [ "preferbuilding", "true"; "buildatshipyard", "true" ]

    match job.Environment with
    | None ->
        // no existing environment: add an entire one to the job.
        printfn "  ADDING JOB ENVIRONMENT AND BUILD SETTINGS %s preferbuild" job.Id

        let environment =
            new XElement("environment", [ for name, value in flags -> new XAttribute(name, value) ])

        [ X4.WriteModfiles.addOp jobSelector [ environment ] ]

    | Some environment ->
        // There's an existing environment: set just the two flags, leaving any other
        // attributes (and other mods' edits of them) alone.
        printfn "  SETTING JOB ENVIRONMENT BUILD SETTINGS %s " job.Id
        X4.WriteModfiles.attributeOps (jobSelector + "/environment") (XmlSource.value environment.Source) flags false


// This string is the starting point for the output job we'll write.
// The jobs file also already contains some predefined xenon jobs we're adding to TER territory.
let X4JobModTemplate =
    System.IO.File.ReadAllText(__SOURCE_DIRECTORY__ + "/mod_templates/jobs.xml")

// Job loadout numbers are written the way vanilla writes them: "1.0", "0.5".
let private jobNumber (value: float) =
    value.ToString("0.0##", System.Globalization.CultureInfo.InvariantCulture)

let private element (name: string) (attributes: (string * string) list) (children: XElement list) =
    new XElement(
        XName.Get name,
        [ for key, value in attributes -> box (new XAttribute(XName.Get key, value)) ]
        @ [ for child in children -> box child ]
    )

// <quality exact="q"><variation exact="v"/></quality>
let private qualityXml (quality: float) (variation: float) =
    element "quality" [ "exact", jobNumber quality ] [ element "variation" [ "exact", jobNumber variation ] [] ]

// Set a job's loadout quality (builder jobs, economy safety §8) to
// <quality exact="q"><variation exact="v"/></quality>, attribute by attribute:
//   <replace sel="//jobs/job[@id='...']/ship/loadout/quality/@exact">1.0</replace>
//   <replace sel="//jobs/job[@id='...']/ship/loadout/quality/variation/@exact">0.0</replace>
// (a missing variation is added whole). Every vanilla builder job carries a
// <ship><loadout><quality>; the logic refuses jobs that don't.
let private setLoadoutQualityXml (id: string) (quality: float) (variation: float) =
    printfn "     SETTING JOB LOADOUT QUALITY %s to %s (variation %s)" id (jobNumber quality) (jobNumber variation)
    let selector = $"//jobs/job[@id='{id}']/ship/loadout/quality"

    let vanilla =
        vanillaJobChild id [ "ship"; "loadout"; "quality" ]
        |> Option.defaultWith (fun () -> failwith $"job {id} has no <ship><loadout><quality> to set")

    match vanilla.Elements() |> Seq.map (fun child -> child.Name.LocalName) |> Seq.toList with
    | []
    | [ "variation" ] -> ()
    | children -> failwith $"job {id}: unexpected <quality> children %A{children}"

    let variationOps =
        match vanilla.Element(XName.Get "variation") with
        | null -> [ X4.WriteModfiles.addOp selector [ element "variation" [ "exact", jobNumber variation ] [] ] ]
        | existing -> X4.WriteModfiles.attributeOps (selector + "/variation") existing [ "exact", jobNumber variation ] true

    X4.WriteModfiles.attributeOps selector vanilla [ "exact", jobNumber quality ] true @ variationOps

// A builder-guard job, rendered as decided (X4.Safety) in the layout of the vanilla jobs
// it is modelled on: an escort's modifiers follow its environment, as in
// argon_fighter_escort_s_carrier; a leader's come first.
let private guardJobXml (job: GuardJob) =
    let optional (pairs: (string * string option) list) =
        pairs |> List.choose (fun (name, value) -> value |> Option.map (fun value -> name, value))

    let modifiers =
        element
            "modifiers"
            ((if job.Subordinate then [ "subordinate", "true" ] else [])
             @ [ "commandeerable", (if job.Commandeerable then "true" else "false") ])
            []

    let order =
        element "orders" [] [
            element "order" [ "order", job.Order.Order; "default", "true" ] [
                for name, value in job.Order.Params -> element "param" [ "name", name; "value", value ] []
            ]
        ]

    let quota =
        element
            "quota"
            (optional [
                "galaxy", job.Quota.Galaxy |> Option.map string
                "maxgalaxy", job.Quota.Maxgalaxy |> Option.map string
                "cluster", job.Quota.Cluster |> Option.map string
                "sector", job.Quota.Sector |> Option.map string
                "wing", job.Quota.Wing |> Option.map string
            ])
            []

    let location =
        element
            "location"
            ([ "class", job.Location.Class ]
             @ optional [
                 "macro", job.Location.Macro
                 "faction", job.Location.Faction
                 "relation", job.Location.Relation
                 "comparison", job.Location.Comparison
             ])
            []

    let ship =
        element "ship" [] [
            element "select" ([ "faction", job.Select.Faction ] @ optional [ "tags", job.Select.Tags; "size", job.Select.Size ]) []
            element "loadout" [] [
                element "quantity" [ "exact", jobNumber 1.0 ] []
                qualityXml job.LoadoutQuality 0.0
            ]
            element "owner" [ "exact", job.Faction; "overridenpc", "true" ] []
        ]

    let children = [
        if not job.Subordinate then
            yield modifiers
        yield order
        yield element "category" [ "faction", job.Faction; "tags", job.Tags; "size", job.Size ] []
        yield quota
        yield location
        yield element "environment" [ "buildatshipyard", (if job.BuildAtShipyard then "true" else "false") ] []
        if job.Subordinate then
            yield modifiers
        yield ship
        if not (List.isEmpty job.Subordinates) then
            yield
                element "subordinates" [] [
                    for subordinate in job.Subordinates ->
                        element "subordinate" [ "job", subordinate; "assignment", "defence" ] []
                ]
    ]

    element
        "job"
        ([ "id", job.Id; "name", job.Name ] @ (if job.Startactive then [] else [ "startactive", "false" ]))
        children

/// The diff operations of one vanilla-job directive (none when it changes nothing).
/// Public for the tests, which pin the operation shapes against the real vanilla jobs.
let jobDirectiveOps (directive: JobDirective) =
    match directive with
    | ReplaceJobQuota(id, quota) -> replaceQuotaXml id quota
    | SetPreferBuild job -> setPreferBuildXml job
    | SetLoadoutQuality(id, quality, variation) -> setLoadoutQualityXml id quality variation
    | AddGuardJob _ -> [] // collected into one <add sel="/jobs"> below

// Write the mod's jobs.xml diff from the job directives, seeded from the hand written
// template (which already contains some predefined xenon jobs for TER territory).
let writeJobsFile (filename: string) (directives: JobDirective list) =
    let diff = XElement.Parse(X4JobModTemplate)

    // Now add out job changes, one by one, to the mutable diff element
    for directive in directives do
        jobDirectiveOps directive |> List.iter diff.Add

    // The new builder-guard jobs, in directive order, in one add operation.
    let guardJobs =
        directives
        |> List.choose (fun directive ->
            match directive with
            | AddGuardJob job -> Some job
            | _ -> None)

    if not (List.isEmpty guardJobs) then
        diff.Add(X4.WriteModfiles.addOp "/jobs" (guardJobs |> List.map guardJobXml))

    X4.WriteModfiles.write_xml_file "core" filename diff
