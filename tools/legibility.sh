#!/usr/bin/env bash
# Spec §6.3: sign legibility must be iterated against DECODED frames, not the
# canvas. This renders the real sign (world/sign.js) at the apparent widths a
# billboard occupies as it approaches, encodes at real stream settings, decodes,
# and reports per-region SSIM plus an ASCII view of the worst case.
#
# Why SSIM per REGION and not one number for the frame: a frame-wide score is
# dominated by the flat background, which encodes perfectly and hides the only
# thing being measured.
set -uo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$HOME/.cache/ravio-legibility}"
PORT=8891
mkdir -p "$OUT"; rm -f "$OUT"/*.png "$OUT"/*.mp4 "$OUT"/*.txt 2>/dev/null

python3 -m http.server "$PORT" --directory "$HERE/world" >/dev/null 2>&1 &
SRV=$!
trap 'kill $SRV 2>/dev/null' EXIT
sleep 1

echo "== rendering the real sign at approach sizes =="
google-chrome-stable --headless --disable-gpu --hide-scrollbars \
  --window-size=1920,1080 --screenshot="$OUT/source.png" \
  --virtual-time-budget=3000 \
  "http://127.0.0.1:$PORT/legibility.html" >/dev/null 2>&1
[ -s "$OUT/source.png" ] || { echo "FAILED: no screenshot"; exit 1; }
echo "   source.png $(stat -c%s "$OUT/source.png") bytes"

# Real stream settings. CBR, 2s GOP at 30fps, yuv420p -- 4:2:0 is the whole
# point of the test. Two rungs: the recommended 1080p30 rate, and a starved one
# to see where the type actually breaks.
encode () {  # $1 = kbps, $2 = tag
  ffmpeg -y -loglevel error -loop 1 -i "$OUT/source.png" -t 4 -r 30 \
    -c:v libx264 -preset veryfast -pix_fmt yuv420p -g 60 -keyint_min 60 \
    -b:v "$1k" -minrate "$1k" -maxrate "$1k" -bufsize "$((2*$1))k" -nal-hrd cbr \
    "$OUT/$2.mp4" 2>"$OUT/$2.enc.txt"
  # take a frame well after the first keyframe: the I-frame flatters the result
  ffmpeg -y -loglevel error -i "$OUT/$2.mp4" -vf "select=eq(n\,80)" \
    -vsync 0 -frames:v 1 "$OUT/$2.png" 2>/dev/null
}

for rate in 10000 4500 2000; do
  tag="r$rate"
  encode "$rate" "$tag"
  [ -s "$OUT/$tag.png" ] || { echo "  $rate kbps: DECODE FAILED"; continue; }
  echo "== $rate kbps =="
  ffmpeg -hide_banner -loglevel error -i "$OUT/source.png" -i "$OUT/$tag.png" \
    -lavfi "ssim=stats_file=$OUT/$tag.ssim.txt" -f null - 2>/dev/null
  python3 "$HERE/tools/legibility_report.py" \
    "$OUT/source.png" "$OUT/$tag.png" "$rate"
done

echo
echo "artifacts in $OUT"
