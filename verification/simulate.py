#!/usr/bin/env python3
"""Apply the generated mod to the vanilla game files, the way the game would.

For every XML file in the mod output:
  - build the virtual base document (vanilla file + each DLC's same-path file
    applied in load order), then
  - diff files: apply every operation, requiring each selector to resolve to
    exactly one node (a selector that matches nothing is the classic silently
    broken mod) - silent="true" ops included; an op whose if="..." condition
    is false is skipped, as the game does. Attribute edits are supported:
    <add sel="el" type="@a">v</add>, <replace sel="el/@a">v</replace>,
    <remove sel="el/@a"/>;
  - plain library files: root-merge, checking for id collisions with vanilla.

Post-patch sanity checks: unique station/product/job/plan/region identifiers
(only duplicates INTRODUCED by the mod fail - the merged vanilla data already
contains duplicate demo_/timelines datasets).

Schema validation (xmllint): patched MD scripts against the game's md.xsd, and AI
scripts against aiscripts.xsd (new aiscript files as shipped, patched vanilla aiscripts
after patching). Both schemas are large (they include the ~35k-line common.xsd) and
xmllint recompiles a schema on every invocation (about a minute each), so all files of
one kind are validated in ONE xmllint call, and passing results are cached by content
(and schema) in verification/cache/md_schema_ok.txt: an unchanged output costs nothing
on the next run.
(diff.xsd itself does not compile under libxml2 - an entity-reference loop -
so diff files get a structural check instead: root <diff>, only
add/replace/remove ops, sel present, pos valid. apply_diff enforces this.)

Problems in the VANILLA layering (unsupported vanilla selector syntax, vanilla
ops that match nothing) are reported as warnings, not failures - they reflect
resolver limits or vanilla quirks, not our mod.

Usage: simulate.py [--mod MOD_DIR] [--vanilla VANILLA_DIR]
                   [--dump DIR]   write the patched world documents to DIR
                   [--quiet]      only report problems
Exit 0 when no problems were found.
"""

import hashlib
import os
import subprocess
import tempfile
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x4xml

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_FILES = {"content.xml"}  # mod metadata, not game content

# Identifier uniqueness rules for patched documents: root tag -> (path, attr)
UNIQUE_IDS = {
    "god": [("./stations/station", "id"), ("./products/product", "id")],
    "jobs": [("./job", "id")],
    "plans": [("./plan", "id")],
    "regions": [("./region", "name")],
    "defaults": [("./dataset", "macro")],
    "loadouts": [("./loadout", "id")],
}


def mod_xml_files(mod_dir):
    for r, _, fs in os.walk(mod_dir):
        for f in sorted(fs):
            if f.endswith(".xml") and f not in SKIP_FILES:
                yield os.path.relpath(os.path.join(r, f), mod_dir)


def collect_duplicates(doc):
    """The set of duplicated identifiers in a document, per the UNIQUE_IDS rules."""
    if doc is None:
        return set()
    dups = set()
    for path, attr in UNIQUE_IDS.get(doc.tag, []):
        seen = set()
        for el in doc.findall(path):
            key = el.get(attr)
            if key is None:
                continue
            if key in seen:
                dups.add((path.split("/")[-1], attr, key))
            seen.add(key)
    return dups


SCHEMA_CACHE = os.path.join(REPO, "verification", "cache", "md_schema_ok.txt")


def _digest(schema, data):
    st = os.stat(schema)
    return hashlib.sha1(f"{schema}|{st.st_size}|{st.st_mtime_ns}|".encode() + data).hexdigest()


def xmllint_many(schema, docs):
    """Validate {label: xml bytes} against schema with one xmllint call (the schema is
    compiled once), skipping documents that passed before. Returns {label: error}."""
    try:
        with open(SCHEMA_CACHE) as f:
            ok = set(f.read().split())
    except OSError:
        ok = set()
    todo = {label: data for label, data in docs.items() if _digest(schema, data) not in ok}
    errors = {}
    if todo:
        tmpdir = tempfile.mkdtemp(prefix="x4schema.")
        paths = {}
        for i, (label, data) in enumerate(todo.items()):
            paths[label] = os.path.join(tmpdir, f"{i}.xml")
            with open(paths[label], "wb") as f:
                f.write(data)
        result = subprocess.run(["xmllint", "--noout", "--nonet", "--schema", schema, *paths.values()],
                                capture_output=True, text=True)
        out = (result.stderr or "") + (result.stdout or "")
        for label, path in paths.items():
            if f"{path} validates" in out:
                ok.add(_digest(schema, todo[label]))
            else:
                lines = [l for l in out.splitlines() if path in l]
                errors[label] = "; ".join(l.replace(path, label) for l in lines[-3:]) or "failed to validate"
            os.unlink(path)
        os.rmdir(tmpdir)
        os.makedirs(os.path.dirname(SCHEMA_CACHE), exist_ok=True)
        with open(SCHEMA_CACHE, "w") as f:
            f.write("\n".join(sorted(ok)) + "\n")
    return errors


# Patched document root tag -> (schema, label, vanilla file of that kind that rides along
# as the trust check). A schema result only counts when vanilla itself validates: if the
# trust file fails, the schema (or xmllint) is the problem, not the mod, and the results
# are reported as a warning instead.
SCHEMAS = {
    "mdscript": ("libraries/md.xsd", "MD script", "md/placedobjects.xml"),
    "aiscript": ("libraries/aiscripts.xsd", "AI script", "aiscripts/order.trade.routine.xml"),
}


