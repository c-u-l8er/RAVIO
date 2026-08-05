"""Dump the exact shapes RAVIO's bridge depends on, from the live console.

state_payload() (server.py:261) is not a versioned contract. This script is how
we find out what it really returns before the bridge assumes anything -- run it
again whenever a gauge goes null for no reason.
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from bridge import Amp  # noqa: E402


def main():
    amp = Amp(Path(__file__).resolve().parent.parent.parent / ".amp")
    state = amp.state()
    print("console_base:", amp.base)
    if not state:
        print("NO CONSOLE")
        return 1

    print("\n=== top-level keys ===")
    print(sorted(state.keys()))

    lanes = state.get("lanes") or []
    print("\n=== lane count:", len(lanes), "===")
    if lanes:
        first = lanes[0]
        print("\n=== lane[0] keys ===")
        print(sorted(first.keys()))
        print("\n=== lane[0] ratings (verbatim) ===")
        print(json.dumps(first.get("ratings"), indent=2)[:2500])
        print("\n=== lane[0] minus tasks (verbatim) ===")
        trimmed = {k: v for k, v in first.items()
                   if k not in ("tasks", "ratings")}
        print(json.dumps(trimmed, indent=2, default=str)[:2000])

    print("\n=== workers ===")
    print(json.dumps(state.get("workers"), indent=2, default=str)[:1200])

    for name in [ln.get("name") for ln in lanes[:2]]:
        print("\n=== /api/flow?lane=%s ===" % name)
        try:
            flow = amp._get("%s/api/flow?lane=%s" % (amp.base, name))
            print(json.dumps(flow, indent=2, default=str)[:1800])
        except Exception as exc:
            print("failed:", repr(exc))

    print("\n=== /api/workspaces ===")
    try:
        print(json.dumps(amp._get(amp.base + "/api/workspaces"),
                         indent=2, default=str)[:1200])
    except Exception as exc:
        print("failed:", repr(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
