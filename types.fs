/// <summary>
/// The pure domain types shared between the data layer and the logic modules.
///
/// The data layer parses the game's XML into these types, and accepts them (plus
/// the directive types added during the refactor) back to write the mod's XML.
/// Logic modules work exclusively in terms of the types in this file: they never
/// see XmlProvider types, XElement or XDocument.
/// </summary>
module X4.Types

open System.Xml.Linq

/// Opaque handle to a vanilla-parsed XML element. Only the data layer creates
/// these, and only the data layer's writer code may unwrap them (to clone the
/// exact parsed element, preserving attribute order and whitespace for
/// byte-identical output). Logic modules can hold and pass one along, but can
/// do nothing with it. Grep for "XmlSource.value" to audit every unwrap site.
type XmlSource =
    private
    | XmlSource of XElement

module XmlSource =
    let internal ofElement (element: XElement) = XmlSource element
    let value (XmlSource element) = element

/// A position in 3D space, in metres.
[<StructuredFormatDisplay("({X}, {Y}, {Z})")>]
type Position = {
    X: float
    Y: float
    Z: float
} with

    static member Default = { X = 0.0; Y = 0.0; Z = 0.0 }

[<StructuredFormatDisplay("({X}, {Y}, {Z}, {W})")>]
type Quaternion = {
    X: float
    Y: float
    Z: float
    W: float
} with

    static member Default = { X = 0.0; Y = 0.0; Z = 0.0; W = 1.0 }

/// How a sector is represented in the vanilla mapdefaults file, which determines the
/// diff operation needed to add resource areas to it. Each case carries the
/// canonically cased macro name to use in the selector.
type MapDefaultsDatasetState =
    | HasResourceAreas of string // dataset exists and already has a <resourceareas> node
    // dataset exists with <properties> but no <resourceareas>. The <properties> children
    // are schema ordered (xs:sequence in libraries.xsd: boundaries, identification,
    // resources, resourceareas, sounds, area, ...), so a plain append would put our node
    // after sounds/area/access and fail validation. The second value is the existing
    // child to insert after (pos="after"), or None to prepend as the first child.
    | HasProperties of string * string option
    | NoDataset of string // the sector has no dataset in the file at all

// ==== WRITE-SIDE DIRECTIVES ====
// Logic modules produce these; the data layer's writers translate them to XML.

/// A faction's vanilla defence construction plan: the plan id that bastions are
/// stacked from, and the DLC (extension id, display name) providing it, if any.
type DefencePlanSource = {
    PlanId: string
    Dlc: (string * string) option
}

/// The galaxy-map connection joining a gate to its remote counterpart.
type GateConnection = {
    Name: string
    Path: string option
    MacroPath: string option
}

/// A jump gate discovered in the zone files.
[<StructuredFormatDisplay("{Sector}/{Zone}:{Faction} ({ConnectionType})/{ConnectionName} {GateType} - {Position} rotation {Quaternion}")>]
type Gate = {
    Sector: string
    Zone: string // the zone macro name
    Faction: string
    GateType: string // the zone class
    ConnectionType: string
    ConnectionName: string
    Position: Position
    Quaternion: Quaternion
    Connection: GateConnection option
}

/// A station entry from the vanilla god.xml (or a DLC god diff). Field list is
/// exactly what the logic layer reads; Source is the provider-parsed <station>
/// element, kept so the writer can clone it byte-identically.
type GodStation = {
    Id: string
    Race: string
    Owner: string
    Type: string option // "factory" | "tradingstation" | ...
    LocationClass: string option // "zone" | "sector" | ...
    LocationMacro: string option
    SelectTags: string option // <station><select tags="[defence]"/> - None when there is no <select>
    ConstructionPlan: string option // <station constructionplan="'ter_defence'">
    LoadoutLevel: float option // <station><loadout><level exact="0.75"/> - None when the entry sets no level
    StationMacro: string option // <station macro="..."> - logging only
    Source: XmlSource
}

/// A product (factory quota) entry from the vanilla god.xml or a DLC god diff.
/// The mod's replacement quotas are built from scratch, so no Source is needed.
type GodProduct = {
    Id: string
    Owner: string
    Ware: string
    Type: string
    LocationFaction: string option
    QuotaGalaxy: int
    QuotaSector: int option
    QuotaCluster: int option
}

/// The quota of a jobs.xml job. Every scope is optional - a job carries only
/// the scopes the vanilla file sets.
type JobQuota = {
    Galaxy: int option
    Maxgalaxy: int option
    Cluster: int option
    Sector: int option
    Wing: int option
}

type JobCategory = {
    Faction: string
    Tags: string // raw bracketed tag list, parsed on demand by Utilities.parseStringList
    Size: string option // ship_xl etc.
}

type JobLocation = {
    Class: string
    Macro: string option
    Faction: string option
    Relation: string option
    Comparison: string option
}

