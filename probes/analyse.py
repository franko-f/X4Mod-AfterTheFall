#!/usr/bin/env python3
"""Summarise the ATF Phase 0 probe output (probes/README.md).

Usage: analyse.py LOGDIR [--out report.md]
  LOGDIR is the game's logs/atf_probes folder (or a copy of it).

Every CSV is ';'-separated. A line '#cols;a;b;c' sets the column names for the rows after it,
so files appended over several sessions parse correctly. Values written by the game may carry a
unit suffix (e.g. '12.5s'); num() strips it.
"""

import collections
import math
import os
import re
import statistics
import sys

RING = ["cluster_14_sector001_macro", "cluster_13_sector001_macro", "cluster_12_sector001_macro",
        "cluster_24_sector001_macro", "cluster_11_sector001_macro", "cluster_22_sector001_macro",
        "cluster_10_sector001_macro", "cluster_18_sector001_macro", "cluster_09_sector001_macro",
        "cluster_34_sector001_macro", "cluster_08_sector001_macro", "cluster_29_sector001_macro"]
XENON = {"xenon", "khaak"}


def expected_triples():
    out = set()
    for i, b in enumerate(RING):
        p, n = RING[i - 1], RING[(i + 1) % len(RING)]
        out.add((p, b, n))
        out.add((n, b, p))
    return out


def read(logdir, name):
    path = os.path.join(logdir, name)
    rows, cols = [], None
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n\r")
            if not line:
                continue
            if line.startswith("#cols;"):
                cols = line.split(";")[1:]
                continue
            if cols is None or line.startswith("#"):
                continue
            vals = line.split(";")
            rows.append(dict(zip(cols, vals + [""] * (len(cols) - len(vals)))))
    return rows


def num(v, default=None):
    m = re.search(r"-?\d+(\.\d+)?([eE]-?\d+)?", v or "")
    return float(m.group(0)) if m else default


def truthy(v):
    return (v or "").strip().lower() in ("1", "true")


def pct(a, b):
    return f"{100.0 * a / b:.1f} %" if b else "n/a"


def quantile(xs, q):
    if not xs:
        return float("nan")
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


class Report:
    def __init__(self):
        self.lines = []

    def h(self, t):
        self.lines += ["", f"## {t}", ""]

    def p(self, t=""):
        self.lines.append(t)

    def table(self, head, rows):
        self.lines.append("| " + " | ".join(head) + " |")
        self.lines.append("|" + "---|" * len(head))
        for r in rows:
            self.lines.append("| " + " | ".join(str(x) for x in r) + " |")
        self.lines.append("")


