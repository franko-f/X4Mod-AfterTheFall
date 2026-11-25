#!/usr/bin/env python3
"""Report for the economy-safety v1 metrics probe (probes/atf_probe_metrics, spec section 9/10).

Usage: analyse_metrics.py LOGDIR [--out report.md] [--kill START END]
  LOGDIR is the game's logs/atf_probe_metrics folder (or a copy).
  --kill overrides the kill-switch window in game seconds; by default it is read from the
  'KILL SWITCH' lines in summary.log, else from the atfon column, else 4 h .. 5 h.

Ships are matched across sessions by idcode + job + class (component ids change on load).
Loads: every row carries session (stored in the save, repeats when a save is loaded twice) and load
(wall-clock id, unique per load). Loads are ordered by load id; an earlier load's rows from the game
time a later load starts at are dropped (that stretch was replaced by the reload). After that the
'session' field of every row is the 1-based load rank; the save's own number is in 'savesession'.
Uses the CSV helpers of probes/analyse.py.
"""

import collections
import os
import re
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyse import Report, num, pct, quantile, read, truthy  # noqa: E402

H = 3600.0
XENON = {"xenon", "khaak"}
SAFE = ("tier1", "tier2")
COHORTS = ("vanilla", "tier1", "tier2")
NULLS = ("", "null", "none", "unknown")


# ----------------------------------------------------------------------------------------- helpers

def t(r, k="time"):
    return num(r.get(k), 0.0)


def isnull(v):
    return (v or "").strip().lower() in NULLS


def shipkey(r):
    job = "" if isnull(r.get("job")) else r.get("job")
    return (r.get("idcode", ""), job, r.get("class", ""))


def cohort_group(c):
    return "safe" if c in SAFE else c


# killmethod enum (libraries/common.xsd, killmethodlookup). Not combat: despawned by script or engine
# (removed: also recycling / MoveDie despawns, which leave no readable order), expired, discarded,
# picked up, detached, self-destructed. Combat: hit by something, or attacked in low attention.
NONCOMBAT_KM = {"removed", "recycling", "recycled", "timedout", "targetpointdiscarded", "collected",
                "contextkilled", "detached", "weaponswap", "selfdestructed"}
COMBAT_KM = {"hitbyareadamage", "hitbybomb", "hitbybullet", "hitbymine", "hitbymissile", "lowattentionattack"}


def killmethod(r):
    km = (r.get("killmethod") or "").strip().lower()
    return km[len("killmethod."):] if km.startswith("killmethod.") else km


def combat(r):
    """A combat loss: a killer is known, or the kill method is a hit / low-attention attack.
    Removed, timed out, discarded and the other non-combat methods never count, killer or not."""
    km = killmethod(r)
    if km in NONCOMBAT_KM:
        return False
    return not isnull(r.get("killer")) or km in COMBAT_KM


def f1(x, nd=1):
    return "n/a" if x is None else f"{x:.{nd}f}"


def rate(a, b, scale=1.0):
    return a * scale / b if b else None


def mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


class MReport(Report):
    """Report whose tables drop trade columns when the run has no trade events, or when trades were only
    counted from part-way through the run (trade_from set; section 12 covers that stretch)."""
    no_trades = False
    trade_from = None

    def trades_why(self):
        """Why trade columns are left out, or None if they are not."""
        if self.trade_from is not None:
            return (f"trade columns left out of whole-run tables: trades were only counted from game h "
                    f"{self.trade_from / H:.2f} (see section 12)")
        if self.no_trades:
            return "TRADE DATA MISSING (no `event_trade_completed` in this run)"
        return None

    def table(self, head, rows, trade=()):
        if self.no_trades and trade:
            keep = [i for i, h in enumerate(head) if h not in trade]
            head = [head[i] for i in keep]
            rows = [[r[i] for i in keep] for r in rows]
        Report.table(self, head, rows)

    def trades_note(self):
        why = self.trades_why()
        if why:
            self.p(f"_{why[0].upper() + why[1:]}._" if self.trade_from is not None else f"_Trade columns left out: {why}._")


# ----------------------------------------------------------------------------------------- loads

def load_key(lid):
    """Sort key for load ids: 'YYYYmmdd-HHMMSS-s<n>' sorts as text; old data without a load column uses
    the session number."""
    return (0, num(lid, 0), "") if re.fullmatch(r"\s*-?\d+(\.\d+)?\s*", lid or "") else (1, 0, lid)


def read_summary(d):
    """summary.log as dicts {session, load, time, text}. Lines are session;load;time;text (older probe
    versions wrote session;time;text, read with load = session)."""
    out = []
    path = os.path.join(d, "summary.log")
    if not os.path.exists(path):
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n\r")
            parts = line.split(";", 3)
            if len(parts) == 4 and not re.fullmatch(r"\s*-?\d+(\.\d+)?\s*", parts[1]) and num(parts[2]) is not None:
                out.append(dict(session=parts[0], load=parts[1], time=parts[2], text=parts[3]))
            else:
                parts = line.split(";", 2)
                if len(parts) == 3:
                    out.append(dict(session=parts[0], load=parts[0], time=parts[1], text=parts[2]))
    return out


def normalise_loads(D, summ):
    """Orders loads, drops each earlier load's rows from the next later load's start time on, and
    renumbers 'session' as the load rank. Returns [(rank, load id, save session, start, rows dropped)]."""
    allrows = [r for rows in D.values() for r in rows] + summ
    for r in allrows:
        if not r.get("load"):
            r["load"] = r.get("session", "")
    loads = sorted({r["load"] for r in allrows}, key=load_key)
    start = {}
    for r in summ:
        if "session start" in r["text"]:
            start.setdefault(r["load"], t(r))
    first = {}
    for r in allrows:
        first[r["load"]] = min(first.get(r["load"], t(r)), t(r))
    for lid in loads:
        start.setdefault(lid, first.get(lid, 0.0))
    cutoff, later = {}, None
    for lid in reversed(loads):
        cutoff[lid] = later
        later = start[lid] if later is None else min(later, start[lid])
    rank = {lid: i + 1 for i, lid in enumerate(loads)}
    dropped = collections.Counter()
    savesess = {}
    for r in allrows:
        savesess.setdefault(r["load"], r.get("session", ""))

    def keep(r):
        c = cutoff[r["load"]]
        if c is not None and t(r) >= c:
            dropped[r["load"]] += 1
            return False
        return True

    for name in D:
        D[name] = [r for r in D[name] if keep(r)]
    summ[:] = [r for r in summ if keep(r)]
    for r in [r for rows in D.values() for r in rows] + summ:
        r["savesession"] = r.get("session", "")
        r["session"] = str(rank[r["load"]])
    return [(rank[lid], lid, savesess.get(lid, "?"), start[lid], dropped[lid]) for lid in loads]


class Periods:
    """Kill-switch periods; A/B comparisons use 'on' = before the window or from 1 h after it."""

    def __init__(self, ks, ke, end):
        self.ks, self.ke, self.end = ks, ke, end
        self.named = [("before (1 h)", ks - H, ks), ("kill window", ks, ke),
                      ("after, 1st h", ke, ke + H), ("after, 2nd h", ke + H, ke + 2 * H)]

    def on(self, x):
        return x < self.ks or x >= self.ke + H

    def which(self, x):
        for n, a, b in self.named:
            if a <= x < b:
                return n
        return None


def kill_window(summ, fleet, override):
    if override:
        return override
    ks = ke = None
    for r in summ:
        if "KILL SWITCH OFF" in r["text"] and ks is None:
            ks = t(r)
        if "KILL SWITCH ON" in r["text"]:
            ke = t(r)
    if ks is None:
        off = sorted(t(r) for r in fleet if r.get("atfon") == "0")
        if off:
            ks, ke = off[0], (ke or off[-1] + 600)
    return (ks if ks is not None else 4 * H, ke if ke is not None else 5 * H)


