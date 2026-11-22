#!/usr/bin/env python3
"""Look inside an X4 savegame for what is really built and fitted at each station.

Usage: analyse_save.py SAVE.xml.gz [--out DIR] [--assets GAMEROOT]

Streams the save (gzip or plain XML; saves are large, so nothing is loaded whole). For every station:
  - attributes (code, owner, macro, id) and its god entry (<source class="godstation" entry="...">);
    bastions are god entries containing '_bastion_'
  - modules = the station's direct child components (not ships), their count and heights
    (offset/position y): a stacked bastion has a second copy one plan-height up
  - construction sequence entry count
  - loadout: turret and shield slots of every built module (read from the game's asset files under
    GAMEROOT, base game and DLC extensions) against the turrets and shields actually fitted, split by
    size; and the station's drones (<ammunition><unit macro exact>) by type

GAMEROOT defaults to ../X4_unpacked_data/9.0 next to this script (the unpacked game files).
Writes DIR/save_stations.csv, DIR/save_report.md and DIR/first_bastion.xml. DIR defaults to the
save's folder.
"""

import collections
import glob
import gzip
import os
import re
import statistics
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
SIZES = ("small", "medium", "large", "extralarge")
SIZE_CODE = {"small": "S", "medium": "M", "large": "L", "extralarge": "XL"}
NOT_MODULES = {"controlroom", "computer", "npc", "room", "dockingbay", "buildstorage", "storage_cargo"}


class Slots:
    """Turret/shield slot counts per module macro, from the unpacked game assets."""

    def __init__(self, root):
        self.root = root
        self.macros, self.components = {}, {}
        for idx in [os.path.join(root, "index")] + glob.glob(os.path.join(root, "extensions", "*", "index")):
            for name, table in (("macros.xml", self.macros), ("components.xml", self.components)):
                p = os.path.join(idx, name)
                if os.path.exists(p):
                    for e in ET.parse(p).getroot().iter("entry"):
                        table[e.get("name").lower()] = e.get("value").replace("\\", "/")
        self.cache = {}

    def _file(self, value):
        p = os.path.join(self.root, value)
        return p if p.endswith(".xml") else p + ".xml"

    def of(self, macro):
        """{('turret','L'): n, ('shield','M'): n, ...} for a module macro, or None if unknown."""
        if macro in self.cache:
            return self.cache[macro]
        res = None
        mv = self.macros.get((macro or "").lower())
        if mv and os.path.exists(self._file(mv)):
            ref = ET.parse(self._file(mv)).getroot().find(".//component")
            cv = self.components.get((ref.get("ref") if ref is not None else "").lower())
            if cv and os.path.exists(self._file(cv)):
                res = collections.Counter()
                for conn in ET.parse(self._file(cv)).getroot().iter("connection"):
                    tags = (conn.get("tags") or "").split()
                    kind = "turret" if "turret" in tags else "shield" if "shield" in tags else None
                    size = next((s for s in SIZES if s in tags), None)
                    if kind and size:
                        res[(kind, SIZE_CODE[size])] += 1
        self.cache[macro] = res
        return res


def size_of(macro):
    m = re.search(r"_(xs|s|m|l|xl)_", macro or "")
    return m.group(1).upper() if m else "?"


def offset_y(comp):
    pos = comp.find("offset/position")
    if pos is None:
        return 0.0 if comp.find("offset") is not None else None
    try:
        return float(pos.get("y", "0"))
    except ValueError:
        return None