def p1(R, d):
    rows = read(d, "p1_seeds.csv")
    R.h("P1 Seed hash (abs(seed) % 97 lt 24 = vanilla cohort)")
    if not rows:
        R.p("No data.")
        return
    last = max((r["session"], int(num(r["snap"], 0))) for r in rows)
    snap = [r for r in rows if (r["session"], int(num(r["snap"], 0))) == last and truthy(r["eligible"])]
    n = len(snap)
    buckets = collections.Counter(int(num(r["mod97"], 0)) for r in snap)
    exp = n / 97.0
    chi2 = sum((buckets.get(k, 0) - exp) ** 2 / exp for k in range(97)) if n else 0
    nv = sum(1 for r in snap if truthy(r["vanillacohort"]))
    R.p(f"Latest snapshot (session {last[0]}, snap {last[1]}): {n} eligible traders/miners, "
        f"vanilla cohort {nv} ({pct(nv, n)}; target 24.7 %).")
    R.p(f"Chi-square over 97 buckets = {chi2:.1f} (df 96; 5 % critical value ~ 119.9, 1 % ~ 129.2). "
        f"{'Looks uniform.' if chi2 < 120 else 'NOT uniform: consider the stored-roll fallback (design doc 4.3).'}")
    if n:
        sd = math.sqrt(n * 0.247 * 0.753)
        R.p(f"Expected vanilla count {0.247 * n:.0f} +- {sd:.0f} (1 sd).")
    by = collections.defaultdict(lambda: [0, 0])
    for r in snap:
        by[r["owner"]][0] += 1
        by[r["owner"]][1] += truthy(r["vanillacohort"])
    R.table(["owner", "eligible", "vanilla", "share"],
            [(k, a, b, pct(b, a)) for k, (a, b) in sorted(by.items(), key=lambda x: -x[1][0])])
    byjob = collections.defaultdict(lambda: [0, 0])
    for r in snap:
        byjob[r["job"]][0] += 1
        byjob[r["job"]][1] += truthy(r["vanillacohort"])
    big = [(j, a, b) for j, (a, b) in byjob.items() if a >= 10]
    if big:
        worst = sorted(big, key=lambda x: abs(x[2] / x[1] - 0.247), reverse=True)[:8]
        R.p("Jobs with >= 10 ships furthest from 24.7 %:")
        R.table(["job", "ships", "vanilla", "share"], [(j, a, b, pct(b, a)) for j, a, b in worst])
    # match ships across snapshots and reloads by id code (which a save keeps), job and class
    seeds, seen = collections.defaultdict(set), collections.Counter()
    for r in rows:
        key = (r.get("idcode") or r["ship"], r.get("job"), r.get("class"))  # id codes are not quite unique
        seeds[key].add(r["seed"])
        seen[key] += 1
    changed = [s for s, v in seeds.items() if len(v) > 1]
    multi = sum(1 for n in seen.values() if n > 1)
    R.p(f"Seed stability: {len(changed)} ships changed seed between snapshots/sessions "
        f"(ships seen more than once: {multi}). Must be 0.")
    formation = [r for r in snap if r["class"] in ("ship_s", "ship_m")]
    leaders = sum(1 for r in formation if truthy(r["formationleader"]))
    R.p(f"S/M eligible ships that are formation leaders (lose highway cover): {leaders} of {len(formation)}.")
    comm = sum(1 for r in snap if truthy(r["iscommandeered"]))
    bsc = sum(1 for r in snap if r["commanderclass"].endswith("buildstorage"))
    R.p(f"Exemptions in this snapshot: commandeered {comm}, commander is a build storage {bsc}.")


def p2(R, d):
    R.h("P2 Ring highways")
    gates = read(d, "p2_gates.csv")
    if gates:
        last = max(r["session"] for r in gates)
        g = [r for r in gates if r["session"] == last]
        derived = set()
        for r in g:
            if r["exithw_tosector"] and r["tosector"] and r["exithw_tosector"] != "null":
                derived.add((r["tosector"].lower(), r["sector"].lower(), r["exithw_tosector"].lower()))
        exp = expected_triples()
        R.p(f"Gates: {len(g)}; with exithighway: {sum(1 for r in g if r['exithighway'] not in ('', 'null'))}.")
        R.p(f"Gate-to-gate highway triples found: {len(derived)}; expected ring triples: {len(exp)}; "
            f"matching: {len(derived & exp)}.")
        if derived - exp:
            R.p("Triples in game but NOT in the static table (add them?): " + ", ".join(map(str, sorted(derived - exp)[:6])) + (" ..." if len(derived - exp) > 6 else ""))
        if exp - derived:
            R.p("Static-table triples NOT found in game (remove them?): " + ", ".join(map(str, sorted(exp - derived)[:6])) + (" ..." if len(exp - derived) > 6 else ""))
    else:
        R.p("No gate data.")
    paths = read(d, "p2_paths.csv")
    elems = read(d, "p2_pathelems.csv")
    if paths:
        unm = sum(int(num(r["nunmapped"], 0)) for r in paths)
        R.p(f"Paths: {len(paths)}; path elements: {len(elems)}; elements that do not map to a sector: {unm} (must be 0).")
        R.table(["element class", "count"], collections.Counter(r["class"] for r in elems).most_common())
        mism = [r for r in paths if r["gatedistance"] and r["sectorseq"] and
                num(r["gatedistance"], -1) >= 0 and r["sectorseq"].count(">") > num(r["gatedistance"]) + 0]
        R.p(f"Paths whose sector count exceeds gatedistance+1 (superhighway hops are not gates): {len(mism)}.")
        diff = 0
        bypair = collections.defaultdict(dict)
        for r in paths:
            bypair[(r["session"], r["pair"])][r["usehw"]] = r["sectorseq"]
        for v in bypair.values():
            if len(set(v.values())) > 1:
                diff += 1
        R.p(f"Pairs where uselocalhighways true/false give different sector sequences: {diff} of {len(bypair)}.")
    pas = read(d, "p2_passages.csv")
    if pas:
        R.p("")
        R.p("Passages through ring sectors (exposure = seconds in the sector outside a local highway):")
        grp = collections.defaultdict(list)
        for r in pas:
            if r["from"] in ("", "null") or truthy(r["recruitedinside"]):
                continue
            size = "S/M" if r["class"] in ("ship_s", "ship_m") else "L/XL"
            lead = "leader" if truthy(r["formationleader"]) else "single"
            grp[(size, lead, "ring triple" if truthy(r["ringtriple"]) else "other passage")].append(
                (num(r["exposed_s"], 0), num(r["total_s"], 0), r["zoneseq"]))
        rows = []
        for k in sorted(grp):
            ex = [e for e, _, _ in grp[k]]
            rows.append(list(k) + [len(ex), f"{statistics.median(ex):.1f}", f"{quantile(ex, 0.9):.1f}",
                                   pct(sum(1 for e in ex if e > 10), len(ex)),
                                   f"{statistics.median([t for _, t, _ in grp[k]]):.0f}"])
        R.table(["size", "formation", "passage", "n", "median exposed s", "p90 exposed s", "exposed > 10 s", "median total s"], rows)
        sm = grp.get(("S/M", "single", "ring triple"), [])
        seqs = collections.Counter(s for _, _, s in sm).most_common(5)
        R.p("Most common zone sequences for S/M single ships on ring triples (H highway, G gate zone, N normal, T temp): "
            + ", ".join(f"{s} x{c}" for s, c in seqs))


