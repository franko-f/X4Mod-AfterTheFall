module X4.WriteModfiles

open System.Xml.Linq
open X4.Utilities

let modOutDirectory = __SOURCE_DIRECTORY__ + "/mod/after_the_fall"

// Some factions are part of the core game, some are part of the DLC.
// Most of the time it's not important, but for some changes, like clusters, we need to be able to
// wrrite the output to the DLC specific extensions dir for it to work. This helps us discover which
// factions are part of which DLC when it comes to writing the output files in cases that it matters
let factionToDLCMap =
    Map [
        // Note: This is a list of 2 element tuples! fantomas removes
        // the explicit ';' I had at the end to make this clear.
        "argon", "core"
        "hatikvah", "core"
        "antigone", "core"
        "teladi", "core"
        "ministry", "core"
        "paranid", "core"
        "alliance", "core"
        "holyorder", "core"
        "split", "split"
        "freesplit", "split"
        "terran", "terran"
        "pioneers", "terran"
        "scavenger", "pirate"
        "loanshark", "pirate"
        "boron", "boron"
    ]

// find the DLC that this faction is part of.
let factionDLC faction = factionToDLCMap.[faction]

// find the factions that are part of this DLC
let dlcFactions dlc =
    factionToDLCMap |> Map.filter (fun k v -> v = dlc) |> Map.keys |> List.ofSeq

// A list of all the DLC codes. eg, core, split, etc.
let dlcs = factionToDLCMap |> Map.values |> List.ofSeq |> List.distinct


// different DLC are referred by names such as 'split', 'terran', 'pirate', 'boron'
// This maps that code to the output directory in the mod for that DLC.
// Technically, this really isn't the map of DLCs, as it contains the core game as well,
// but hey, what you gonna do?
let DLCs =
    Map [
        "core", modOutDirectory
        "split", modOutDirectory + "/extensions/ego_dlc_split"
        "terran", modOutDirectory + "/extensions/ego_dlc_terran"
        "pirate", modOutDirectory + "/extensions/ego_dlc_pirate"
        "boron", modOutDirectory + "/extensions/ego_dlc_boron"
    ]

let getDLCOutDirectory (dlc: string) = DLCs.[dlc]

let getDLCFileName dlc filename =
    (getDLCOutDirectory dlc) + "/" + filename

let clean_mod_directory () =
    if System.IO.Directory.Exists(modOutDirectory) then
        try
            System.IO.Directory.Delete(modOutDirectory, true)
            printfn "Cleaned old mod directory: %s" modOutDirectory
        with ex ->
            printfn "Error cleaning mod directory: %s" ex.Message


// ==== The diff-operation vocabulary ====
// Every generated mod file is an X4 XML diff: a <diff> root holding add/replace/
// remove operations addressed by 'sel' XPath selectors. These helpers are the
// shared vocabulary the data-layer writers build their operations from.

/// An empty <diff> document root, ready for operations.
let newDiff () = new XElement(XName.Get "diff")

/// <add sel="...">children</add>
let addOp (sel: string) (children: XElement list) =
    new XElement(XName.Get "add", new XAttribute(XName.Get "sel", sel), children)

/// <replace sel="...">content</replace> - content may be an element or a plain value.
let replaceOp (sel: string) (content: obj) =
    new XElement(XName.Get "replace", new XAttribute(XName.Get "sel", sel), content)

/// <remove sel="..." />
let removeOp (sel: string) =
    new XElement(XName.Get "remove", new XAttribute(XName.Get "sel", sel))

/// <add sel="..." type="@name">value</add> - adds an attribute the selected element lacks.
let addAttributeOp (sel: string) (name: string) (value: string) =
    new XElement(
        XName.Get "add",
        new XAttribute(XName.Get "sel", sel),
        new XAttribute(XName.Get "type", "@" + name),
        value
    )

/// The attribute-level operations that turn the attributes of `current` (the vanilla
/// element `sel` selects) into `target`, touching nothing else: a replace of
/// sel/@name for each changed value, an add type="@name" for each missing one and,
/// with removeUnlisted, a remove of sel/@name for each attribute `target` doesn't
/// list. Empty when the element already matches, so no-op edits are never written.
/// Edits this narrow keep other mods' changes to the same element intact, where a
/// whole-element replace would silently revert them.
let attributeOps (sel: string) (current: XElement) (target: (string * string) list) (removeUnlisted: bool) = [
    for name, value in target do
        match current.Attribute(XName.Get name) with
        | null -> yield addAttributeOp sel name value
        | attribute when attribute.Value = value -> ()
        | _ -> yield replaceOp $"{sel}/@{name}" value

    if removeUnlisted then
        for attribute in current.Attributes() do
            let name = attribute.Name.LocalName

            if not (List.exists (fun (listed, _) -> listed = name) target) then
                yield removeOp $"{sel}/@{name}"
]


