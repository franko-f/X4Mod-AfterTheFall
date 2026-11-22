#!/usr/bin/env python3
"""Summarise the repair drone probe (probes/atf_probe_repairdrones).

Usage: analyse_repairdrones.py LOGDIR [--out report.md]
  LOGDIR is the game's logs/atf_probe_repairdrones folder (or a copy of it).

Stations are grouped as:
  bastion  god entry id contains '_bastion_' (the stations After the Fall places at unsafe gates)
  defence  any other non-Xenon station planned as a defence station (vanilla defence platforms)
  xenon defence  Xenon/Kha'ak defence stations (their own loadout rules give many repair drones)
  other    everything else
"""

import collections
import statistics
import sys

from analyse import num, quantile, read, truthy


def group(row):
    if "_bastion_" in (row.get("godentry") or ""):
        return "bastion"
    if truthy(row.get("planneddefence")):
        return "xenon defence" if row.get("owner") in ("xenon", "khaak") else "defence"
    return "other"


def stats_line(name, rows):
    rep = [num(r["repair"], 0) for r in rows]
    cap = [num(r["unitsmax"], 0) for r in rows]
    zero = sum(1 for x in rep if x == 0)
    return (f"| {name} | {len(rows)} | {zero} | {statistics.median(rep):.0f} | {min(rep):.0f} | "
            f"{max(rep):.0f} | {statistics.median(cap):.0f} |")


def main():
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    logdir, out = args[0], None
    if "--out" in args:
        out = args[args.index("--out") + 1]
    rows = read(logdir, "repairdrones.csv")
    L = ["# Repair drone probe report", "", f"Source: `{logdir}`", ""]
    if not rows:
        L.append("No rows in repairdrones.csv (was the game started with -scriptlogfiles?).")
    else:
        snaps = sorted({(int(num(r["session"], 0)), int(num(r["snap"], 0))) for r in rows})
        by_snap = collections.defaultdict(list)
        for r in rows:
            by_snap[(int(num(r["session"], 0)), int(num(r["snap"], 0)))].append(r)

        first, last = snaps[0], snaps[-1]
        for label, key in (("First snapshot", first), ("Latest snapshot", last)):
            srows = by_snap[key]
            L += [f"## {label} (session {key[0]}, snap {key[1]}, game time {srows[0]['time']})", "",
                  "| group | stations | with 0 repair drones | median repair | min | max | median unit capacity |",
                  "|---|---|---|---|---|---|---|"]
            for g in ("bastion", "defence", "xenon defence", "other"):
                grows = [r for r in srows if group(r) == g]
                if grows:
                    L.append(stats_line(g, grows))
            L.append("")

        # Bastions in detail at the first snapshot: where the drones come from
        b0 = [r for r in by_snap[first] if group(r) == "bastion"]
        if b0:
            L += ["## Bastions at the first snapshot, by owner", "",
                  "| owner | bastions | loadout level (median) | units max | repair | defence | transport | build |",
                  "|---|---|---|---|---|---|---|---|"]
            by_owner = collections.defaultdict(list)
            for r in b0:
                by_owner[r["owner"]].append(r)
            for owner, orows in sorted(by_owner.items()):
                med = lambda c: statistics.median([num(r[c], 0) for r in orows])
                L.append(f"| {owner} | {len(orows)} | {med('loadoutlevel'):.2f} | {med('unitsmax'):.0f} | "
                         f"{med('repair'):.0f} | {med('defence'):.0f} | {med('transport'):.0f} | {med('build'):.0f} |")
            L.append("")
            mk2 = sum(num(r["repairmk2"], 0) for r in b0)
            L += [f"Repair drones above mk1 on bastions: {mk2:.0f}.", ""]

            # Modules actually built vs the plan. A bastion plan stacks copies of the faction's
            # defence plan, so it should have a multiple of the vanilla module count.
            L += ["## Bastion modules built vs construction sequence", "",
                  "| owner | modules built | sequence entries | planned entries |", "|---|---|---|---|"]
            for owner, orows in sorted(by_owner.items()):
                vals = lambda c: sorted({r.get(c, "") or "-" for r in orows})
                L.append(f"| {owner} | {', '.join(vals('nmodules'))} | {', '.join(vals('seqentries'))} | "
                         f"{', '.join(vals('plannedentries'))} |")
            L += ["", "Sequence columns are blank for logs from before they were added.", ""]

        # Bastions over time: are lost repair drones replaced?
        track = collections.defaultdict(list)
        for key in snaps:
            for r in by_snap[key]:
                if group(r) == "bastion":
                    track[r["godentry"]].append((key, num(r["repair"], 0), num(r["lastattack"], -1), r["time"]))
        if track and len(snaps) > 1:
            lost = rose = 0
            examples = []
            for gid, seq in track.items():
                counts = [c for _, c, _, _ in seq]
                drops = sum(1 for a, b in zip(counts, counts[1:]) if b < a)
                rises = sum(1 for a, b in zip(counts, counts[1:]) if b > a)
                lost += drops > 0
                rose += rises > 0
                if drops and len(examples) < 15:
                    examples.append((gid, counts))
            attacked = sum(1 for seq in track.values() if any(la is not None and la >= 0 for _, _, la, _ in seq))
            L += ["## Bastions over time", "",
                  f"Bastions tracked: {len(track)}; ever attacked (lastattack set): {attacked}.",
                  f"Bastions whose repair drone count fell at least once: {lost}; rose at least once: {rose}.",
                  "A count that falls and never rises means lost drones are not replaced.", ""]
            if examples:
                L += ["| bastion | repair drones per snapshot |", "|---|---|"]
                for gid, counts in examples:
                    L.append(f"| {gid} | {' > '.join(f'{c:.0f}' for c in counts)} |")
                L.append("")
            flying = [num(r["repairflying"], 0) for key in snaps for r in by_snap[key] if group(r) == "bastion"]
            L += [f"Bastion snapshots with repair drones flying: {sum(1 for f in flying if f > 0)} of {len(flying)} "
                  f"(p90 flying {quantile(flying, 0.9):.0f}).", ""]

    text = "\n".join(L) + "\n"
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