def fleet_dt(fleet):
    times = sorted({(r["session"], t(r)) for r in fleet})
    diffs = [b[1] - a[1] for a, b in zip(times, times[1:]) if a[0] == b[0] and b[1] > a[1]]
    return statistics.median(diffs) if diffs else 600.0


def trade_start(fleet):
    """Game time of the first fleet.csv interval with any trade, or None."""
    ts = [t(r) for r in fleet if num(r.get("trades"), 0) > 0]
    return min(ts) if ts else None


def late_trades(R, D, P, dt):
    """Section 12: trades per ship-hour by role and cohort, from the first interval with trades on."""
    if R.trade_from is None:
        return
    R.h(f"12. Trades since the per-sector listeners started (game h {R.trade_from / H:.2f} on)")
    recovery = lambda x: P.ke <= x < P.ke + H  # noqa: E731  (left out, as in the A/B tables)
    rows = [r for r in D["fleet"] if t(r) >= R.trade_from and r.get("cohort") in COHORTS and not recovery(t(r))]
    if not rows:
        R.p("No fleet rows after the listeners started.")
        return
    span = (max(t(r) for r in rows) - R.trade_from + dt) / H
    agg = collections.defaultdict(lambda: collections.Counter())
    for r in rows:
        on = "core on" if truthy(r["atfon"]) else "core off"
        for k in ("n", "trades", "buys", "sells", "idle"):
            agg[(r["role"], cohort_group(r["cohort"]), on)][k] += num(r[k], 0)
    out = []
    for (role, coh, on), a in sorted(agg.items()):
        sh = a["n"] * dt / H
        out.append((role, coh, on, f1(sh), int(a["trades"]), f1(rate(a["trades"], sh), 2), pct(a["idle"], a["n"])))
    R.p(f"Spans {f1(span, 1)} game hours; the hour after the kill window (recovery) is left out, as in the A/B "
        "tables. 'core off' = the kill window. Ship-hours from the 10-min fleet samples; trades count both sides "
        "(a buy and a sell are two).")
    R.table(["role", "cohort", "core", "ship-hours", "trades", "trades /ship-h", "idle share"], out)
    st = [r for r in D["stations"] if t(r) >= R.trade_from and not recovery(t(r))]
    if st:
        by = collections.defaultdict(lambda: [0, 0])
        for r in st:
            by[r["owner"]][0] += 1
            by[r["owner"]][1] += num(r.get("trades"), 0)
        R.p("Station trades per 30-min snapshot, per owner (stations with a snapshot after the start):")
        R.table(["owner", "station snapshots", "trades", "trades /station /30 min"],
                [(o, n, int(x), f1(x / n, 2)) for o, (n, x) in sorted(by.items(), key=lambda kv: -kv[1][1])])


def last_by_key(rows, key=shipkey, tk="time"):
    out = {}
    for r in rows:
        k = key(r)
        if k not in out or t(r, tk) >= t(out[k], tk):
            out[k] = r
    return out


# ----------------------------------------------------------------------------------------- sections

def overview(R, D, P, loads, summ):
    R.h("Run overview")
    times = [t(r) for name in ("fleet", "ship_snap", "perf", "losses") for r in D[name]]
    R.p(f"Loads: {len(loads)}; game time covered {f1(min(times) / H if times else None, 2)} h "
        f"to {f1(max(times) / H if times else None, 2)} h.")
    R.table(["load", "load id", "save session", "starts at game h", "rows dropped (replaced by a later load)"],
            [(rk, lid, ss, f1(st / H, 2), n) for rk, lid, ss, st, n in loads])
    R.p(f"Kill window used: {P.ks / H:.2f} h to {P.ke / H:.2f} h. A/B tables use core-on time only "
        f"(before the window and from 1 h after it).")
    counts = [(n, len(rows)) for n, rows in sorted(D.items())]
    R.table(["file", "rows"], counts)
    keys = ("KILL SWITCH", "WARNING", "session start", "TRADE EVENTS")
    ks = [f"{r['session']};{r['load']};{r['time']};{r['text']}" for r in summ if any(k in r["text"] for k in keys)]
    if ks:
        R.p("Key summary.log lines (load rank;load id;game time;text):")
        R.p("```")
        R.lines += ks[-30:]
        R.p("```")


def exposure(fleet, dt, pred_time, pred_row):
    """ship-hours per (role, cohort) from fleet sample counts."""
    out = collections.Counter()
    for r in fleet:
        if pred_time(t(r)) and pred_row(r):
            out[(r["role"], r["cohort"])] += num(r["n"], 0) * dt / H
    return out


