"""Copy RAVIO's art + engine assets across the tree boundary, with provenance.

`~/Projects/` and `~/ProjectAmp2/` are separate git trees (spec §14). Assets are
COPIED, never symlinked: a symlink across trees breaks the static-serve model and
confuses both repos about what they contain.

Every copy is recorded in `world/assets/PROVENANCE.json` with its source path and
sha256, so "where did this 1.3 MB file come from" is answerable later and a drift
between the two trees is detectable rather than silent.

Idempotent: a file whose digest already matches is left alone.
"""

import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
DEST = HERE / "world" / "assets"
TM = Path.home() / "Projects" / "Travelmonstr"

# (candidate source paths, destination name, required?, why)
# Several assets exist in more than one place in the music tree (three.module.js
# has three byte-identical copies). First hit wins; the chosen path is recorded.
ASSETS = [
    ([TM / "site" / "assets" / "three.module.js",
      TM / "tools" / "road" / "three.module.js"],
     "three.module.js", True,
     "three.js r160 ES module, byte-identical across 3 copies in the music tree"),
    ([TM / "tools" / "road" / "backdrop.jpg",
      TM / "site" / "assets" / "banner.jpg"],
     "backdrop.jpg", True,
     "the cosmic sky; tools/road/backdrop.jpg is a verbatim copy of banner.jpg"),
    ([TM / "site" / "assets" / "ravio_logo_cool.svg",
      TM / "tools" / "motif" / "assets" / "ravio_logo_cool.svg"],
     "ravio_logo_cool.svg", False, "cyan RAVIO wordmark"),
    ([TM / "site" / "assets" / "ravio_logo_warm.svg",
      TM / "tools" / "motif" / "assets" / "ravio_logo_warm.svg"],
     "ravio_logo_warm.svg", False, "amber RAVIO wordmark"),
]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    record, missing, copied, skipped = [], [], 0, 0

    for candidates, name, required, why in ASSETS:
        dst = DEST / name
        src = next((c for c in candidates if c.exists()), None)
        if src is None:
            if required:
                missing.append(name)
                print("MISSING  %-24s REQUIRED -- looked in %d places"
                      % (name, len(candidates)))
            else:
                print("absent   %-24s (optional, skipped)" % name)
            continue
        digest = sha256(src)
        if dst.exists() and sha256(dst) == digest:
            skipped += 1
            print("ok       %-24s (unchanged)" % name)
        else:
            shutil.copy2(src, dst)
            copied += 1
            print("copied   %-24s %8.1f KB" % (name, dst.stat().st_size / 1024))
        record.append({
            "name": name, "source": str(src), "sha256": digest,
            "bytes": src.stat().st_size, "why": why,
        })

    (DEST / "PROVENANCE.json").write_text(json.dumps({
        "note": "Copied across a git-tree boundary. Never symlink. "
                "Re-run tools/vendor.py to refresh; a digest mismatch here "
                "against the source means the two trees have drifted.",
        "vendored_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "source_tree": str(TM),
        "assets": record,
    }, indent=2) + "\n")

    print("\ncopied=%d unchanged=%d missing_required=%d"
          % (copied, skipped, len(missing)))
    if missing:
        print("\nMISSING REQUIRED -- the renderer cannot start:", ", ".join(missing))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
