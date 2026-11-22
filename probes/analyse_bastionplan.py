#!/usr/bin/env python3
"""Summarise the bastion plan probe (probes/atf_probe_bastionplan).

Usage: analyse_bastionplan.py LOGDIR [--out report.md]
  LOGDIR is the game's logs/atf_probe_bastionplan folder (or a copy of it).

Answers: does each bastion have both stacked copies of its defence plan? Compares, per owner,
bastions with vanilla defence stations on several independent counts.
"""

import collections
import sys

from analyse import num, read

COUNTS = ["mod_all", "find_modules", "find_defencemodules", "find_turrets", "mod_above500", "seq_entries",
          "planned_entries", "planned_maxstage", "hasstages", "hasfuturestage", "isbuilding", "waitres", "unitsmax"]


def group(r):
    g = r.get("godentry") or ""
    if "_bastion_" in g:
        return "bastion"
    return "xenon defence" if r.get("owner") in ("xenon", "khaak") else "defence"


def values(rows, c):
    vs = collections.Counter(r.get(c, "") for r in rows)
    return ", ".join(f"{v}" + (f" (x{n})" if len(vs) > 1 else "") for v, n in sorted(vs.items()))


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    d, out = args[0], (args[args.index("--out") + 1] if "--out" in args else None)
    st = read(d, "stations.csv")
    mods = read(d, "modules.csv")
    seq = read(d, "sequence.csv")
    L = ["# Bastion plan probe report", "", f"Source: `{d}`", ""]
    if not st:
        L.append("No rows in stations.csv (was the game started with -scriptlogfiles?).")
    else:
        snaps = sorted({(int(num(r["session"], 0)), int(num(r["snap"], 0))) for r in st})
        for key in (snaps[0], snaps[-1]) if len(snaps) > 1 else (snaps[0],):
            rows = [r for r in st if (int(num(r["session"], 0)), int(num(r["snap"], 0))) == key]
            L += [f"## Snapshot session {key[0]} snap {key[1]} (game time {rows[0]['time']})", ""]
            for g in ("bastion", "defence"):
                grows = [r for r in rows if group(r) == g]
                if not grows:
                    continue
                L += [f"### {g} ({len(grows)} stations)", "", "| owner | n | " + " | ".join(COUNTS) + " |",
                      "|---|---|" + "---|" * len(COUNTS)]
                by = collections.defaultdict(list)
                for r in grows:
                    by[r["owner"]].append(r)
                for o, rs in sorted(by.items()):
                    L.append(f"| {o} | {len(rs)} | " + " | ".join(values(rs, c) for c in COUNTS) + " |")
                L.append("")
        # verdict on the first snapshot
        rows = [r for r in st if (int(num(r["session"], 0)), int(num(r["snap"], 0))) == snaps[0]]
        b = [r for r in rows if group(r) == "bastion"]
        if b:
            stacked = sum(1 for r in b if num(r["mod_above500"], 0) > 0)
            seq_double = sum(1 for r in b if num(r["planned_entries"], 0) > num(r["mod_all"], 0))
            L += ["## Verdict (first snapshot)", "",
                  f"- Bastions with modules more than 500 m above the station origin: {stacked} of {len(b)}.",
                  f"- Bastions whose planned sequence has more entries than built modules: {seq_double} of {len(b)}.",
                  "- If both are 0, the second copy is neither built nor planned at that point in time. If the second "
                  "number is high, the full plan is known but only part is built (look at isbuilding/waitres and the "
                  "later snapshot). If the first is high, the earlier module count was simply wrong.", ""]
        # over time: did any bastion's module count change?
        if len(snaps) > 1:
            seqs = collections.defaultdict(list)
            for r in st:
                if group(r) == "bastion":
                    seqs[r["godentry"]].append(r["mod_all"])
            ch = {g: v for g, v in seqs.items() if len(set(v)) > 1}
            L += ["## Bastion module counts over time", "",
                  f"Bastions whose module count changed across {len(snaps)} snapshots: {len(ch)} of {len(seqs)}."]
            for g, v in list(ch.items())[:10]:
                L.append(f"- {g}: {' > '.join(v)}")
            L.append("")
        if mods:
            bm = [m for m in mods if "_bastion_" in (m.get("godentry") or "")]
            if bm:
                ys = sorted({round(num(m["y"], 0)) for m in bm})
                L += ["## Bastion module heights (all bastions, first snapshot of each session)", "",
                      f"Distinct module heights (m): {ys[:40]}{' ...' if len(ys) > 40 else ''}", ""]
                ex = bm[0]["station"]
                L += [f"Example bastion {ex} ({bm[0]['godentry']}):", "", "| i | macro | class | y | operational |", "|---|---|---|---|---|"]
                for m in [m for m in bm if m["station"] == ex]:
                    L.append(f"| {m['i']} | {m['macro']} | {m['class']} | {m['y']} | {m['operational']} |")
                L.append("")
        if seq:
            bs = [s for s in seq if "_bastion_" in (s.get("godentry") or "")]
            if bs:
                ex = bs[0]["station"]
                ent = [s for s in bs if s["station"] == ex]
                L += [f"Sequence entries of {ex}: planned {sum(1 for s in ent if s['which'] == 'planned')}, "
                      f"current {sum(1 for s in ent if s['which'] == 'current')}; stages "
                      f"{sorted({s['stage'] for s in ent})}.", ""]
    text = "\n".join(L) + "\n"
    if out:
        open(out, "w", encoding="utf-8").write(text)
        print(f"wrote {out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