def ab(R, D, P, dt):
    R.h("1. Cohort A/B: survivability, missions, idle (spec 10: cohort A/B)")
    fleet, losses, ships, snap = D["fleet"], D["losses"], D["ships"], D["ship_snap"]
    if not fleet and not ships:
        R.p("No fleet or ship data.")
        return
    npc = lambda r: r.get("owner") != "player"  # noqa: E731
    exp = exposure(fleet, dt, P.on, npc)
    agg = collections.defaultdict(lambda: collections.Counter())
    for r in fleet:
        if P.on(t(r)) and npc(r):
            a = agg[(r["role"], r["cohort"])]
            for k in ("n", "trade", "collect", "idle", "other", "noorder", "trades", "sells", "buys", "dangerentries"):
                a[k] += num(r.get(k), 0)
    lc = collections.Counter()
    for r in losses:
        if combat(r) and P.on(t(r)):
            lc[(r["role"], r["cohort"])] += 1
    # per-ship trade counter points: registration (0), every 30-min snapshot, and the loss row, which
    # carries the final count and overrides the last snapshot of a lost ship
    pts = collections.defaultdict(list)
    meta = {}
    for r in ships:
        k = r["seed"]
        if k not in meta and r.get("cohort") in COHORTS:
            meta[k] = (r["role"], r["cohort"])
            pts[k].append((t(r), 0.0))
    for r in snap:
        if r.get("cohort") in COHORTS:
            meta.setdefault(r["seed"], (r["role"], r["cohort"]))
            pts[r["seed"]].append((t(r), num(r["trades"], 0)))
    dead = {}
    for r in losses:
        if r.get("cohort") in COHORTS and num(r.get("trades"), -1) >= 0:
            meta.setdefault(r["seed"], (r["role"], r["cohort"]))
            dead[r["seed"]] = (t(r), num(r["trades"], 0))
    per_ship = collections.defaultdict(list)  # whole tracked life, incl. kill window
    per_ship_on = collections.defaultdict(list)  # trades made in core-on intervals only
    for k, ps in pts.items():
        ps = sorted(ps)
        if k in dead:
            ps = [p for p in ps if p[0] < dead[k][0]] + [dead[k]]
        if not ps:
            continue
        per_ship[meta[k]].append(ps[-1][1])
        on_tr, on_time = 0.0, 0.0
        for (a, va), (b, vb) in zip(ps, ps[1:]):
            if b <= P.ks or a >= P.ke + H:
                on_tr += max(vb - va, 0)
                on_time += b - a
        if on_time > 0:
            per_ship_on[meta[k]].append(on_tr)
    for k in dead:
        if k not in pts:
            per_ship[meta[k]].append(dead[k][1])
    life = collections.defaultdict(list)
    for r in losses:
        if r.get("cohort") in COHORTS and combat(r) and P.on(t(r)) and num(r.get("lifetime"), -1) >= 0:
            life[(r["role"], r["cohort"])].append(num(r["lifetime"]) / H)

    def table(groups, title):
        rows = []
        for role in ("trader", "miner"):
            for gname, members in groups:
                keys = [(role, c) for c in members]
                sh = sum(exp[k] for k in keys)
                n = sum(len(per_ship_on[k]) for k in keys)
                trades = [x for k in keys for x in per_ship_on[k]]
                a = collections.Counter()
                for k in keys:
                    a.update(agg[k])
                lv = [x for k in keys for x in life[k]]
                rows.append((role, gname, n, f1(sh, 0), sum(lc[k] for k in keys),
                             f1(rate(sum(lc[k] for k in keys), sh, 100), 2),
                             f1(statistics.median(lv), 1) if lv else "n/a",
                             f1(rate(a["trades"], sh), 2),
                             f1(statistics.median(trades), 0) if trades else "n/a",
                             f1(quantile(trades, 0.9), 0) if trades else "n/a",
                             pct(sum(1 for x in trades if x == 0), len(trades)),
                             pct(a["idle"], a["n"]), pct(a["trade"] + a["collect"], a["n"]),
                             f1(rate(a["dangerentries"], sh), 2)))
        R.p(title)
        R.table(["role", "cohort", "ships", "ship-hours", "combat losses", "losses /100 ship-h",
                 "median life of lost (h)", "trades /ship-h", "median trades /ship", "p90 trades /ship",
                 "ships with 0 trades", "idle share", "busy share (trade/collect)", "unsafe entries /ship-h"], rows,
                trade=TRADE_AB)

    table([("vanilla", ["vanilla"]), ("safe", list(SAFE))], "**Vanilla vs safe** (core-on time):")
    table([("tier1", ["tier1"]), ("tier2", ["tier2"])], "**Tier 1 vs tier 2 inside safe** (core-on time):")
    R.trades_note()
    if any(num(r.get("cohoff"), 0) > 0 for r in fleet):
        R.p("**Cohorts rotate in this run** (fleet.csv `cohoff` > 0): ship-hours, losses and trades per ship-h use "
            "each sample's cohort and are exact; 'ships', 'median life of lost' and the per-ship trade columns put "
            "a ship's whole life in one cohort (first seen, or cohort at death) and are only approximate.")
    R.p("Core-on time = before the kill window and from 1 h after it; every column uses only that time. "
        "'ships' and the per-ship trade columns count ships with some core-on time between two of their counter "
        "points (registration, 30-min snapshots, loss) and only the trades made between core-on points; a lost "
        "ship's loss row gives its final count. Combat losses = a killer known or a hit / low-attention kill method "
        "(removed, recycled, timed out and similar never count). "
        "Trades count both sides of `event_trade_completed` (buy and sell each count; a miner selling is one trade). "
        "Idle = default routine with no trade order (searching for a trade). Unsafe entries = sector changes into a "
        "sector flagged for the ship's tier or owned by an enemy (not own).")
    # distribution per member
    rows = []
    for role in ("trader", "miner"):
        for c in COHORTS:
            xs = per_ship[(role, c)]
            if xs:
                rows.append((role, c, len(xs), f1(statistics.mean(xs), 1), f1(quantile(xs, 0.25), 0),
                             f1(statistics.median(xs), 0), f1(quantile(xs, 0.75), 0), f1(max(xs), 0)))
    if rows and not R.no_trades:
        R.p("Completed trades per ship over its whole tracked life (incl. the kill window; a lost ship's loss row "
            "gives its final count):")
        R.table(["role", "cohort", "ships", "mean", "p25", "median", "p75", "max"], rows)


def boxed_in(R, D, P):
    R.h("2. Boxed-in factions: does the safe cohort mill around idle? (spec 10)")
    fleet = D["fleet"]
    by = collections.defaultdict(lambda: collections.Counter())
    for r in fleet:
        if P.on(t(r)) and r["role"] in ("trader", "miner") and r["cohort"] in COHORTS:
            a = by[(r["owner"], r["role"], cohort_group(r["cohort"]))]
            for k in ("n", "idle", "trades"):
                a[k] += num(r.get(k), 0)
    rows, flagged = [], []
    for (o, role) in sorted({(o, ro) for o, ro, _ in by}):
        v, s = by[(o, role, "vanilla")], by[(o, role, "safe")]
        if v["n"] + s["n"] == 0:
            continue
        iv, is_ = rate(v["idle"], v["n"]), rate(s["idle"], s["n"])
        tv, ts = rate(v["trades"], v["n"]), rate(s["trades"], s["n"])
        rows.append((o, role, int(v["n"]), int(s["n"]), pct(v["idle"], v["n"]), pct(s["idle"], s["n"]),
                     f1(tv, 2), f1(ts, 2)))
        if iv is not None and is_ is not None and is_ - iv > 0.15 and s["n"] >= 20:
            flagged.append(f"{o} {role}")
    R.p("Per faction, core-on time. 'trades per sample' = trades in a 10-min interval per ship sampled.")
    R.table(["owner", "role", "vanilla samples", "safe samples", "vanilla idle", "safe idle",
             "vanilla trades /sample", "safe trades /sample"], rows,
            trade=("vanilla trades /sample", "safe trades /sample"))
    R.trades_note()
    R.p("Factions whose safe cohort idles > 15 points more than their vanilla cohort: "
        + (", ".join(flagged) if flagged else "none") + ".")


def kill_switch(R, D, P, dt):
    R.h("3. Kill switch: before / during / after (spec 10)")
    fleet, losses, st = D["fleet"], D["losses"], D["stations"]
    rows = []
    for name, a, b in P.named:
        npcf = [r for r in fleet if a <= t(r) < b and r.get("owner") != "player" and r["role"] in ("trader", "miner")]
        sh = sum(num(r["n"], 0) for r in npcf) * dt / H
        shs = sum(num(r["n"], 0) for r in npcf if r["cohort"] in SAFE) * dt / H
        hours = max(min(b, P.end) - a, 0) / H
        cl = [r for r in losses if a <= t(r) < b and combat(r)]
        cle = [r for r in cl if r["role"] in ("trader", "miner")]
        cls = [r for r in cle if r["cohort"] in SAFE]
        cv = [r for r in cl if r["role"] == "cv"]
        trades = sum(num(r["trades"], 0) for r in npcf)
        idle = sum(num(r["idle"], 0) for r in npcf)
        n = sum(num(r["n"], 0) for r in npcf)
        idle_s = sum(num(r["idle"], 0) for r in npcf if r["cohort"] in SAFE)
        n_s = sum(num(r["n"], 0) for r in npcf if r["cohort"] in SAFE)
        rows.append((name, f1(hours, 2), f1(rate(len(cle), hours), 1), f1(rate(len(cle), sh, 100), 2),
                     f1(rate(len(cls), shs, 100), 2), f1(rate(len(cv), hours), 2), f1(rate(trades, hours), 0),
                     pct(idle, n), pct(idle_s, n_s)))
    R.table(["period", "hours covered", "econ losses /h", "losses /100 ship-h (all)", "losses /100 ship-h (safe)",
             "CV losses /h", "trades /h", "idle share", "safe idle share"], rows, trade=("trades /h",))
    R.trades_note()
    if not st:
        R.p("No station data.")
        return
    snaps = collections.defaultdict(list)
    for r in st:
        snaps[(r["session"], r["snap"])].append(r)
    series = []
    for k, rs in snaps.items():
        tt = statistics.median(t(r) for r in rs)
        econ = [r for r in rs if r["owner"] not in XENON and num(r.get("nprod"), 0) + num(r.get("nres"), 0) > 0]
        pf = [num(r["prodfill_mean"]) for r in econ if num(r["prodfill_mean"], -1) >= 0]
        rf = [num(r["resfill_mean"]) for r in econ if num(r["resfill_mean"], -1) >= 0]
        full = sum(1 for r in econ if num(r["prodfull_n"], 0) > 0)
        empty = sum(1 for r in econ if num(r["resempty_n"], 0) > 0)
        series.append((tt, mean(pf), mean(rf), pct(full, len(econ)), pct(empty, len(econ)),
                       sum(num(r.get("trades"), 0) for r in econ), len(econ)))
    series.sort()
    R.p("Station stock over time (NPC production stations; fill = stock / storage capacity per ware, averaged):")
    R.table(["game h", "period", "product fill", "input fill", "stations with a product >= 90 %",
             "stations with an input <= 5 %", "station-side trades since last snapshot", "stations"],
            [(f1(x[0] / H, 2), P.which(x[0]) or ("core on" if P.on(x[0]) else "-"), f1(x[1], 3), f1(x[2], 3),
              x[3], x[4], int(x[5]), x[6]) for x in series],
            trade=("station-side trades since last snapshot",))

    def avg_in(a, b, i):
        return mean([x[i] for x in series if a <= x[0] < b])

    pb, pd, pa = (avg_in(P.ks - H, P.ks + 1, 1), avg_in(P.ks + 1, P.ke + 1, 1), avg_in(P.ke + H, P.ke + 3 * H, 1))
    ib, idd, ia = (avg_in(P.ks - H, P.ks + 1, 2), avg_in(P.ks + 1, P.ke + 1, 2), avg_in(P.ke + H, P.ke + 3 * H, 2))
    lb, ld = rows[0][2], rows[1][2]
    R.p(f"**Verdict.** Econ losses/h {lb} before vs {ld} during "
        f"({'UP' if lb != 'n/a' and ld != 'n/a' and float(ld) > float(lb) else 'not up'}). "
        f"Product fill {f1(pb, 3)} -> {f1(pd, 3)} -> {f1(pa, 3)} (before / end of window / 1-3 h after); "
        f"input fill {f1(ib, 3)} -> {f1(idd, 3)} -> {f1(ia, 3)}. "
        "Expected with a working core: losses up, product fill up, input fill down during the window, then back.")