/// The <environment> element of a job. Source is the provider-parsed element: the
/// preferbuild writer diffs its attributes to edit only the flags that change.
type JobEnvironment = {
    Preferbuilding: bool option
    Buildatshipyard: bool
    Source: XmlSource
}

/// A job's <ship><select> criteria: which ShipDB (libraries/ships.xml) entries the
/// job may build. A ShipDB entry matches when the faction is in its faction list,
/// every select tag is among its tags, and the sizes agree.
type ShipSelect = {
    Faction: string // raw, may itself be a bracketed list in a few vanilla jobs
    Tags: string option // raw bracketed tag list
    Size: string option
}

/// A jobs.xml job entry (vanilla, core or DLC), flattened to the facts the job
/// processing logic reads.
type Job = {
    Id: string
    Name: string option // the job's name text reference, e.g. "{20204,3301}"
    Category: JobCategory option
    Quota: JobQuota
    Location: JobLocation
    Environment: JobEnvironment option
    ShipSelect: ShipSelect option // job.Ship.Select
    HasLoadoutQuality: bool // the job's <ship><loadout><quality> exists
    Task: string option // flattens job.Task.Task
    HasSubordinateModifier: bool // the job itself is an escort/subordinate
    SubordinateJobs: string[] option // the jobs of this job's escorts, if any
    Startactive: bool option
}

/// One equipment hardpoint on a ship hull, parsed from the ship's component
/// connections at load time.
type ShipEquipmentSlot = {
    Name: string
    Class: string // "weapon" | "turret" | "shield" | "engine" | "thruster"
    Size: string // small / medium / large / extralarge
    Group: string option
    Tags: Set<string>
}

/// An entry of the ShipDB (libraries/ships.xml plus DLC files): the selectable ship
/// kinds that job <select> criteria resolve against.
type ShipDbEntry = {
    Id: string
    Group: string option // the shipgroups.xml group its macro is drawn from
    Factions: string list
    Tags: string list
    Size: string option
}

/// A ship hull with its parsed equipment slots.
type ShipInfo = {
    Name: string
    MacroName: string
    Size: string // ship_s / ship_m / ship_l / ship_xl
    DLC: string
    Type: string
    Thruster: string // the thruster tag class the hull requires
    ComponentRef: string
    ComponentFile: string
    EquipmentSlots: ShipEquipmentSlot list
}

/// A piece of ship equipment (engine, shield, weapon, turret...).
type EquipmentInfo = {
    Name: string
    MacroName: string
    Class: string
    Size: string
    Tags: Set<string>
    ComponentName: string
}

/// Place a visual mining field region in a cluster map. The writer derives the
/// {Name}_connection / {Name}_macro element names from Name.
type RegionPlacement = {
    Name: string
    Cluster: string
    RegionRef: string
    Position: int * int * int
}

/// Grant one sector its X4 9.0 resource areas (the minable yields). State selects
/// which diff operation the writer emits; Areas are (composed sphere_* ref, amount).
type SectorResourceGrant = {
    State: MapDefaultsDatasetState
    Areas: (string * int) list
}

/// The four jobs of a builder-guard squad (economy safety B2).
type GuardRole =
    | GuardLead // the L destroyer leading the squad, patrolling home space
    | GuardL2 // the second L: the squad lives while the lead or the L2 lives
    | GuardMedium // the M escort wing
    | GuardSmall // the S fighter wing

/// A job's default order and its parameters (name, value).
type JobOrder = {
    Order: string
    Params: (string * string) list
}

/// A new builder-guard job, decided by X4.Safety (every behavioural field) and rendered
/// as-is by the jobs writer.
type GuardJob = {
    Id: string // atf_<faction>_guard_<lead|l2|m|s>
    Name: string // job name text reference: a same-select vanilla job's, else a generic role text
    Faction: string
    Role: GuardRole
    Startactive: bool // false: the job never runs on its own
    Order: JobOrder // the default order
    Tags: string // category tags
    Size: string // category size: ship_l / ship_m / ship_s
    Quota: JobQuota // every scope that is set is written
    Location: JobLocation
    BuildAtShipyard: bool
    Subordinate: bool // modifiers subordinate="true" (an escort job)
    Commandeerable: bool
    Select: ShipSelect
    LoadoutQuality: float // with variation 0 and quantity 1.0
    Subordinates: string list // the lead's escort jobs (assignment defence); empty for escorts
}

/// A change to a vanilla job, decided by the jobs logic and written by the data layer.
type JobDirective =
    /// Make the job's <quota> exactly these scaled quotas: galaxy (0 if absent) plus
    /// whichever of maxgalaxy/cluster/sector are set, nothing else (wing is dropped).
    /// The writer edits only the attributes that differ from vanilla, and writes
    /// nothing when none do.
    | ReplaceJobQuota of jobId: string * quota: JobQuota
    /// Force the job to be built at shipyards instead of spawning at game start.
    /// Carries the whole job: the writer sets preferbuilding/buildatshipyard on its
    /// existing <environment> (attribute edits against Environment.Source) or adds a
    /// fresh one.
    | SetPreferBuild of job: Job
    /// Set the job's <ship><loadout><quality> exact and variation exact (attribute
    /// edits against the vanilla element).
    | SetLoadoutQuality of jobId: string * quality: float * variation: float
    /// Add a brand new builder-guard job (all of them go into one <add sel="/jobs">).
    | AddGuardJob of job: GuardJob

