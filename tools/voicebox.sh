#!/usr/bin/env bash
# Start the local voice server on 127.0.0.1:17493.
#
# It must run under /usr/bin/python, NOT the asdf 3.13 that runs bridge.py:
# torch and transformers are installed for the system interpreter only, and
# the asdf one cannot see them. Getting this wrong produces a confusing
# ModuleNotFoundError for a package that is plainly installed.
set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
# Prefer the venv that has kokoro-onnx. It was created with
# --system-site-packages, so it SEES the system torch/transformers rather than
# downloading a second multi-gigabyte copy, and adds only what Kokoro needs.
#
#   /usr/bin/python -m venv --system-site-packages ~/.cache/ravio-voice-venv
#   ~/.cache/ravio-voice-venv/bin/python -m pip install kokoro-onnx soundfile
#
# Note the pip package is `kokoro-onnx`, NOT `kokoro`: the torch build caps at
# Python <3.13 and both interpreters on this box are past that. The ONNX build
# has no such cap and needs no second torch.
VENV="${VOICEBOX_VENV:-$HOME/.cache/ravio-voice-venv}"
if [ -x "$VENV/bin/python" ]; then PY="${VOICEBOX_PYTHON:-$VENV/bin/python}"
else PY="${VOICEBOX_PYTHON:-/usr/bin/python}"; fi

# Kokoro's phonemiser. Without it kokoro-onnx cannot turn text into phonemes at
# all, and the server silently falls back to the worse voice -- which /healthz
# reports as `fallback: true` rather than hiding.
export ESPEAKNG_DATA_PATH="${ESPEAKNG_DATA_PATH:-/usr/share/espeak-ng-data}"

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
