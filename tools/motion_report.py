"""Per-frame, sign-cropped SSIM across an approaching billboard.

WHY THIS EXISTS. The first motion run measured whole 1920x1080 frames and
reported avg luma SSIM 0.999999 -- BETTER than the static test, which is
backwards, because motion is supposed to be the hard case. The cause was the
exact mistake this project had already identified for the static test and then
reintroduced: most of each frame is flat background, flat background encodes
perfectly, and it drowns the only region under measurement.

So: the sign's rectangle is computed for each sampled frame from the animation's
own scale formula, and both videos are cropped to it before comparison. A number
that cannot be attributed to the sign is not evidence about the sign.
"""

import re
import subprocess
import sys
from pathlib import Path

W_FULL, H_FULL = 1920, 1080
SIGN_AR = 600 / 1024


def sign_rect(t, secs):
    """Mirror of the ffmpeg filter: w = 90 + 810*t/secs, centred, even dims."""
    w = 90 + 810 * t / secs
    h = w * SIGN_AR
    w, h = int(w) // 2 * 2, int(h) // 2 * 2
    x = (W_FULL - w) // 2 // 2 * 2
    y = (H_FULL - h) // 2 // 2 * 2
    return x, y, w, h


def ssim_frame(ref, test, n, rect):
    x, y, w, h = rect
    sel = "select=eq(n\\,%d)" % n
    crop = "crop=%d:%d:%d:%d,format=gray" % (w, h, x, y)
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "info", "-i", str(ref),
         "-i", str(test), "-lavfi",
         "[0:v]%s,%s[a];[1:v]%s,%s[b];[a][b]ssim" % (sel, crop, sel, crop),
         "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"All:([0-9.]+)", p.stderr or "")
    return float(m.group(1)) if m else None


def main():
    out = Path(sys.argv[1] if len(sys.argv) > 1
               else Path.home() / ".cache" / "ravio-legibility")
    secs, fps = 6, 30
    ref = out / "motion_ref.mp4"
    if not ref.exists():
        print("run tools/legibility_motion.sh first")
        return 1

    frames = [6, 24, 54, 90, 132, 174]
    print("  frame   t     sign px   %s" % "   ".join(
        "%7s" % ("%dk" % r) for r in (10000, 4500, 2000)))
    worst = {r: 1.0 for r in (10000, 4500, 2000)}
    for n in frames:
        t = n / fps
        rect = sign_rect(t, secs)
        cells = []
        for rate in (10000, 4500, 2000):
            test = out / ("motion_%d.mp4" % rate)
            s = ssim_frame(ref, test, n, rect) if test.exists() else None
            cells.append("%7s" % ("%.4f" % s if s is not None else "n/a"))
            if s is not None:
                worst[rate] = min(worst[rate], s)
        print("  %5d  %4.2fs  %4dx%-4d %s" % (n, t, rect[2], rect[3],
                                              "   ".join(cells)))

    print("\n  worst sign-cropped luma SSIM per rate:")
    for rate, s in worst.items():
        # 0.95 is the same threshold the static report uses for "readable".
        verdict = "readable" if s >= 0.95 else (
            "MARGINAL" if s >= 0.90 else "LOST")
        print("    %-6dkbps  %.4f  %s" % (rate, s, verdict))
    return 0


if __name__ == "__main__":
    sys.exit(main())