def p9(R, d):
    rows = read(d, "p9_findsectors.csv")
    R.h("P9 Traffic through lib.find.sectors.inrange (the filter hook)")
    if not rows:
        R.p("No rows: either no hook calls or the diff was rejected (see P5 in summary.log).")
        return
    R.p(f"Rows: {len(rows)}. P5 markers in the last row: A={rows[-1]['p5a']} C={rows[-1]['p5c']} "
        f"(1/1 = a bad selector skips only its own op).")
    by = collections.defaultdict(lambda: [0, 0, 0, 0, 0])
    for r in rows:
        k = (r["owner"], r["purpose"])
        b = by[k]
        b[0] += 1
        b[1] += num(r["nspaces"], 0)
        b[2] += num(r["nxenon"], 0)
        b[3] += num(r["nenemy"], 0)
        b[4] += 1 if num(r["nxenon"], 0) + num(r["nenemy"], 0) > 0 else 0
    out = []
    for (o, pu), b in sorted(by.items(), key=lambda x: -x[1][0])[:25]:
        out.append((o, pu, b[0], f"{b[1] / b[0]:.1f}", pct(b[2], b[1]), pct(b[3], b[1]), pct(b[4], b[0])))
    R.table(["owner", "purpose", "calls", "avg candidates", "Xenon-owned", "enemy-owned", "calls offering any"], out)
    ns = sum(1 for r in rows if num(r["nnonsector"], 0) > 0)
    R.p(f"Calls whose list contains non-sector spaces: {ns} (the filter assumes sectors).")


def p10(R, d):
    bs = read(d, "p10_buildstorages.csv")
    wares = read(d, "p10_wares.csv")
    R.h("P10 NPC build storages")
    if not bs:
        R.p("No data.")
        return
    seq = collections.defaultdict(list)
    for r in wares:
        seq[(r["bs"], r["ware"])].append((num(r["time"], 0), num(r["need"], 0), num(r["cargo"], 0)))
    const_need, dropping_need = 0, 0
    for v in seq.values():
        v.sort()
        for (t0, n0, c0), (t1, n1, c1) in zip(v, v[1:]):
            if c1 > c0:
                if n1 == n0:
                    const_need += 1
                elif n1 < n0:
                    dropping_need += 1
    R.p(f"When cargo of a ware rose between snapshots: need unchanged {const_need} times, need fell {dropping_need} times. "
        f"{'neededsequenceresources is the TOTAL (store it once, as planned).' if const_need > dropping_need else 'neededsequenceresources looks like the REMAINDER: adjust the trickle maths.' if dropping_need else ''}")
    life = collections.defaultdict(list)
    for r in bs:
        life[r["bs"]].append(r)
    states = collections.Counter()
    waits = []
    for k, v in life.items():
        v.sort(key=lambda r: num(r["time"], 0))
        t0, t1 = num(v[0]["time"], 0), num(v[-1]["time"], 0)
        waits.append((t1 - t0) / 3600.0)
        last = v[-1]
        states[("defence" if truthy(last["planneddefence"]) else "other",
                "waitres" if truthy(last["waitres"]) else "waitcv" if truthy(last["waitcv"]) else "building" if truthy(last["isbuilding"]) else "idle")] += 1
    R.p(f"Build storages seen: {len(life)}; median observed span {statistics.median(waits):.1f} h, longest {max(waits):.1f} h.")
    R.table(["type", "state at last sight", "count"], [(a, b, c) for (a, b), c in sorted(states.items())])
    filled = [num(r["cargounits"], 0) / num(r["needunits"], 1) for r in bs if num(r["needunits"], 0) > 0]
    if filled:
        R.p(f"Fill fraction across all observations: median {statistics.median(filled):.2f}, p90 {quantile(filled, 0.9):.2f}.")