/// One value the generated safety init MD writes into global.$ATF_Safety.
type SafetyValue =
    | SafetyTime of seconds: int // rendered as e.g. 180s
    | SafetyFloat of float
    | SafetyInt of int
    | SafetyIntList of int list
    | SafetyFactionList of string list // rendered as null-safe faction lookups

/// One tunable of global.$ATF_Safety: Key is the table key without the '$'.
type SafetyTunable = { Key: string; Value: SafetyValue }

/// A ring sector and its two ring neighbours (sector macros).
type RingTriple = {
    Sector: string
    Previous: string
    Next: string
}

/// The job ids of one faction's builder-guard squad, as $ATF_Safety.$GuardJobs sees them.
type GuardSquadJobs = {
    Faction: string
    Lead: string
    L2: string
    Medium: string
    Small: string
}

/// A faction's NPC builder job ids, as $ATF_Safety.$CVJobs sees them (F2 spawns from these).
type FactionCVJobs = { Faction: string; Jobs: string list }

/// Everything md/atf_safety_init.xml writes, decided by X4.Safety. Every faction the init
/// names is looked up null-safe (@faction.x), so a missing DLC drops only its own entries.
type SafetyInitDirective = {
    Tunables: SafetyTunable list
    RingTriples: RingTriple list
    GuardSquads: GuardSquadJobs list
    CVJobs: FactionCVJobs list
}

/// The Xenon station templates (mod_templates/object_templates.xml) that vanilla
/// stations get replaced with.
type XenonStationKind =
    | XenonShipyardStation
    | XenonWharfStation
    | XenonDefenceStation

/// What happens to a vanilla station the mod doesn't leave alone.
type StationAction =
    | RemoveOriginal
    | MoveOriginalTo of sector: string // <replace> ops retargeting its location (macro, and class unless already 'sector')

/// The mod's decision for one vanilla god station.
type StationDirective = {
    Original: GodStation
    Replacement: XenonStationKind option // Xenon station placed at the original's location; None in neutral clusters
    Action: StationAction
}

/// A gate bastion station: the faction's defence station god entry cloned to a new
/// id/location, pointed at a stacked bastion construction plan.
type BastionStation = {
    BasedOn: GodStation
    Id: string
    ZoneClass: string
    ZoneName: string
    Position: Position
    PlanId: string // the atf_bastion_* construction plan to build
    // Explicit <loadout><level> to write on the station; None inherits whatever the
    // cloned god entry carried (usually nothing - the game's sparse default fit).
    LoadoutLevel: float option
}

/// A new Xenon station placed from a template at a specific location.
type XenonTemplateStation = {
    Kind: XenonStationKind
    LocationClass: string
    LocationMacro: string
}

/// A new Xenon solar power plant product at a specific location.
type XenonSolarProduct = {
    LocationClass: string
    LocationMacro: string
}

/// Replace a vanilla product's quota in god.xml.
type ProductDirective = {
    ProductId: string
    QuotaType: string // "galaxy"
    Quota: int
}

/// A stacked bastion construction plan to generate into constructionplans.xml.
type BastionPlanDirective = {
    NewId: string
    SourcePlanId: string
    SourcePlan: XmlSource // the vanilla defence <plan> element (via X4.Data.Plans.loadDefencePlan)
    DlcPatch: (string * string) option
    // Initial repair drones written into the plan's first entry (0 = none). Only set
    // for PlanLoadoutFactions plans: a plan loadout carries no units, and no god
    // <loadout> level applies to fill them in.
    RepairDrones: int
}

/// One <macros> line of a custom loadout: equipment mounted on a named slot.
type LoadoutMacroLine = {
    Class: string // element name: engine / shield / weapon / ...
    SlotName: string // the hardpoint connection name (path="../{SlotName}")
    Macro: string // the equipment macro to mount
}

/// One <groups> line of a custom loadout: equipment applied to a slot group.
type LoadoutGroupLine = {
    TagName: string // element name: turrets / shields / ...
    Macro: string
    Group: string
    Exact: int option // exact="{n}" attribute when the group has more than one slot
}

/// A complete hand-built ship loadout (Boron/Terran L-XL cases the game can't
/// generate well itself).
type ShipLoadout = {
    Id: string
    ShipMacro: string
    Macros: LoadoutMacroLine list
    Groups: LoadoutGroupLine list
    ThrusterMacro: string
}

/// An abandoned (claimable) ship to place in the galaxy.
type AbandonedShip = {
    Macro: string
    Sector: string
    PositionKm: int * int * int
    RotationDeg: int * int * int
    Loadout: ShipLoadout option // None = the game generates the loadout itself
}