def stations_health(R, D):
    R.h("4. Station storages: are stations traded with well?")
    st = D["stations"]
    if not st:
        R.p("No data.")
        return
    by = collections.defaultdict(list)
    for r in st:
        if r["owner"] not in XENON:
            by[(r.get("idcode") or r["seed"], r["owner"], r["type"])].append(r)
    starved, clogged, untraded = 0, 0, 0
    fac = collections.defaultdict(lambda: [0, 0, 0, 0])
    for (_, owner, _), rs in by.items():
        rs.sort(key=t)
        tail = rs[-4:]
        if len(tail) < 2:
            continue
        f = fac[owner]
        f[0] += 1
        if all(num(r["resempty_n"], 0) > 0 for r in tail):
            starved += 1
            f[1] += 1
        if all(num(r["prodfull_n"], 0) > 0 for r in tail):
            clogged += 1
            f[2] += 1
        if all(num(r.get("trades"), 0) == 0 for r in tail[1:]):
            untraded += 1
            f[3] += 1
    untr = "" if R.no_trades else f", no trades at all {untraded}"
    R.p(f"Over each station's last 4 snapshots (2 h): input empty throughout {starved}, product full throughout "
        f"{clogged}{untr} (of {sum(v[0] for v in fac.values())} stations with >= 2 snapshots).")
    R.table(["owner", "stations", "inputs empty (2 h)", "products full (2 h)", "untraded (1.5 h)"],
            [(o, *v) for o, v in sorted(fac.items(), key=lambda x: -x[1][0])], trade=("untraded (1.5 h)",))
    R.trades_note()