// The output trees are assembled from many sources - interpolated string templates,
// provider-parsed vanilla clones, hand written seed files and code built elements -
// each dragging its own whitespace into the tree, which used to give the output files
// a patchwork of formatting styles. Strip every whitespace-only text node so the
// XmlWriter is free to indent the whole document uniformly when it saves.
let private stripWhitespaceTextNodes (xml: XElement) =
    xml.DescendantNodes()
    |> Seq.filter (fun node ->
        match node with
        | :? XText as text -> node.NodeType = System.Xml.XmlNodeType.Text && System.String.IsNullOrWhiteSpace text.Value
        | _ -> false)
    |> Seq.toList // materialise before mutating the tree we're iterating over
    |> List.iter (fun node -> node.Remove())

// Write our XML output to a directory called 'mod'. If the directrory doesn't exist, create it.
let write_xml_file (dlc: string) (filename: string) (xml: XElement) =
    let fullname = (getDLCFileName dlc filename)
    check_and_create_dir fullname
    stripWhitespaceTextNodes xml
    xml.Save(fullname)

let copy_templates_to_mod () =
    directoryCopy (__SOURCE_DIRECTORY__ + "/mod_xml") modOutDirectory true
    printfn "Templates copied to mod directory."

let copyFileToDlc dlc (filename: string) =
    let fullname = (getDLCFileName dlc filename)
    check_and_create_dir fullname

    System.IO.File.Copy(__SOURCE_DIRECTORY__ + "/mod_xml/" + filename, fullname, true)
    |> ignore

    printfn "Copied %s to mod directory." filename

let copyFileToAllDLCs (filename: string) =
    for dlc in dlcs do
        copyFileToDlc dlc filename
        printfn "Copied %s to mod directory." filename


// ==== Release zip ====
// The packaged mod, ready to upload: mod/after_the_fall-9.0_v<version>.zip with the
// after_the_fall/ folder at the zip root (the layout of the earlier releases), minus
// dotfiles (.DS_Store and friends). Entries are sorted and stamped with the
// content.xml date, so the same output always gives the same zip bytes.

/// content.xml's version="310" read as a release number: "3.1.0" (the last two digits
/// are minor and patch, the rest is the major).
let releaseVersion (contentVersion: string) =
    let digits = contentVersion.Trim()

    if digits.Length < 3 || not (Seq.forall System.Char.IsDigit digits) then
        failwith $"content.xml version {contentVersion} is not a number of at least three digits"

    $"{int digits.[.. digits.Length - 3]}.{digits.[digits.Length - 2]}.{digits.[digits.Length - 1]}"

let writeReleaseZip () =
    let content = XDocument.Load(modOutDirectory + "/content.xml").Root
    let version = releaseVersion (content.Attribute(XName.Get "version").Value)

    let stamp =
        match content.Attribute(XName.Get "date") with
        | null -> System.DateTimeOffset(2026, 1, 1, 0, 0, 0, System.TimeSpan.Zero)
        | date ->
            System.DateTimeOffset.ParseExact(date.Value, "yyyy-MM-dd", System.Globalization.CultureInfo.InvariantCulture)

    let modDirectory = System.IO.DirectoryInfo(modOutDirectory)
    let rootName = modDirectory.Name // after_the_fall
    let zipPath = System.IO.Path.Combine(modDirectory.Parent.FullName, $"{rootName}-9.0_v{version}.zip")

    let isHidden (relative: string) =
        relative.Split('/') |> Array.exists (fun part -> part.StartsWith ".")

    let relative (path: string) =
        System.IO.Path.GetRelativePath(modDirectory.FullName, path).Replace('\\', '/')

    // (entry name, Some file path | None for a directory), sorted by entry name
    let entries =
        [
            yield rootName + "/", None
            for directory in modDirectory.EnumerateDirectories("*", System.IO.SearchOption.AllDirectories) do
                let name = relative directory.FullName
                if not (isHidden name) then
                    yield $"{rootName}/{name}/", None
            for file in modDirectory.EnumerateFiles("*", System.IO.SearchOption.AllDirectories) do
                let name = relative file.FullName
                if not (isHidden name) then
                    yield $"{rootName}/{name}", Some file.FullName
        ]
        |> List.sortWith (fun (a, _) (b, _) -> System.String.CompareOrdinal(a, b))

    use stream = new System.IO.FileStream(zipPath, System.IO.FileMode.Create)
    use zip = new System.IO.Compression.ZipArchive(stream, System.IO.Compression.ZipArchiveMode.Create)

    for name, source in entries do
        let entry = zip.CreateEntry(name, System.IO.Compression.CompressionLevel.Optimal)
        entry.LastWriteTime <- stamp

        match source with
        | None -> entry.ExternalAttributes <- (0o40755 <<< 16) ||| 0x10 // drwxr-xr-x, MS-DOS directory bit
        | Some path ->
            entry.ExternalAttributes <- 0o100644 <<< 16 // -rw-r--r--
            use input = System.IO.File.OpenRead path
            use output = entry.Open()
            input.CopyTo output

    printfn "Wrote release zip %s (%d entries)" zipPath (List.length entries)
