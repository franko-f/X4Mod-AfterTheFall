#!/usr/bin/env python3
"""Lint MD files for two engine rules the XSD cannot check (both found in the first in-game run).

1. A cue whose conditions are all non-event (check_value, check_age, ...) must be polled
   (checkinterval or checktime); otherwise the game logs "Found non-event condition ...,
   event condition required!" and the cue never runs.
2. Sub-cues are enabled when the parent cue starts waiting on its <delay>, not after its
   actions run. A sub-cue with no event condition under a parent that has a <delay> will run
   before the parent's actions have set anything up.

Usage: lint_md.py FILE.xml [...]   exit code 1 if anything is found.
"""
import re
import sys
import xml.etree.ElementTree as ET


def is_event(el):
    tag = el.tag
    if tag.startswith("event_"):
        return True
    if tag in ("check_any", "check_all"):
        return any(is_event(c) for c in el)
    return False


def lint(path):
    problems = []
    root = ET.parse(path).getroot()
    parent_of = {c: p for p in root.iter() for c in p}
    for cue in root.iter("cue"):
        if cue.get("ref"):
            continue
        name = cue.get("name")
        cond = cue.find("conditions")
        has_event = cond is not None and any(is_event(c) for c in cond)
        polled = cue.get("checkinterval") or cue.get("checktime")
        if cond is not None and len(cond) and not has_event and not polled:
            problems.append(f"{name}: value-only conditions without checkinterval (rule 1)")
        # rule 2: parent is the cue that owns the <cues> element holding this cue
        holder = parent_of.get(cue)
        parent = parent_of.get(holder) if holder is not None and holder.tag == "cues" else None
        if parent is not None and parent.tag == "cue" and parent.find("delay") is not None:
            if not has_event and not polled:
                problems.append(f"{name}: sub-cue of delayed cue {parent.get('name')} without an event "
                                f"condition or polling; it runs before the parent's actions (rule 2)")
    # rule 3: X4 rejects '@(' ("'@' must be followed by a property lookup") at load; in an aiscript
    # condition that silently breaks the whole handler. Vanilla's '@(...).prop' form is allowed.
    for el in root.iter():
        for attr, val in el.attrib.items():
            for m in re.finditer(r"@\s*\(", val):
                close, depth = None, 0
                for i in range(m.end() - 1, len(val)):
                    depth += {"(": 1, ")": -1}.get(val[i], 0)
                    if depth == 0:
                        close = i
                        break
                if close is None or not val[close + 1:close + 2] == ".":
                    problems.append(f"<{el.tag} {attr}>: '@(' not followed by a property lookup (rule 3): {val[:80]}")
    return problems


def main():
    bad = 0
    for path in sys.argv[1:]:
        for p in lint(path):
            print(f"{path}: {p}")
            bad += 1
    print(f"{bad} problem(s)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
