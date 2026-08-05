#!/usr/bin/env bash
# Start the local voice server on 127.0.0.1:17493.
#
# It must run under /usr/bin/python, NOT the asdf 3.13 that runs bridge.py:
# torch and transformers are installed for the system interpreter only, and
# the asdf one cannot see them. Getting this wrong produces a confusing
# ModuleNotFoundError for a package that is plainly installed.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
PY="${VOICEBOX_PYTHON:-/usr/bin/python}"

command -v ffmpeg >/dev/null || {
  echo "ffmpeg is required to decode what the browser records" >&2; exit 1; }

"$PY" - <<'EOF' || { echo "torch + transformers must be importable by $PY" >&2; exit 1; }
import importlib.util as u, sys
missing = [m for m in ("torch", "transformers", "numpy") if not u.find_spec(m)]
sys.exit(1 if missing else 0)
EOF

if curl -sf --max-time 2 http://127.0.0.1:17493/healthz >/dev/null 2>&1; then
  echo "already listening on 17493"
  exit 0
fi

exec "$PY" "$HERE/voicebox_server.py"