def territory(R, D, P):
    R.h("5. Territory and expansion per faction (spec 10)")
    tr, ch = D["territory"], D["territory_changes"]
    if tr:
        snaps = sorted({(t(r), r["session"], r["snap"]) for r in tr})
        first, last = snaps[0], snaps[-1]
        pick = lambda s: {r["owner"]: r for r in tr if (t(r), r["session"], r["snap"]) == s}  # noqa: E731
        a, b = pick(first), pick(last)
        rows = []
        for o in sorted(set(a) | set(b)):
            ra, rb = a.get(o, {}), b.get(o, {})
            rows.append((o,) + tuple(f"{int(num(ra.get(k), 0))} -> {int(num(rb.get(k), 0))}" for k in
                                     ("sectors", "contested", "stations", "defence", "defenceplanned", "shipyards", "wharfs", "factories", "construction")))
        R.p(f"From t={first[0] / H:.1f} h to t={last[0] / H:.1f} h:")
        R.table(["owner", "sectors", "contested", "stations", "defence", "defence planned", "shipyards", "wharfs",
                 "factories", "under construction"], rows)
        hourly = collections.defaultdict(dict)
        for r in tr:
            hourly[int(t(r) // H)][r["owner"]] = int(num(r["sectors"], 0))
        owners = sorted({o for v in hourly.values() for o in v if v.get(o)})
        R.p("Sectors owned, last snapshot of each game hour:")
        R.table(["h"] + owners, [[h] + [hourly[h].get(o, 0) for o in owners] for h in sorted(hourly)])
    else:
        R.p("No territory snapshots.")
    if ch:
        c = collections.Counter((r["oldowner"], r["newowner"]) for r in ch)
        R.p(f"Sector true-owner changes: {len(ch)}; to Xenon/Kha'ak {sum(1 for r in ch if r['newowner'] in XENON)}, "
            f"from Xenon/Kha'ak {sum(1 for r in ch if r['oldowner'] in XENON)}; during the kill window "
            f"{sum(1 for r in ch if P.ks <= t(r) < P.ke)}.")
        R.table(["from", "to", "changes"], [(a, b, n) for (a, b), n in c.most_common(20)])


def stats_deltas(stats):
    """key (scope, key) -> list of (session, time, value)."""
    s = collections.defaultdict(list)
    for r in stats:
        s[(r["scope"], r["key"])].append((r["session"], t(r), num(r["value"], 0)))
    return s


def stat_total(S, key, scope="all"):
    v = S.get((scope, key))
    return v[-1][2] if v else None


def builders(R, D, P):
    R.h("6. Builders: time to CV, completions, F1 trickle, F2 failsafe (spec 10)")
    bs, ev, S = D["builds"], D["build_events"], stats_deltas(D["stats"])
    if bs:
        seq = collections.defaultdict(list)
        for r in bs:  # by seed: the component id (bs) is renumbered on every load
            seq[r["seed"]].append(r)
        tcv, waits_res, inside_n = [], [], collections.Counter()
        for k, rs in seq.items():
            rs.sort(key=t)
            wcv = [t(r) for r in rs if truthy(r["waitcv"])]
            got = [t(r) for r in rs if not isnull(r["cv"]) or truthy(r["isbuilding"])]
            if wcv:
                after = [g for g in got if g >= wcv[0]]
                tcv.append(((after[0] - wcv[0]) / 60.0 if after else None, truthy(rs[0]["inside"])))
            wr = [r for r in rs if truthy(r["waitres"])]
            if wr:
                waits_res.append((num(wr[-1]["buildage"], 0) / H, truthy(wr[-1]["inside"])))
            inside_n[truthy(rs[0]["inside"])] += 1
        got = [x for x, _ in tcv if x is not None]
        R.p(f"Active build storages seen: {len(seq)} (inside own territory {inside_n[True]}, outside {inside_n[False]}). "
            f"Waited for a CV: {len(tcv)}; got one: {len(got)}; median wait {f1(statistics.median(got) if got else None)} min, "
            f"p90 {f1(quantile(got, 0.9) if got else None)} min; still waiting at the end of the data: {len(tcv) - len(got)}.")
        for ins in (True, False):
            xs = [a for a, i in waits_res if i == ins]
            if xs:
                R.p(f"Builds waiting for wares, {'inside' if ins else 'outside'} own territory: {len(xs)}, build age at "
                    f"last wait median {f1(statistics.median(xs), 2)} h, max {f1(max(xs), 2)} h "
                    f"(F1 starts at 3 h inside / 1.5 h outside and aims to finish by 4 h).")
        # build progress columns (absent in older logs): module completions = rises of modsbuilt per build
        done, last_done = collections.Counter(), {}
        for k, rs in seq.items():
            mb = [(t(r), num(r.get("modsbuilt"), None)) for r in rs if num(r.get("modsbuilt"), None) is not None]
            done[k] = sum(1 for (_, a), (_, b) in zip(mb, mb[1:]) if b > a)
            ups = [tt for (_, a), (tt, b) in zip(mb, mb[1:]) if b > a]
            if ups:
                last_done[k] = (ups[-1], t(rs[-1]))
        if any("modsbuilt" in rs[0] for rs in seq.values()):
            gaps = [(e - u) / 60.0 for u, e in last_done.values()]
            R.p(f"Module completions seen (modsbuilt rises between 10-min samples): {sum(done.values())} over "
                f"{sum(1 for v in done.values() if v)} of {len(seq)} builds; minutes from a build's last completion "
                f"to its last sample: median {f1(statistics.median(gaps) if gaps else None)}, "
                f"max {f1(max(gaps) if gaps else None)} (CVs are thought to stay ~60 min after the last work).")
    else:
        R.p("No active build storages recorded.")
    if ev:
        c = collections.Counter((r["event"], "inside" if truthy(r["inside"]) else "outside") for r in ev)
        R.table(["build event", "own territory", "count"], [(a, b, n) for (a, b), n in sorted(c.items())])
        R.table(["owner", "finished", "cancelled"],
                [(o, sum(1 for r in ev if r["owner"] == o and r["event"] == "finished"),
                  sum(1 for r in ev if r["owner"] == o and r["event"] == "cancelled"))
                 for o in sorted({r["owner"] for r in ev})])
    R.p(f"Core counters (last value): TrickleTicks {stat_total(S, '$TrickleTicks')}, TrickleWaresAdded "
        f"{stat_total(S, '$TrickleWaresAdded')}, CVSpawns {stat_total(S, '$CVSpawns')}, CVSpawnFailed "
        f"{stat_total(S, '$CVSpawnFailed')}.")
    # F2: new CVs vs the faction's CV count just before
    gd, cvs, ships, losses = D["guards"], D["cvs"], D["ships"], D["losses"]
    ncv = collections.defaultdict(list)
    for r in gd:
        ncv[r["owner"]].append((t(r), int(num(r["ncv"], 0))))
    for v in ncv.values():
        v.sort()
    zero_hours = {o: sum(1 for _, n in v if n == 0) * 5 / 60.0 for o, v in ncv.items()}
    zf = [(o, f1(h, 2)) for o, h in sorted(zero_hours.items()) if h > 0]
    R.p("Hours with ZERO CVs per faction (5-min samples): " + (", ".join(f"{o} {h}" for o, h in zf) if zf else "none") + ".")
    # new CVs: job ship activated, or first seen by the census with a birth time at most 35 min before
    # (an F2 spawn may not raise event_job_ship_activated; the census runs every 30 min). Ships born in
    # the first 2 game minutes are the galaxy's starting CVs.
    newcv, seen = [], set()
    for r in sorted((r for r in ships if r["role"] == "cv"), key=t):
        born = num(r.get("born"), -1)
        fresh = r["src"] == "activated" or (r["src"] == "census" and born >= 120 and 0 <= t(r) - born <= 35 * 60)
        if fresh and r["seed"] not in seen:
            seen.add(r["seed"])
            newcv.append(r)
    deployed = {r["idcode"] for r in cvs if truthy(r["deployed"])}
    # target is set for a DeployToStation order, current or queued (older probes: current only)
    deploying = {r["idcode"] for r in cvs if r["order"] == "DeployToStation" or not isnull(r.get("target"))}
    dead = {r["idcode"] for r in losses if r["role"] == "cv" and combat(r)}
    rows = []
    for r in newcv:
        tb = t(r) if r["src"] == "activated" else num(r.get("born"), t(r))
        prev = [n for tt, n in ncv.get(r["owner"], []) if tt <= tb]
        rows.append((f1(tb / H, 2), r["owner"], r["idcode"], r["src"], prev[-1] if prev else "?",
                     "yes" if r["idcode"] in deploying else "no", "yes" if r["idcode"] in deployed else "no",
                     "yes" if r["idcode"] in dead else "no"))
    if rows:
        R.p("New CVs (job ship activated, or registered by the census within 35 min of their birth; game h = "
            "activation or birth time). F2 spawns should appear only where the faction had 0 CVs just before:")
        R.table(["game h", "owner", "idcode", "seen by", "faction CVs before", "got DeployToStation", "deployed",
                 "lost"], rows[:60])
    f2_spawns(R, D)


def f2_spawns(R, D):
    """Each F2 attempt (cvspawns.csv, signalled by the core) followed to its outcome by idcode."""
    sp = sorted(D["cvspawns"], key=t)
    if not sp:
        R.p("F2 attempts (cvspawns.csv): none recorded.")
        return
    c = collections.Counter((r["owner"], r["result"]) for r in sp)
    R.table(["owner", "spawned", "no spawn station", "job refused", "spawn failed"],
            [(o, c[(o, "spawned")], c[(o, "nostation")], c[(o, "refused")], c[(o, "spawnfailed")])
             for o in sorted({r["owner"] for r in sp})])
    cvs, ev, losses = D["cvs"], D["build_events"], D["losses"]
    rows, n = [], collections.Counter()
    for r in (r for r in sp if r["result"] == "spawned"):
        ts, cv, site = t(r), r["idcode"], r["baseidcode"]
        mine = [x for x in cvs if x["idcode"] == cv and t(x) >= ts]
        orders = [x for x in mine if x["order"] == "DeployToStation" or not isnull(x.get("target"))]
        to_site = any(x["targetidcode"] == site for x in orders)
        dep = [t(x) for x in mine if truthy(x["deployed"])]
        fin = [t(x) for x in ev if x["event"] == "finished" and x["buildobjectidcode"] == site and t(x) >= ts]
        lost = [x for x in losses if x["idcode"] == cv and t(x) >= ts]
        n["spawned"] += 1
        n["to site"] += to_site
        n["other site"] += bool(orders) and not to_site
        n["deployed"] += bool(dep)
        n["site finished"] += bool(fin)
        n["lost"] += bool(lost) and combat(lost[0])
        rows.append((f1(ts / H, 2), r["owner"], cv, r["sitesector"], "yes" if truthy(r["inside"]) else "no",
                     "yes" if truthy(r["siteflag2"]) else "no", r["jumps"], "yes" if to_site else ("other" if orders else "no"),
                     f1((dep[0] - ts) / 60.0) if dep else "-", f1((fin[0] - ts) / H, 2) if fin else "-",
                     (lost[0]["killmethod"] or "lost") if lost else "-"))
    R.p(f"F2 spawned CVs: {n['spawned']}; ordered to their site {n['to site']}, to another site {n['other site']}; "
        f"deployed {n['deployed']}; site finished {n['site finished']}; lost in combat {n['lost']}. "
        "(Outcomes come from the 5-min cvs.csv samples, so a CV that deploys or dies within 5 min of spawning "
        "may show no order.)")
    R.table(["game h", "owner", "idcode", "site sector", "site inside", "site flag2", "jumps", "to site",
             "min to deploy", "h to finish", "lost"], rows[:60])


def guards(R, D, P):
    R.h("7. Builder guards (spec 10)")
    gd, ships, losses, cvs = D["guards"], D["ships"], D["losses"], D["cvs"]
    S = stats_deltas(D["stats"])
    R.p("Core counters (last value): " + ", ".join(f"{k} {stat_total(S, '$' + k)}" for k in
                                                   ("GuardSquadsSpawned", "GuardAssigned", "GuardReleased", "GuardPromoted", "GuardSquadsLost")) + ".")
    greg = [r for r in ships if r["role"].startswith("guard")]
    gloss = [r for r in losses if r["role"].startswith("guard")]
    if not greg and not gd:
        R.p("No guard ships seen (guard jobs unknown to the probe, or none spawned).")
    owners = sorted({r["owner"] for r in greg} | {r["owner"] for r in gd if num(r["lead"], 0) + num(r["l2"], 0) > 0})
    rows = []
    for o in owners:
        reg = collections.Counter(r["role"] for r in greg if r["owner"] == o)
        lost = collections.Counter(r["role"] for r in gloss if r["owner"] == o)
        seq = sorted((t(r), r) for r in gd if r["owner"] == o)
        assign = release = promo = squadlost = 0
        prev = None
        back_to_patrol = 0
        for _, r in seq:
            esc = num(r["leadescorting"], 0) + num(r["l2escorting"], 0) > 0
            if prev is not None:
                pesc = num(prev["leadescorting"], 0) + num(prev["l2escorting"], 0) > 0
                if esc and not pesc:
                    assign += 1
                if pesc and not esc:
                    release += 1
                    if r["leadorder"] == "Patrol" or r["l2order"] == "Patrol":
                        back_to_patrol += 1
                if num(prev["lead"], 0) > 0 and num(r["lead"], 0) == 0 and num(r["l2"], 0) > 0:
                    promo += 1
                if num(prev["lead"], 0) + num(prev["l2"], 0) > 0 and num(r["lead"], 0) + num(r["l2"], 0) == 0:
                    squadlost += 1
            prev = r
        ms = [int(num(r["m"], 0)) for _, r in seq]
        ss = [int(num(r["s"], 0)) for _, r in seq]
        rows.append((o, reg["guard_lead"], reg["guard_l2"], reg["guard_m"], reg["guard_s"],
                     sum(lost.values()), assign, release, back_to_patrol, promo, squadlost,
                     f"{min(ms) if ms else '-'}..{max(ms) if ms else '-'}", f"{min(ss) if ss else '-'}..{max(ss) if ss else '-'}"))
    if rows:
        R.p("Per faction. Registered = guard ships seen (squad spawns, respawns, and wing reinforcements built at shipyards). "
            "Assign/release/promotion/squad loss are observed transitions in the 5-min samples.")
        R.table(["owner", "lead reg.", "l2 reg.", "M reg.", "S reg.", "guards lost", "assignments seen", "releases seen",
                 "release -> Patrol", "lead lost, l2 alive", "squad lost (both L)", "M alive range", "S alive range"], rows)
    # CV survival with vs without escort
    esc = collections.defaultdict(lambda: [0, 0])
    for r in cvs:
        e = esc[r["idcode"]]
        e[0] += 1
        e[1] += truthy(r["escorted"])
    lost = {r["idcode"] for r in losses if r["role"] == "cv" and combat(r)}
    lost_esc = {r["idcode"]: num(r.get("escortsamples"), 0) for r in losses if r["role"] == "cv"}
    grp = {"escorted (ever)": [0, 0.0, 0], "never escorted": [0, 0.0, 0]}
    for idc, (n, ne) in esc.items():
        g = "escorted (ever)" if ne > 0 or lost_esc.get(idc, 0) > 0 else "never escorted"
        grp[g][0] += 1
        grp[g][1] += n * 5 / 60.0
        grp[g][2] += idc in lost
    R.p("CV survival with vs without a guard escort (CV-hours from 5-min samples):")
    R.table(["CVs", "count", "CV-hours", "lost", "losses /10 CV-h"],
            [(k, v[0], f1(v[1], 1), v[2], f1(rate(v[2], v[1], 10), 2)) for k, v in grp.items()])
    escd = collections.Counter()
    for r in cvs:
        if truthy(r["escorted"]):
            escd["escorted samples"] += 1
            escd["... with a site in a tier-2 flagged sector (the core's escort rule)"] += (not isnull(r.get("target")) and truthy(r["targetflag2"]))
    if escd:
        R.table(["", "samples"], list(escd.items()))


def danger(R, D, P):
    R.h("8. Danger map: flags, flips, misses, highway transits, L/XL (spec 10)")
    dg, fl, losses, de = D["danger"], D["danger_flips"], D["losses"], D["dangerentries"]
    if dg:
        f1s = [num(r["flag1"], 0) for r in dg]
        f2s = [num(r["flag2"], 0) for r in dg]
        nx1 = [num(r["flag1_nonxen"], 0) for r in dg]
        span = (t(dg[-1]) - t(dg[0])) / H if len(dg) > 1 else 0
        ages = [num(r["scanmin"], -1) for r in dg if num(r["scanmin"], -1) >= 0]
        R.p(f"Samples {len(dg)}; sectors in map {int(num(dg[-1]['nsectors'], 0))}; flagged tier1 median {f1(statistics.median(f1s), 0)} "
            f"(non-Xenon-owned {f1(statistics.median(nx1), 0)}), tier2 median {f1(statistics.median(f2s), 0)}; "
            f"flips {len(fl)} ({f1(rate(len(fl), span), 1)} /h). Oldest scan age median {f1(statistics.median(ages) if ages else None, 0)} s "
            f"(about one pass interval + pass duration; frozen while the core is off).")
    else:
        R.p("No danger-map samples (core danger map missing?).")
    econ = [r for r in losses if combat(r) and r["role"] in ("trader", "miner")]
    rows = []
    for c in COHORTS:
        rs = [r for r in econ if r["cohort"] == c and P.on(t(r))]
        own = sum(1 for r in rs if truthy(r["ownsector"]))
        enemy = sum(1 for r in rs if not truthy(r["ownsector"]) and truthy(r["enemysector"]))
        tier = 1 if c == "tier1" else 2
        flagged = sum(1 for r in rs if not truthy(r["ownsector"]) and not truthy(r["enemysector"]) and truthy(r[f"flag{tier}"]))
        miss = sum(1 for r in rs if not truthy(r["ownsector"]) and not truthy(r["enemysector"]) and not truthy(r[f"flag{tier}"]))
        rows.append((c, len(rs), own, enemy, flagged, miss, pct(miss, len(rs))))
    R.p("Combat losses of traders/miners by where they died (core-on time). 'Flagged safe' = not own, not enemy-owned, "
        "and the sector's flag for the ship's tier (tier 2 for vanilla) was off: danger-map misses for the safe cohort.")
    R.table(["cohort", "losses", "own sector", "enemy-owned", "flagged", "flagged safe (miss)", "miss share"], rows)
    if de:
        big = [r for r in de if r["class"] in ("ship_l", "ship_xl") and P.on(t(r))]
        sm = [r for r in de if r["class"] in ("ship_s", "ship_m") and P.on(t(r))]
        R.p(f"Safe-cohort entries into sectors unsafe for them (core-on): L/XL {len(big)} (should be ~0: flips mid-trip only), "
            f"S/M {len(sm)}, of which entering on a local highway (zone H) {sum(1 for r in sm if r['zonecode'] == 'H')}.")
        lost = collections.defaultdict(list)
        for r in losses:
            lost[(r["idcode"], r["sector"])].append(t(r))
        died = sum(1 for r in sm if any(0 <= x - t(r) <= 900 for x in lost.get((r["idcode"], r["sector"]), [])))
        R.p(f"S/M safe-cohort transits into unsafe sectors that ended in a loss there within 15 min: {died} of {len(sm)} "
            f"({pct(died, len(sm))}).")
        if big:
            R.table(["owner", "class", "sector", "flag1", "flag2", "enemy", "order"],
                    [(r["owner"], r["class"], r["sector"], r["flag1"], r["flag2"], r["enemy"], r["order"]) for r in big[:20]])


def reload_check(R, D):
    R.h("9. Save / reload continuity (spec 10)")
    stats, snap, perf = D["stats"], D["ship_snap"], D["perf"]
    sess = sorted({r["session"] for r in perf + snap + stats}, key=lambda s: num(s, 0))
    if len(sess) < 2:
        R.p("Only one load in the data: no reload to check.")
        return
    R.p("Loads in load order, after dropping each earlier load's rows from the game time a later load starts at.")
    for a, b in zip(sess, sess[1:]):
        pa = [r for r in perf if r["session"] == a]
        pb = [r for r in perf if r["session"] == b]
        line = f"Load {a} -> {b}: "
        if pa and pb:
            line += (f"game time {f1(t(pa[-1]) / H, 2)} h -> {f1(t(pb[0]) / H, 2)} h; tracked ships {pa[-1]['tracked']} -> "
                     f"{pb[0]['tracked']}; ship records {pa[-1]['infos']} -> {pb[0]['infos']}; DangerVersion "
                     f"{pa[-1]['dangerversion']} -> {pb[0]['dangerversion']}. ")
        sa = {}
        for r in stats:
            if r["session"] == a:
                sa[(r["scope"], r["key"])] = num(r["value"], 0)
        sb = {}
        for r in stats:
            if r["session"] == b and (r["scope"], r["key"]) not in sb:
                sb[(r["scope"], r["key"])] = num(r["value"], 0)
        drops = [k for k in sa if k in sb and sb[k] < sa[k]]
        line += f"$Stats keys carried over {sum(1 for k in sa if k in sb)} of {len(sa)}, decreased {len(drops)}. "
        la = last_by_key([r for r in snap if r["session"] == a], key=lambda r: (r["idcode"], r["seed"]))
        fb = {}
        for r in sorted((r for r in snap if r["session"] == b), key=t):
            fb.setdefault((r["idcode"], r["seed"]), r)
        both = [k for k in la if k in fb]
        kept = sum(1 for k in both if num(fb[k]["trades"], 0) >= num(la[k]["trades"], 0))
        line += f"Ships in the last snapshot before and the first after: {len(both)} of {len(la)}"
        line += "." if R.no_trades else f"; trade counters kept {kept} ({pct(kept, len(both))})."
        R.p(line)
    R.p("If the game was reloaded from an older save, counters roll back to that save; that is expected, a reset to 0 is not.")


def player_ships(R, D, P):
    R.h("10. Player ships untouched (spec 10)")
    pf = [r for r in D["fleet"] if r.get("owner") == "player"]
    if not pf:
        R.p("No player trade/mine ships sampled. The probe cannot see filter decisions per ship; only the "
            "player's own traders/miners' idle share and trade rate (should not change with the kill switch).")
        return
    rows = []
    for name, cond in (("core on", P.on), ("kill window", lambda x: P.ks <= x < P.ke)):
        rs = [r for r in pf if cond(t(r))]
        n = sum(num(r["n"], 0) for r in rs)
        rows.append((name, int(n), pct(sum(num(r["idle"], 0) for r in rs), n), f1(rate(sum(num(r["trades"], 0) for r in rs), n), 3)))
    R.table(["period", "samples", "idle share", "trades /sample"], rows, trade=("trades /sample",))
    R.trades_note()


def performance(R, D):
    R.h("11. Performance (spec 10)")
    perf, S = D["perf"], stats_deltas(D["stats"])
    if not perf:
        R.p("No perf rows.")
        return
    import datetime
    rows = []
    prev = None
    for r in perf:
        try:
            wall = datetime.datetime.strptime(r["systime"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            wall = None
        if prev and prev[0] == r["session"] and wall and prev[2]:
            dw = (wall - prev[2]).total_seconds()
            dg = t(r) - prev[1]
            if dw > 0:
                rows.append((dg / dw, num(r["setafactor"], 1), truthy(r["seta"])))
        prev = (r["session"], t(r), wall)
    if rows:
        seta = [g / f for g, f, a in rows if a and f]
        nose = [g for g, f, a in rows if not a]
        R.p(f"Game seconds per wall second: median {f1(statistics.median([g for g, _, _ in rows]), 2)}; "
            f"with SETA, share of the SETA factor reached: median {f1(statistics.median(seta) if seta else None, 2)}; "
            f"without SETA: median {f1(statistics.median(nose) if nose else None, 2)} (1.0 = no slowdown).")
    fc = S.get(("all", "$FilterCalls"), [])
    rates = []
    for (s1, t1, v1), (s2, t2, v2) in zip(fc, fc[1:]):
        if s1 == s2 and t2 > t1 and v2 >= v1:
            rates.append((v2 - v1) / ((t2 - t1) / 60.0))
    if rates:
        R.p(f"Filter calls per game minute: median {f1(statistics.median(rates), 0)}, p90 {f1(quantile(rates, 0.9), 0)}.")
    hits, miss = stat_total(S, "$RouteCacheHits"), stat_total(S, "$RouteCacheMisses")
    if hits is not None or miss is not None:
        R.p(f"Route cache hits {hits}, misses {miss} ({pct(hits or 0, (hits or 0) + (miss or 0))} hit rate).")
    keys = sorted({k for (sc, k) in S if sc == "all"})
    if keys:
        R.p("Core counters, last value: " + ", ".join(f"{k.lstrip('$')} {int(S[('all', k)][-1][2])}" for k in keys) + ".")
    tr = max(perf, key=lambda r: num(r.get("tradeevents"), 0))
    R.p(f"Trade events seen: {tr['tradeevents']} (tracked ship side {tr['tradetracked']}, untracked ship side "
        f"{tr['tradeuntracked']}, no buyer/seller {tr['tradenull']})"
        + (f" -- {R.trades_why()}." if R.trades_why() else "."))


def trip_died(r):
    """A trip that ended in a combat-like death (killmethod / killer as in combat(); removed, timed out
    and the other non-combat methods do not count)."""
    return (r.get("outcome", "").startswith("died")
            and combat({"killmethod": r.get("killmethod"), "killer": r.get("killerowner")}))


def escort_effect(R, D):
    R.h("7b. CV escort effect")
    trips, cmb, gk, cvs = D["cvtrips"], D["combat"], D["guardkills"], D["cvs"]
    if not trips and not cmb and not gk:
        R.p("No cvtrips.csv / combat.csv / guardkills.csv rows (probe older than these metrics, or the listener "
            "cues are missing in this save — see LISTENER CUES in summary.log).")
        return
    if trips:
        grp = collections.defaultdict(collections.Counter)
        for r in trips:
            share = num(r.get("escshare"), -1)
            g = ("not observed before arrival" if share < 0 else "escorted (>50% of samples)" if share > 0.5
                 else "partly escorted" if share > 0 else "never escorted")
            out = r.get("outcome", "?")
            if out.startswith("died") and not trip_died(r):
                out = "removed (not combat)"
            grp[g][out] += 1
        outs = ["reached", "died_enroute", "died_deployed", "removed (not combat)", "retargeted", "cancelled"]
        R.p("CV trips by escort share x outcome (a trip is one CV and one target station; escort share = escorted "
            "5-min samples before deployment; 'not observed before arrival' = no sample before the CV was seen "
            "deployed, so its escort is unknown). died_* = combat-like deaths only (a killer known or a hit kill "
            "method); removed / timed out and other non-combat ends are 'removed (not combat)'.")
        R.table(["escort"] + outs + ["trips", "died %"],
                [(g, *[c[o] for o in outs], sum(c.values()), f1(100.0 * (c["died_enroute"] + c["died_deployed"]) / max(1, sum(c.values())), 0))
                 for g, c in sorted(grp.items())])
        dang = collections.defaultdict(lambda: [0, 0])
        for r in trips:
            k = "max danger " + {"0": "none", "1": "flagged (tier 2)",
                                 "2": "xenon-owned or contested (incl. Kha'ak)"}.get(str(int(num(r.get("maxdanger"), 0))), "?")
            dang[k][0] += 1
            dang[k][1] += trip_died(r)
        R.table(["trip", "count", "died (combat)"], [(k, v[0], v[1]) for k, v in sorted(dang.items())])
    if cmb:
        def who(r):
            if truthy(r.get("escorted")):
                return "escorted"
            if r.get("role") != "cv" and truthy(r.get("guardassigned")):
                return "squad has a CV"
            return "alone" if r.get("role") == "cv" else "squad free"
        c = collections.Counter((r.get("role", "?"), who(r)) for r in cmb)
        R.p("Attacked (<= 1 row per victim per 60 s; for guards 'squad has a CV' is the faction squad's `$hascv`, "
            "not proof that this guard escorts): " + ", ".join(f"{k[0]} {k[1]} {v}" for k, v in sorted(c.items())) + ".")
        ao = collections.Counter(r.get("attowner", "?") for r in cmb)
        R.p("Attackers by owner: " + ", ".join(f"{k} {v}" for k, v in ao.most_common(6)) + ".")
    if gk:
        kc = collections.Counter(r.get("victimowner", "?") for r in gk)
        R.p(f"Guard kills: {len(gk)} (victim owners: " + ", ".join(f"{k} {v}" for k, v in kc.most_common(6)) + ").")
    nes = collections.Counter(r.get("noescort") for r in cvs if r.get("noescort"))
    if nes:
        R.p("CV samples by escort reason (cvs.csv noescort; the core escorts only to tier-2 flagged sites): "
            + ", ".join(f"{k} {v}" for k, v in nes.most_common()) + ".")


def coverage(R):
    R.h("Coverage of spec 10")
    R.table(["test case", "where"], [
        ("Cohort A/B: lifetime, losses per ship-hour, trades per ship", "section 1"),
        ("Boxed-in factions not idling", "section 2"),
        ("Kill switch 4-5 h: losses, product / input stocks, recovery", "section 3, 4"),
        ("Territory and expansion per faction", "section 5"),
        ("F1 inside vs outside, time to CV, completions; F2 at zero CVs and spawned CV reaching its site", "section 6"),
        ("Guards: spawn, assignment, release to patrol, promotion, squad loss and respawn, wing reinforcement; CV survival with/without escort", "section 7"),
        ("CV escort effect: trips by escort share, attacks, guard kills, why a CV is not escorted", "section 7b"),
        ("Danger-map misses, highway transits, L/XL never crossing danger", "section 8"),
        ("Save/reload keeps state", "section 9"),
        ("Player ships untouched", "section 10 (indirect only)"),
        ("Performance", "section 11"),
    ])


TRADE_AB = ("trades /ship-h", "median trades /ship", "p90 trades /ship", "ships with 0 trades")

FILES = ["ships", "ship_snap", "losses", "fleet", "dangerentries", "stations", "territory", "territory_changes",
         "builds", "build_events", "cvs", "cvspawns", "guards", "danger", "danger_flips", "stats", "perf",
         "cvtrips", "combat", "guardkills"]


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        sys.exit(1)
    d = args[0]
    if not os.path.isdir(d):
        sys.exit(f"error: LOGDIR {d!r} does not exist or is not a folder")
    out = args[args.index("--out") + 1] if "--out" in args else None
    override = None
    if "--kill" in args:
        i = args.index("--kill")
        override = (float(args[i + 1]), float(args[i + 2]))
    D = {n: read(d, n + ".csv") for n in FILES}
    summ = read_summary(d)
    if not any(D.values()):
        sys.exit(f"error: no probe CSV rows in {d!r} (wrong folder, or the game ran without -scriptlogfiles)")
    loads = normalise_loads(D, summ)
    ks, ke = kill_window(summ, D["fleet"], override)
    end = max([t(r) for n in ("fleet", "perf", "ship_snap") for r in D[n]] or [ke])
    P = Periods(ks, ke, end)
    dt = fleet_dt(D["fleet"])
    R = MReport()
    if D["perf"]:
        R.no_trades = max(num(r.get("tradeevents"), 0) for r in D["perf"]) == 0
    else:
        R.no_trades = sum(num(r.get("trades"), 0) for r in D["fleet"]) == 0
    # probe versions before the per-sector listeners counted no trades; a save reloaded with the fixed
    # probe starts counting part-way through. Then the whole-run tables leave trades out (they would
    # read the silent hours as zero trades) and section 12 covers the listened time only.
    tfrom = trade_start(D["fleet"])
    t0 = min((t(r) for r in D["fleet"]), default=0)
    R.trade_from = tfrom if (tfrom is not None and tfrom > t0 + H) else None
    if R.trade_from is not None:
        R.no_trades = True
    R.p("# ATF economy safety v1: metrics report")
    R.p(f"Source: `{d}`")
    if R.trade_from is not None:
        R.p("")
        R.p(f"> **Trades counted only from game h {R.trade_from / H:.2f}** (the save was reloaded with the per-sector "
            "trade listeners part-way through). Whole-run tables leave trade columns out; see section 12.")
    elif R.no_trades:
        R.p("")
        R.p("> **" + "!" * 20 + " TRADE DATA MISSING " + "!" * 20 + "**")
        R.p("> No `event_trade_completed` was seen in this run (perf.csv `tradeevents` stayed 0). Probes before the "
            "per-sector listeners never counted trades: every trade column below is left out, not zero. Idle shares, losses and "
            "stock levels are unaffected.")
        print("WARNING: TRADE DATA MISSING: no event_trade_completed in this run; trade columns left out",
              file=sys.stderr)
    steps = [lambda: overview(R, D, P, loads, summ), lambda: ab(R, D, P, dt), lambda: boxed_in(R, D, P),
             lambda: kill_switch(R, D, P, dt), lambda: stations_health(R, D), lambda: territory(R, D, P),
             lambda: builders(R, D, P), lambda: guards(R, D, P), lambda: escort_effect(R, D), lambda: danger(R, D, P),
             lambda: reload_check(R, D), lambda: player_ships(R, D, P), lambda: performance(R, D),
             lambda: late_trades(R, D, P, dt), lambda: coverage(R)]
    for fn in steps:
        try:
            fn()
        except Exception as e:  # keep going: one malformed file should not hide the rest
            import traceback
            R.p(f"**section failed:** {e!r}")
            R.p("```")
            R.lines += traceback.format_exc().splitlines()[-4:]
            R.p("```")
    text = "\n".join(R.lines) + "\n"
    if out:
        with open(out, "w", encoding="utf-8") as f:
            f.write(text)
        print(f"wrote {out}")
    else:
        print(text)


if __name__ == "__main__":
    main()