def p11_p12(R, d):
    loss_all = read(d, "p11_losses.csv")
    # recycling (killmethod 'recycling', killer a build processor) is not a combat loss
    loss = [r for r in loss_all if r.get("killmethod") != "recycling"]
    recycled = len(loss_all) - len(loss)
    cen = read(d, "p11_census.csv")
    thr = read(d, "p12_threat.csv")
    R.h("P11 Economy-ship losses")
    if loss:
        cat = collections.Counter()
        for r in loss:
            so = r["sectorowner"]
            where = "Xenon/Kha'ak sector" if so in XENON else "own sector" if so == r["owner"] else "unowned" if so in ("", "null") else "other faction's sector"
            cat[(r["purpose"], where)] += 1
        R.table(["purpose", "where", "losses"], [(a, b, c) for (a, b), c in cat.most_common()])
        R.p(f"Combat losses: {len(loss)} (left out: {recycled} ships recycled by a build processor).")
        R.table(["killer owner", "losses"], collections.Counter(r["killerowner"] or "?" for r in loss).most_common(10))
        R.table(["killer class", "losses"], collections.Counter(r["killerclass"] or "?" for r in loss).most_common(10))
        ring = set(RING)
        rl = [r for r in loss if r["sector"] in ring]
        R.p(f"Losses in ring sectors: {len(rl)}, of which in Xenon/Kha'ak-owned ring sectors: "
            f"{sum(1 for r in rl if r['sectorowner'] in XENON)}; zone codes {dict(collections.Counter(r['zonecode'] for r in rl))}.")
        jobs = collections.Counter((r["job"] or "?").split("_", 1)[-1] for r in loss)
        R.table(["job (faction prefix removed)", "losses"], jobs.most_common(12))
        hw = sum(1 for r in loss if truthy(r["onlocalhighway"]))
        R.p(f"Losses while on a local highway: {hw} of {len(loss)} (should be ~0 if highway riders are immune).")
        # the game prints purposes as their display name ("Trade", "Mine")
        vc = [r for r in loss if "trade" in r["purpose"].lower() or "mine" in r["purpose"].lower()]
        nv = sum(1 for r in vc if 0 <= num(r["mod97"], -1) < 24)
        R.p(f"Trader/miner losses by would-be cohort: vanilla {nv}, safe {len(vc) - nv} (expected about 25/75 today, since nothing is filtered yet).")
        top = collections.Counter(r["sectorname"] for r in loss).most_common(12)
        R.table(["sector", "losses"], top)
    else:
        R.p("No losses recorded.")
    if cen:
        last_t = max(num(r["time"], 0) for r in cen)
        first_t = min(num(r["time"], 0) for r in cen)
        a = {r["owner"]: r for r in cen if num(r["time"], 0) == first_t}
        b = {r["owner"]: r for r in cen if num(r["time"], 0) == last_t}
        rows = []
        for o in sorted(set(a) | set(b)):
            ra, rb = a.get(o, {}), b.get(o, {})
            rows.append((o,) + tuple(f"{int(num(ra.get(k), 0))} -> {int(num(rb.get(k), 0))}" for k in ("trade", "mine", "build")))
        R.p(f"Census from t={first_t / 3600:.1f} h to t={last_t / 3600:.1f} h:")
        R.table(["owner", "trade", "mine", "build"], rows)
    R.h("P12 Threat snapshot vs losses (danger-rule tuning)")
    if not thr:
        R.p("No threat data.")
        return
    xt = [num(r["xen_threat"], 0) for r in thr if num(r["xen_threat"], 0) > 0]
    dt = [num(r["def_threat"], 0) for r in thr if num(r["def_threat"], 0) > 0]
    if xt:
        R.p(f"Non-zero Xenon threat per sector-snapshot: median {statistics.median(xt):.0f}, p10 {quantile(xt, 0.1):.0f}, p90 {quantile(xt, 0.9):.0f}.")
    if dt:
        R.p(f"Non-zero defender threat: median {statistics.median(dt):.0f}, p90 {quantile(dt, 0.9):.0f}.")
    if not loss:
        return
    snaps = collections.defaultdict(list)
    for r in thr:
        snaps[r["sector"].lower()].append((num(r["time"], 0), r))
    for v in snaps.values():
        v.sort(key=lambda x: x[0])

    def state_at(sector, t):
        v = snaps.get(sector.lower())
        if not v:
            return None
        best = None
        for tt, r in v:
            if tt <= t:
                best = r
            else:
                break
        return best or v[0][1]

    sector_hours = collections.Counter()
    for r in thr:
        sector_hours[r["sector"].lower()] += 0.5
    def score(rows_in, losses_in, include_xenon_owned):
        rows = []
        for ratio in (1.0, 1.2, 1.5, 2.0):
            # zero, the low quantiles, the median and the upper quantiles of non-zero Xenon threat
            for minthreat in sorted({0} | {round(quantile(xt, q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)} if xt else {0}):
                def dangerous(r):
                    if r["owner"] in XENON:
                        return True
                    x, dd = num(r["xen_threat"], 0), num(r["def_threat"], 0)
                    return x >= minthreat and x > 0 and x > ratio * dd
                hrs = collections.Counter()
                for r in rows_in:
                    hrs[dangerous(r)] += 0.5
                ls = collections.Counter()
                for r in losses_in:
                    st = state_at(r["sector"], num(r["time"], 0))
                    if st is not None and (include_xenon_owned or st["owner"] not in XENON):
                        ls[dangerous(st)] += 1
                rows.append((ratio, f"{minthreat:.0f}", f"{hrs[True]:.0f}", ls[True], f"{hrs[False]:.0f}", ls[False],
                             f"{ls[True] / hrs[True]:.3f}" if hrs[True] else "-", f"{ls[False] / hrs[False]:.3f}" if hrs[False] else "-"))
        return rows

    cols = ["Ratio", "MinThreat", "danger sector-h", "losses", "safe sector-h", "losses", "rate danger", "rate safe"]
    R.p("Loss rate per sector-hour in sectors the rule flags as dangerous vs safe (bigger gap = better rule). "
        "Threat state is the latest snapshot at or before each loss. Xenon/Kha'ak-owned sectors always count as dangerous.")
    R.table(cols, score(thr, loss, True))
    non_x = [r for r in thr if r["owner"] not in XENON]
    R.p("The same rule on sectors NOT owned by Xenon/Kha'ak only. This is what MinThreat and Ratio actually decide.")
    R.table(cols, score(non_x, loss, False))


def active(R, d):
    R.h("Active probes (P3, P6, P7, P8)")
    for name, title in (("p3_jobship.csv", "P3 job-ship spawn"), ("p6_addcargo.csv", "P6 add_cargo"),
                        ("p8_escort.csv", "P8 escort orders"), ("p7_blacklist.csv", "P7 blacklist")):
        rows = read(d, name)
        R.p(f"**{title}**: {len(rows)} rows" + ("" if rows else " (not run)"))
        if not rows:
            R.p("")
            continue
        cols = [c for c in rows[0].keys() if c not in ("session",)]
        R.table(cols, [[r.get(c, "") for c in cols] for r in rows[-40:]])
    summ = os.path.join(d, "summary.log")
    if os.path.exists(summ):
        R.h("summary.log (last 60 lines)")
        with open(summ, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()[-60:]
        R.p("```")
        R.lines += lines
        R.p("```")


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    d = args[0]
    out = args[args.index("--out") + 1] if "--out" in args else None
    R = Report()
    R.p("# ATF Phase 0 probe report")
    R.p(f"Source: `{d}`")
    for fn in (p1, p2, p9, p10, p11_p12, active):
        try:
            fn(R, d)
        except Exception as e:  # keep going: one malformed file should not hide the rest
            R.p(f"**{fn.__name__} failed:** {e!r}")
    text = "\n".join(R.lines) + "\n"
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
