"""Build the RAVIO handoff packet.

`zip` is NOT installed on this box -- use python's zipfile. Deterministic:
fixed 1980 timestamps, sorted entries, explicit modes, so two builds of the
same bytes produce a byte-identical archive and the digest means something.

Excludes the vendored engine (`world/assets/three.module.js`, 1.2 MB) and the
sky (2.9 MB): they are unmodified copies of files that already exist in the
music tree, `PROVENANCE.json` records exactly where, and shipping them would
make the packet 4 MB of somebody else's bytes.
"""

import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dist" / "RAVIO_M1_M2_PACKET.zip"

INCLUDE = [
    "docs/spec/README.md",
    "bridge.py",
    "narrator.py",
    "world/index.html",
    "world/sign.js",
    "world/space.js",
    "world/legibility.html",
    "world/assets/PROVENANCE.json",
    "tools/probe.py",
    "tools/dial_check.py",
    "tools/vendor.py",
    "tools/legibility.sh",
    "tools/legibility_report.py",
    "tools/legibility_motion.sh",
    "tools/motion_report.py",
    "tools/build_packet.py",
    "PACKET_README.md",
]


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    missing = [p for p in INCLUDE if not (ROOT / p).exists()]
    if missing:
        print("MISSING:", ", ".join(missing))
        return 1

    entries = []
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(INCLUDE):
            data = (ROOT / rel).read_bytes()
            info = zipfile.ZipInfo("RAVIO/" + rel, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data)
            entries.append((rel, len(data),
                            hashlib.sha256(data).hexdigest()[:16]))

    print("%s  (%d entries, %.1f KB)"
          % (OUT, len(entries), OUT.stat().st_size / 1024))
    print("sha256:", hashlib.sha256(OUT.read_bytes()).hexdigest())
    print()
    for rel, n, digest in entries:
        print("  %-34s %8d  %s" % (rel, n, digest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