def analyse_station(st, seen_tags, slots):
    info = {k: st.get(k, "") for k in ("id", "code", "owner", "macro", "knownname")}
    src = st.find("source")
    info["godentry"] = src.get("entry", "") if src is not None else ""
    for el in st.iter():
        seen_tags[el.tag] += 1
    # modules: direct child components of the station
    mods = []
    conns = st.find("connections")
    for conn in (conns if conns is not None else []):
        for comp in conn.findall("component"):
            cls = comp.get("class", "")
            if cls in NOT_MODULES or cls.startswith("ship"):
                continue
            mods.append(comp)
    ys = [y for y in (offset_y(m) for m in mods) if y is not None]
    seq = st.find(".//construction/sequence")
    # slots vs fitted, per built module
    slot_tot, unknown = collections.Counter(), collections.Counter()
    fitted = collections.Counter()
    turret_mix, shield_mix = collections.Counter(), collections.Counter()
    for m in mods:
        s = slots.of(m.get("macro"))
        if s is None:
            unknown[m.get("macro")] += 1
        else:
            slot_tot.update(s)
        for c in m.iter("component"):
            cls = c.get("class", "")
            if cls in ("turret", "missileturret"):  # missile turrets are their own class in the save
                fitted[("turret", size_of(c.get("macro")))] += 1
                turret_mix[c.get("macro")] += 1
            elif cls == "shieldgenerator":
                fitted[("shield", size_of(c.get("macro")))] += 1
                shield_mix[c.get("macro")] += 1
    # drones: the station's own <ammunition> (not a docked ship's)
    # (the <ammunition> element can sit below non-component elements, never below another component)
    units = collections.Counter()

    def station_units(el):
        for child in el:
            if child.tag == "component":
                continue
            if child.tag == "ammunition":
                for u in child.iter("unit"):
                    units[u.get("macro", "").replace("ship_gen_", "").replace("_01_a_macro", "")] += int(u.get("exact", "1"))
            else:
                station_units(child)

    station_units(st)
    info.update(
        bastion="_bastion_" in info["godentry"],
        nmodules=len(mods),
        ndefence=sum(1 for m in mods if m.get("class") == "defencemodule"),
        ymin=min(ys) if ys else "",
        ymax=max(ys) if ys else "",
        above500=sum(1 for y in ys if y > 500),
        seq_entries=len(seq) if seq is not None else "",
        **{f"slots_{k}_{z}": slot_tot[(k, z)] for k in ("turret", "shield") for z in ("M", "L")},
        **{f"fitted_{k}_{z}": fitted[(k, z)] for k in ("turret", "shield") for z in ("M", "L")},
        unknown_modules=";".join(f"{k}x{v}" for k, v in unknown.items()),
        drones=";".join(f"{k}={v}" for k, v in sorted(units.items())),
        turrets=";".join(f"{k}x{v}" for k, v in turret_mix.most_common()),
        shields=";".join(f"{k}x{v}" for k, v in shield_mix.most_common()),
    )
    info["_units"] = units
    return info


