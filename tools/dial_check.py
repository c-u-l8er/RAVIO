"""Does `evidence` actually move enough to be the dial? (spec §16.2)

The road's curvature is a pure readout of the dial's RATE (invariant 1). A dial
that almost never changes is a dead-straight road, which is honest but is not a
game. This measures the real event rate off disk instead of guessing:

  - how often a rung has EVER been recorded, per lane
  - how often any review/proposal lands (the candidate faster dial)
  - the raw milepost rate from the change feed, which calibrates §8 speed

Reads only. Never imports amp (a 20k-line module with import-time side effects
in a live tree); parses its state files directly.
"""

import json
import sqlite3
import sys
import time
from collections import Counter
from pathlib import Path

AMP = Path(__file__).resolve().parent.parent.parent / ".amp"
LADDER = ("spec", "in_tree", "live_local", "live_deployed", "external")


def load(path):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None


def iso_day(s):
    return str(s)[:10] if s else None


def main():
    print("amp home:", AMP, "\n")

    # --- every workspace, not just the one the console happens to show ---
    ws_dirs = sorted(p for p in (AMP / "ws").glob("*") if p.is_dir()) \
        if (AMP / "ws").is_dir() else []
    print("=== workspaces on disk:", len(ws_dirs), "===")
    all_lanes = {}
    roots = [("(root)", AMP)] + [(p.name, p) for p in ws_dirs]
    for name, root in roots:
        cfg = load(root / "config.json") or {}
        lanes = cfg.get("lanes") or {}
        if lanes:
            print("  %-16s %2d lanes: %s"
                  % (name, len(lanes), ", ".join(sorted(lanes))))
        for lane, row in lanes.items():
            all_lanes[lane] = (name, row)
    print("  TOTAL distinct lanes:", len(all_lanes), "\n")

    # --- directions: how many lanes even state a claim? ------------------
    with_dir = sum(1 for _, (_, r) in all_lanes.items()
                   if isinstance(r, dict) and r.get("direction"))
    print("=== lanes with an authored direction: %d of %d ===\n"
          % (with_dir, len(all_lanes)))

    # --- reviews / proposals: the candidate dials ------------------------
    print("=== ladder + review activity, per workspace ===")
    grand_rungs, grand_reviews, days = Counter(), 0, Counter()
    for name, root in roots:
        d = load(root / ".direction.json")
        if not isinstance(d, dict):
            continue
        reviews = d.get("reviews") or []
        proposals = d.get("proposals") or []
        rungs = Counter()
        for rv in reviews:
            if not isinstance(rv, dict):
                continue
            for key in ("rung", "claim_rung", "verdict_rung"):
                v = rv.get(key)
                if v in LADDER:
                    rungs[v] += 1
                    grand_rungs[v] += 1
                    days[iso_day(rv.get("at") or rv.get("created_at"))] += 1
                    break
        grand_reviews += len(reviews)
        if reviews or proposals:
            print("  %-16s reviews=%-4d proposals=%-4d rung-carrying=%d %s"
                  % (name, len(reviews), len(proposals), sum(rungs.values()),
                     dict(rungs) or ""))
    print("\n  ladder entries EVER recorded, all workspaces:",
          dict(grand_rungs) or "NONE by the keys guessed above")
    print("  total reviews:", grand_reviews)

    # Absence of evidence is not evidence of absence: if the guessed keys
    # found nothing, show what a review ACTUALLY carries before concluding.
    if not grand_rungs:
        for name, root in roots:
            d = load(root / ".direction.json")
            revs = (d or {}).get("reviews") or []
            if not revs:
                continue
            print("\n  --- %s: real review keys ---" % name)
            keys = Counter()
            for rv in revs:
                if isinstance(rv, dict):
                    keys.update(rv.keys())
            print("   ", dict(keys))
            print("    sample:", json.dumps(revs[-1], default=str)[:900])
            # any ladder word anywhere in the blob?
            blob = json.dumps(revs, default=str)
            print("    ladder words in the whole reviews blob:",
                  {w: blob.count('"%s"' % w) for w in LADDER})
            break
    real_days = sorted(k for k in days if k)
    if real_days:
        print("  rung events span %s .. %s across %d distinct days"
              % (real_days[0], real_days[-1], len(real_days)))
    print()

    # --- the change feed: what the milepost rate really is ---------------
    db_path = AMP / "amp.db"
    if not db_path.exists():
        print("no amp.db"); return 0
    db = sqlite3.connect("file:%s?mode=ro" % db_path, uri=True, timeout=5.0)
    try:
        total, lo, hi = db.execute(
            "SELECT COUNT(*), MIN(written_at), MAX(written_at)"
            " FROM revisions").fetchone()
        print("=== change feed (pruned to 20 revisions/doc) ===")
        print("  rows now: %s   span: %s .. %s" % (total, lo, hi))
        by_day = db.execute(
            "SELECT substr(written_at,1,10) d, COUNT(*)"
            "  FROM revisions GROUP BY d ORDER BY d DESC LIMIT 10").fetchall()
        print("\n  rows per day (most recent 10):")
        for day, n in by_day:
            bar = "#" * min(60, n // 4)
            print("    %s %6d %s" % (day, n, bar))
        if by_day:
            busiest = max(n for _, n in by_day)
            median = sorted(n for _, n in by_day)[len(by_day) // 2]
            print("\n  busiest day %d rows -> %.1f mileposts/hour"
                  % (busiest, busiest / 24.0))
            print("  median  day %d rows -> %.1f mileposts/hour"
                  % (median, median / 24.0))
            print("  at S=30 units and 15 u/s a sign passes every 2.0s,")
            print("  i.e. the road can absorb 1800 mileposts/hour at full tilt.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
