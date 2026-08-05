#!/usr/bin/env bash
# The static test is the EASY case: after the first GOP a still frame is nearly
# free, which is why it scored ~0.998 everywhere and proves little.
#
# A billboard APPROACHES. Every frame is a new scale, so the encoder cannot
# reuse blocks and the rate controller spends its bits on motion rather than on
# the type. That is the workload this measures.
#
# Method: synthesise the approach from the real sign at native resolution,
# encode it twice -- once effectively lossless, once at the real CBR stream
# settings -- and SSIM the two videos against each other. Any difference is
# encoder damage under motion, with the animation itself held identical.
set -uo pipefail

HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-$HOME/.cache/ravio-legibility}"
SIGN="$OUT/sign_native.png"
SECS=6
FPS=30

[ -s "$OUT/source.png" ] || { echo "run tools/legibility.sh first"; exit 1; }

# The 640px sign, upscaled back to native 1024x600 so the approach starts from
# real pixels rather than from an already-downscaled crop.
ffmpeg -y -loglevel error -i "$OUT/source.png" \
  -vf "crop=640:375:40:60,scale=1024:600:flags=lanczos" "$SIGN"

# Approach: 90px -> 900px wide over SECS, on the road's own background colour.
# eval=frame is what makes the scale change every frame -- the whole point.
MOTION="scale=w='90+810*t/$SECS':h=-2:eval=frame,\
pad=1920:1080:(1920-iw)/2:(1080-ih)/2:0x05060c,format=yuv420p"

echo "== building the approach ($SECS s @ ${FPS}fps, 90px -> 900px) =="
ffmpeg -y -loglevel error -loop 1 -i "$SIGN" -t "$SECS" -r "$FPS" \
  -vf "$MOTION" -c:v libx264 -preset veryslow -qp 0 "$OUT/motion_ref.mp4"
echo "   reference (qp 0) $(stat -c%s "$OUT/motion_ref.mp4") bytes"

for rate in 10000 4500 2000; do
  ffmpeg -y -loglevel error -loop 1 -i "$SIGN" -t "$SECS" -r "$FPS" \
    -vf "$MOTION" -c:v libx264 -preset veryfast -pix_fmt yuv420p \
    -g $((FPS*2)) -keyint_min $((FPS*2)) \
    -b:v "${rate}k" -minrate "${rate}k" -maxrate "${rate}k" \
    -bufsize "$((rate*2))k" -nal-hrd cbr "$OUT/motion_$rate.mp4"

  # luma SSIM across the WHOLE approach, plus the worst single frame -- an
  # average hides the frames where the rate controller ran out of bits, and
  # those are the ones a viewer notices.
  ffmpeg -hide_banner -loglevel info -i "$OUT/motion_ref.mp4" -i "$OUT/motion_$rate.mp4" \
    -lavfi "[0:v]format=gray[a];[1:v]format=gray[b];[a][b]ssim=stats_file=$OUT/m$rate.txt" \
    -f null - 2>"$OUT/m$rate.log"

  avg=$(grep -o "All:[0-9.]*" "$OUT/m$rate.log" | tail -1 | cut -d: -f2)
  worst=$(awk '{for(i=1;i<=NF;i++) if($i ~ /^All:/){split($i,a,":"); if(m==""||a[2]<m){m=a[2]; f=$1}}} END{print m" ("f")"}' "$OUT/m$rate.txt")
  size=$(stat -c%s "$OUT/motion_$rate.mp4")
  printf "   %-6s kbps  avg luma SSIM %-9s  worst frame %-22s %8d bytes\n" \
    "$rate" "${avg:-n/a}" "${worst:-n/a}" "$size"
done

echo
echo "== ASCII: the far end of the approach at the lowest rate =="
ffmpeg -y -loglevel error -i "$OUT/motion_2000.mp4" -vf "select=eq(n\,6)" \
  -vsync 0 -frames:v 1 "$OUT/motion_far.png"
python3 - "$OUT/motion_far.png" <<'EOF'
import subprocess, sys
cols, rows = 76, 20
p = subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-i",sys.argv[1],
  "-vf","crop=200:120:860:480,scale=%d:%d,format=gray"%(cols,rows),
  "-f","rawvideo","-"],capture_output=True)
ramp=" .:-=+*#%@"
for r in range(rows):
    print("   "+"".join(ramp[min(9,p.stdout[r*cols+c]*10//256)] for c in range(cols)
                        if r*cols+c < len(p.stdout)))
EOF