def pct(a, b):
    return f"{100.0 * a / b:.0f} %" if b else "-"


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    path = args[0]
    outdir = args[args.index("--out") + 1] if "--out" in args else os.path.dirname(os.path.abspath(path))
    root = args[args.index("--assets") + 1] if "--assets" in args else os.path.join(HERE, "..", "X4_unpacked_data", "9.0")
    os.makedirs(outdir, exist_ok=True)
    slots = Slots(root)
    opener = gzip.open if path.endswith(".gz") else open
    rows, seen_tags = [], collections.Counter()
    first_bastion_written = False
    stack, station_depth = [], 0
    with opener(path, "rb") as f:
        for ev, el in ET.iterparse(f, events=("start", "end")):
            if ev == "start":
                stack.append(el)
                if el.tag == "component" and el.get("class") == "station":
                    station_depth += 1
                continue
            stack.pop()
            if el.tag == "component" and el.get("class") == "station":
                station_depth -= 1
                info = analyse_station(el, seen_tags, slots)
                rows.append(info)
                if info["bastion"] and not first_bastion_written:
                    ET.ElementTree(el).write(os.path.join(outdir, "first_bastion.xml"), encoding="unicode")
                    first_bastion_written = True
                drop = True
            else:
                drop = station_depth == 0 and len(stack) > 1
            if drop:
                el.clear()
                if stack:
                    try:
                        stack[-1].remove(el)
                    except ValueError:
                        pass

    cols = ["id", "code", "owner", "macro", "godentry", "bastion", "nmodules", "ndefence", "ymin", "ymax", "above500",
            "seq_entries", "slots_turret_M", "fitted_turret_M", "slots_turret_L", "fitted_turret_L",
            "slots_shield_M", "fitted_shield_M", "slots_shield_L", "fitted_shield_L", "drones", "turrets", "shields",
            "unknown_modules"]
    with open(os.path.join(outdir, "save_stations.csv"), "w", encoding="utf-8") as f:
        f.write("#cols;" + ";".join(cols) + "\n")
        for r in rows:
            f.write(";".join(str(r[c]).replace(";", ",") if c in ("drones", "turrets", "shields", "unknown_modules")
                             else str(r[c]) for c in cols) + "\n")

    def group(r):
        if r["bastion"]:
            return "bastion"
        if "defence" in r["godentry"] and r["owner"] not in ("xenon", "khaak"):
            return "vanilla defence"
        return None

    L = ["# Savegame station report", "", f"Save: `{path}`", "",
         f"Stations: {len(rows)}; bastions (god entry contains '_bastion_'): {sum(1 for r in rows if r['bastion'])}.", ""]
    b = [r for r in rows if r["bastion"]]
    by = collections.defaultdict(list)
    for r in b:
        by[r["owner"]].append(r)
    vals = lambda rs, c: ", ".join(sorted({str(r[c]) for r in rs}, key=lambda v: (len(v), v)))
    if b:
        L += ["## Bastions: modules built vs construction sequence", "",
              "| owner | bastions | modules | sequence entries | defence modules | modules > 500 m up | height range |",
              "|---|---|---|---|---|---|---|"]
        for o, rs in sorted(by.items()):
            yr = [r for r in rs if r["ymin"] != ""]
            hr = f"{min(r['ymin'] for r in yr):.0f} .. {max(r['ymax'] for r in yr):.0f}" if yr else "-"
            L.append(f"| {o} | {len(rs)} | {vals(rs, 'nmodules')} | {vals(rs, 'seq_entries')} | {vals(rs, 'ndefence')} | "
                     f"{vals(rs, 'above500')} | {hr} |")
        bad = [r for r in b if str(r["nmodules"]) != str(r["seq_entries"])]
        L += ["", f"Bastions whose module count differs from their sequence: {len(bad)}.", ""]

    for title, grp in (("Bastions", "bastion"), ("Vanilla defence stations (god entries named *defence*)", "vanilla defence")):
        gr = [r for r in rows if group(r) == grp]
        if not gr:
            continue
        g_by = collections.defaultdict(list)
        for r in gr:
            g_by[r["owner"]].append(r)
        L += [f"## {title}: turrets and shields fitted / slots", "",
              "| owner | n | turret M | turret L | shield M | shield L | unknown modules |", "|---|---|---|---|---|---|---|"]
        for o, rs in sorted(g_by.items()):
            cells = []
            for k, z in (("turret", "M"), ("turret", "L"), ("shield", "M"), ("shield", "L")):
                fs, ss = sum(r[f"fitted_{k}_{z}"] for r in rs), sum(r[f"slots_{k}_{z}"] for r in rs)
                cells.append(f"{fs}/{ss} ({pct(fs, ss)})")
            unk = sorted({u for r in rs for u in r["unknown_modules"].split(";") if u})
            L.append(f"| {o} | {len(rs)} | " + " | ".join(cells) + f" | {', '.join(unk)[:60] or '-'} |")
        L += ["", "Drones per station (median of each type):", "", "| owner | n | drones |", "|---|---|---|"]
        for o, rs in sorted(g_by.items()):
            kinds = sorted({k for r in rs for k in r["_units"]})
            med = ", ".join(f"{k} {statistics.median(r['_units'].get(k, 0) for r in rs):.0f}" for k in kinds)
            L.append(f"| {o} | {len(rs)} | {med or 'none'} |")
        L.append("")
        if grp == "bastion":
            L += ["Turret and shield types fitted on bastions:", "", "| owner | turrets | shields |", "|---|---|---|"]
            for o, rs in sorted(g_by.items()):
                tm, sm = collections.Counter(), collections.Counter()
                for r in rs:
                    for part in r["turrets"].split(";"):
                        if part:
                            k, _, v = part.rpartition("x")
                            tm[k.replace("_macro", "")] += int(v)
                    for part in r["shields"].split(";"):
                        if part:
                            k, _, v = part.rpartition("x")
                            sm[k.replace("_macro", "")] += int(v)
                L.append(f"| {o} | {', '.join(f'{k} {v}' for k, v in tm.most_common(4))} | "
                         f"{', '.join(f'{k} {v}' for k, v in sm.most_common(3))} |")
            L.append("")

    with open(os.path.join(outdir, "save_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))
    print(f"\nwrote {outdir}/save_stations.csv, save_report.md" + (", first_bastion.xml" if first_bastion_written else ""))


if __name__ == "__main__":
    main()
