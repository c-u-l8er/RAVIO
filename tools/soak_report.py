#!/usr/bin/env python3
"""Turn `.ravio/soak.jsonl` into a verdict about §6.5 -- or refuse to.

The packet says plainly that "flat over 24 hours" is a claim nobody has
earned. This tool is what earning it looks like: it reads the samples the
renderer posted, and it will only say FLAT for a metric that actually did not
move. Everything else it names.

Rules it does not bend:

  * A span shorter than the window asked for is reported as short, never
    extrapolated. Eight good hours are eight hours, not "on track for 24".
  * Frame timing is read from FOREGROUND intervals only. Backgrounded, rAF is
    throttled and the 250 ms watchdog drives the loop instead, so those
    numbers describe a suspended tab. Averaging them in would flatter the
    result in exactly the direction the claim wants.
  * Samples are grouped by `sid` -- the page that produced them -- before
    anything else. Two viewers on one bridge write two clocks into one file.
  * Within a page, a drop in `uptime_s` is a reload, which ends a session.
    Growth is measured WITHIN a session; a reload that resets the heap is not
    evidence that the heap is stable.
  * A per-hour slope fitted over minutes is withheld, not printed. Refusing to
    extrapolate a short span has to work in BOTH directions, or the tool just
    cries wolf on every short run and stops being worth reading.

    python3 tools/soak_report.py [--hours 24] [--path .ravio/soak.jsonl]
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DEFAULT = HERE / ".ravio" / "soak.jsonl"

# Below this, a fitted per-hour slope says more about the fit than the metric.
MIN_SAMPLES, MIN_HOURS = 10, 0.5

# What we track, and what counts as growth worth naming. Counts should not
# grow at all -- the geometry pool is allocated once -- so the bar is low. The
# heap bar is deliberately loose: Chrome's usedJSHeapSize sawtooths with GC.
METRICS = [
    ("geometries", "info", 0.5, "pool is allocated once; growth is a leak"),
    ("textures", "info", 0.5, "CanvasTextures must be reused, not recreated"),
    ("programs", "info", 0.2, "shader programs should be compiled once"),
    ("calls", "info", 0.5, "draw calls per frame; the scene is static in count"),
    ("triangles", "info", 200.0, "varies with signs on screen; not a leak signal"),
    ("heap_mb", None, 2.0, "Chrome-only, quantised, sawtooths with GC"),
]


def parse_at(s):
    try:
        return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")
    except (ValueError, TypeError):
        return None


def load(path):
    rows = []
    if not path.exists():
        return rows
    for i, line in enumerate(path.open(), 1):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except ValueError:
            print("  ! line %d is not JSON; skipped" % i, file=sys.stderr)
            continue
        row["_at"] = parse_at(row.get("at"))
        if row["_at"] is not None:
            rows.append(row)
    rows.sort(key=lambda r: r["_at"])
    return rows


def sessions(rows):
    """Split into one list per page load.

    Group by `sid` FIRST. Two tabs pointed at one bridge post two independent
    `uptime_s` clocks into one file, and a naive split on "uptime went
    backwards" reads that interleave as one page reloading every minute --
    then averages two different heaps together and calls it growth. That
    happened on the first eleven samples ever collected.

    Within a sid, uptime going backwards is still a genuine reload.
    """
    groups, order = {}, []
    for r in rows:
        sid = r.get("sid") or "_nosid"
        if sid not in groups:
            groups[sid] = []
            order.append(sid)
        groups[sid].append(r)

    out = []
    for sid in order:
        cur, prev = [], None
        for r in groups[sid]:
            u = r.get("uptime_s")
            if prev is not None and isinstance(u, (int, float)) and u < prev - 1:
                out.append(cur)
                cur = []
            if isinstance(u, (int, float)):
                prev = u
            cur.append(r)
        if cur:
            out.append(cur)
    return out


def get(row, key, group):
    src = row.get(group) if group else row
    if group and not isinstance(src, dict):
        return None
    v = (src or {}).get(key)
    return v if isinstance(v, (int, float)) else None


def slope_per_hour(pairs):
    """Least squares on (hours, value). None when there is nothing to fit."""
    pts = [(h, v) for h, v in pairs if v is not None]
    if len(pts) < 3:
        return None
    n = len(pts)
    mx = sum(h for h, _ in pts) / n
    my = sum(v for _, v in pts) / n
    den = sum((h - mx) ** 2 for h, _ in pts)
    if den == 0:
        return None
    return sum((h - mx) * (v - my) for h, v in pts) / den


def report(rows, want_hours):
    if not rows:
        print("No samples. The page posts one a minute to POST /soak, once it "
              "has been loaded\nagainst a bridge that serves that route.")
        return 1

    t0, t1 = rows[0]["_at"], rows[-1]["_at"]
    span_h = (t1 - t0).total_seconds() / 3600.0
    sess = sessions(rows)

    print("RAVIO soak — %d samples over %.2f h" % (len(rows), span_h))
    print("  first  %s" % t0.strftime("%Y-%m-%d %H:%M:%S%z"))
    print("  last   %s" % t1.strftime("%Y-%m-%d %H:%M:%S%z"))
    pages = {r.get("sid") or "_nosid" for r in rows}
    print("  sessions (page loads): %d across %d distinct page%s"
          % (len(sess), len(pages), "" if len(pages) == 1 else "s"))
    if len(pages) > 1:
        print("  ! more than one page is posting. That is legal — they are")
        print("    separate viewers — but only ONE of them is the soak. Growth")
        print("    below is read from a single page, never across them.")
    if "_nosid" in pages:
        print("  ! samples without a sid, from a page loaded before sid existed;")
        print("    they are lumped together and may interleave two clocks.")

    # Gaps. A minute-cadence log with a 20-minute hole is not 20 minutes of
    # evidence that nothing happened.
    gaps = [(a["_at"], (b["_at"] - a["_at"]).total_seconds())
            for a, b in zip(rows, rows[1:])
            if (b["_at"] - a["_at"]).total_seconds() > 150]
    if gaps:
        print("  gaps > 2.5 min: %d, worst %.1f min"
              % (len(gaps), max(d for _, d in gaps) / 60.0))
        for at, d in gaps[:5]:
            print("      %s  +%.1f min" % (at.strftime("%H:%M:%S"), d / 60.0))
    else:
        print("  gaps > 2.5 min: none")

    # ---- frame timing, foreground intervals only -------------------------
    vis = [r for r in rows
           if (r.get("hidden_frac") or 0) < 0.05 and (r.get("win") or {}).get("n")]
    print("\nFrame time — %d of %d intervals were foreground" % (len(vis), len(rows)))
    if vis:
        p95s = sorted(r["win"]["ms_p95"] for r in vis
                      if r["win"].get("ms_p95") is not None)
        maxes = [r["win"]["ms_max"] for r in vis
                 if r["win"].get("ms_max") is not None]
        longs = sum(r["win"].get("long_50ms") or 0 for r in vis)
        fr = sum(r["win"].get("n") or 0 for r in vis)
        if p95s:
            print("  p95 across intervals: median %.1f ms, worst %.1f ms"
                  % (p95s[len(p95s) // 2], p95s[-1]))
        if maxes:
            print("  worst single frame:   %.1f ms" % max(maxes))
        print("  frames > 50 ms:       %d of %d (%.3f%%)"
              % (longs, fr, 100.0 * longs / fr if fr else 0.0))
    else:
        print("  nothing to report: every interval was backgrounded.")
        print("  A throttled tab's frame times are not the stream's. Leave the")
        print("  pane displayed if you want this number.")

    # ---- growth, within the longest session ------------------------------
    longest = max(sess, key=len)
    lt0 = longest[0]["_at"]
    lh = (longest[-1]["_at"] - lt0).total_seconds() / 3600.0
    # A slope needs a span comparable to the metric's own period. Below this,
    # the tool reports movement and declines to name a direction.
    enough = len(longest) >= MIN_SAMPLES and lh >= MIN_HOURS
    print("\nGrowth — longest unbroken session: %d samples, %.2f h%s"
          % (len(longest), lh,
             "" if enough else "  (below %d samples / %.2f h — slopes withheld)"
             % (MIN_SAMPLES, MIN_HOURS)))
    verdicts = {}
    for key, group, bar, why in METRICS:
        pairs = [((r["_at"] - lt0).total_seconds() / 3600.0, get(r, key, group))
                 for r in longest]
        vals = [v for _, v in pairs if v is not None]
        if not vals:
            print("  %-11s unrecorded — %s" % (key, why))
            verdicts[key] = "unrecorded"
            continue
        sl = slope_per_hour(pairs)
        if min(vals) == max(vals):
            # Exact equality means something at any sample count.
            tag = "FLAT"
        elif sl is None:
            tag = "too few samples"
        elif not enough:
            # A per-hour slope fitted over minutes is arithmetic, not evidence.
            # Three samples of a sawtoothing heap will happily report +31/h and
            # the tool would be crying wolf on every short run -- the same
            # overclaim as extrapolating a short span, pointed the other way.
            tag = "moved, span too short"
        elif sl > bar:
            tag = "GROWING %+.2f/h" % sl
        else:
            tag = "bounded %+.2f/h" % sl
        verdicts[key] = tag
        print("  %-11s %-21s first %s  last %s  min %s  max %s"
              % (key, tag, vals[0], vals[-1], min(vals), max(vals)))

    # ---- the claim -------------------------------------------------------
    print("\nVerdict")
    growing = [k for k, v in verdicts.items() if v.startswith("GROWING")]
    if lh + 1e-9 < want_hours:
        print("  %.2f h on record against %g h asked for. NOT EARNED — this is a"
              % (lh, want_hours))
        print("  partial reading, and a partial reading does not become the claim")
        print("  by being extrapolated.")
        if growing:
            print("  Already growing, and that much IS earned: %s"
                  % ", ".join(growing))
    elif growing:
        print("  %g h on record, but %s is growing. The claim FAILS."
              % (want_hours, ", ".join(growing)))
    else:
        print("  %g h unbroken with nothing growing. §6.5 is EARNED for the"
              % want_hours)
        print("  metrics above and for nothing else — this measures the renderer,")
        print("  not the bridge and not the encoder.")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="RAVIO soak report")
    ap.add_argument("--path", default=str(DEFAULT))
    ap.add_argument("--hours", type=float, default=24.0,
                    help="the span the claim needs (default 24)")
    args = ap.parse_args(argv)
    return report(load(Path(args.path)), args.hours)


if __name__ == "__main__":
    sys.exit(main())