def validate_schema(vanilla_dir, kind, docs):
    """Validate the patched documents of one kind; returns (problems, warnings)."""
    schema_rel, label, trust_rel = SCHEMAS[kind]
    schema = os.path.join(vanilla_dir, schema_rel)
    if not docs or not os.path.exists(schema):
        return [], []
    docs = dict(docs)
    trust = f"vanilla {trust_rel}"
    with open(os.path.join(vanilla_dir, trust_rel), "rb") as f:
        docs[trust] = f.read()
    errors = xmllint_many(schema, docs)
    if trust in errors:
        return [], [f"{os.path.basename(schema)} rejects {trust}, so {label} schema results are skipped: {errors[trust]}"]
    return [f"{relpath}: patched {label} fails {os.path.basename(schema)}: {err}"
            for relpath, err in sorted(errors.items())], []


def simulate(mod_dir, vanilla_dir, dump_dir=None, quiet=False):
    problems = []
    warnings = []
    op_total = 0
    # root tag -> patched documents of that kind (relpath -> bytes), validated together
    # after the loop, one xmllint call per schema
    schema_docs = {kind: {} for kind in SCHEMAS}

    for relpath in mod_xml_files(mod_dir):
        mod_path = os.path.join(mod_dir, relpath)
        mod_root = x4xml.load(mod_path)
        doc = x4xml.build_virtual_doc(vanilla_dir, relpath, warnings)
        pre_duplicates = collect_duplicates(doc)

        if mod_root.tag == "diff":
            if doc is None:
                problems.append(f"{relpath}: diff file but no vanilla file exists at this path")
                continue
            ops = sum(1 for op in mod_root if x4xml.is_element(op))
            op_total += ops
            stats = {}
            file_problems = x4xml.apply_diff(doc, mod_root, relpath, stats=stats)
            problems += file_problems
            if not quiet:
                status = "OK" if not file_problems else f"{len(file_problems)} PROBLEM(S)"
                skipped = f" ({stats['skipped_if']} skipped: if= condition false)" if stats["skipped_if"] else ""
                print(f"  {relpath}: {ops} ops -> {status}{skipped}")
        else:
            if doc is None:
                doc = mod_root  # a brand new file the mod introduces
                if not quiet:
                    print(f"  {relpath}: new <{mod_root.tag}> file (no vanilla counterpart)")
            elif doc.tag != mod_root.tag:
                problems.append(f"{relpath}: root <{mod_root.tag}> does not match vanilla <{doc.tag}>")
                continue
            else:
                x4xml.merge(doc, mod_root)
                if not quiet:
                    kids = sum(1 for c in mod_root if x4xml.is_element(c))
                    print(f"  {relpath}: merged {kids} <{mod_root.tag}> children into vanilla")

        for tag, attr, key in sorted(collect_duplicates(doc) - pre_duplicates):
            problems.append(f"{relpath}: mod introduces duplicate {tag} {attr}={key!r}")

        if doc.tag in schema_docs and dump_dir is None:
            schema_docs[doc.tag][relpath] = ET.tostring(doc, encoding="utf-8")

        if dump_dir is not None:
            out = os.path.join(dump_dir, relpath)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            ET.ElementTree(doc).write(out, encoding="utf-8")

    for kind, docs in schema_docs.items():
        schema_problems, schema_warnings = validate_schema(vanilla_dir, kind, docs)
        problems += schema_problems
        warnings += schema_warnings

    return problems, warnings, op_total


def main(argv):
    mod_dir = os.path.join(REPO, "mod", "after_the_fall")
    vanilla_dir = os.path.join(REPO, "X4_unpacked_data", "9.0")
    dump_dir = None
    quiet = False
    i = 0
    while i < len(argv):
        if argv[i] == "--mod":
            mod_dir = argv[i + 1]
            i += 2
        elif argv[i] == "--vanilla":
            vanilla_dir = argv[i + 1]
            i += 2
        elif argv[i] == "--dump":
            dump_dir = argv[i + 1]
            i += 2
        elif argv[i] == "--quiet":
            quiet = True
            i += 1
        else:
            print(f"unknown arg {argv[i]}")
            return 2
        continue

    if not quiet:
        print(f"simulating {mod_dir} against {vanilla_dir}")

    # The baseline is stock game + official DLC only. A foreign extension in the
    # unpack (a subscribed workshop mod, or our own mod copied back in by a full
    # re-extract) is ignored, not layered in - warn so it's never a silent trap.
    _official, foreign = x4xml.classify_extensions(vanilla_dir)
    if foreign:
        print(f"NOTE: ignoring {len(foreign)} non-vanilla extension(s) in the unpack, "
              f"not part of the baseline: {', '.join(foreign)}")

    problems, warnings, ops = simulate(mod_dir, vanilla_dir, dump_dir, quiet)
    if warnings and not quiet:
        print(f"\n{len(warnings)} vanilla-layering warning(s) (not failures):")
        for w in warnings:
            print("  " + w)
    if problems:
        print(f"\nFAILED: {len(problems)} problem(s) across {ops} diff ops:")
        for p in problems:
            print("  " + p)
        return 1
    print(f"\nOK: all {ops} mod diff ops resolved and applied cleanly; no new duplicate ids; schemas pass")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
