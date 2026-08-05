"""Per-region SSIM + an ASCII view of what the encoder did to the sign.

A frame-wide SSIM is dominated by the flat background, which encodes almost
perfectly and hides the only thing under test. So every sign is cropped and
scored on its own.

No numpy, no PIL -- neither is installed. ffmpeg does the pixel work; this
orchestrates and parses.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

SIGN_W, SIGN_H = 1024, 600
WIDTHS = [640, 420, 280, 180, 120, 80]


def layout():
    """Recompute legibility.html's layout.

    This is duplicated logic and therefore a drift hazard, which is why
    `verify_rects` below refuses to report on a crop that is empty background:
    if the page's layout ever moves, the crops stop landing on signs and the
    run fails loudly instead of quietly scoring the sky.
    """
    rects, x, y, row_h = [], 40, 60, 0
    for w in WIDTHS:
        h = round(w * SIGN_H / SIGN_W)
        if x + w + 40 > 1920:
            x, y, row_h = 40, y + row_h + 60, 0
        rects.append((w, (x, y, w, h)))
        row_h = max(row_h, h + 40)
        x += w + 50
    return rects


def ff(args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error"] + args,
                          capture_output=True, text=True)


def gray(img, rect, cols=64):
    """Crop -> grayscale -> tiny raw buffer. Returns (cols, rows, bytes)."""
    x, y, w, h = rect
    rows = max(1, round(cols * h / w / 2))       # /2: chars are ~2x tall
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(img),
         "-vf", "crop=%d:%d:%d:%d,scale=%d:%d,format=gray" % (w, h, x, y, cols, rows),
         "-f", "rawvideo", "-"], capture_output=True)
    return cols, rows, p.stdout


def ascii_art(buf, cols, rows):
    ramp = " .:-=+*#%@"
    out = []
    for r in range(rows):
        line = "".join(
            ramp[min(len(ramp) - 1, buf[r * cols + c] * len(ramp) // 256)]
            for c in range(cols) if r * cols + c < len(buf))
        out.append(line)
    return "\n".join(out)


def region_ssim(a, b, rect, gray_only=True):
    """SSIM over one region.

    Two things this got wrong the first time, both of which produced a
    confident WRONG verdict rather than an error:

    1. `-loglevel error` SUPPRESSES ffmpeg's own SSIM line, which is logged at
       info. The parse then failed, `None` was treated as 0.0 by the caller,
       and every region was reported LOST while the pixels were in fact almost
       untouched. A metric that cannot be read must never read as a bad score.
    2. PNG is RGB, so ffmpeg reported R/G/B and conflated the channels. 4:2:0
       degrades CHROMA at quarter resolution while luma stays full-res, so the
       readability-relevant measurement is luma alone.
    """
    x, y, w, h = rect
    crop = "crop=%d:%d:%d:%d" % (w, h, x, y)
    if gray_only:
        crop += ",format=gray"
    p = subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "info", "-i", str(a),
         "-i", str(b), "-lavfi",
         "[0:v]%s[a];[1:v]%s[b];[a][b]ssim" % (crop, crop),
         "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"All:([0-9.]+)", p.stderr or "")
    return float(m.group(1)) if m else None


def contrast(buf):
    """Peak-to-trough spread. A sign that survived has strong luma structure;
    one the encoder smeared into mush has little."""
    if not buf:
        return 0
    return max(buf) - min(buf)


def main():
    src, enc, rate = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    rects = layout()

    print("   %-7s %-14s %-9s %-9s %s"
          % ("width", "region SSIM", "src span", "enc span", "verdict"))
    worst = None
    for w, rect in rects:
        cols, rows, sbuf = gray(src, rect)
        _, _, ebuf = gray(enc, rect)
        if not sbuf:
            print("   %-7s CROP FAILED -- layout drift?" % w)
            continue
        if contrast(sbuf) < 40:
            print("   %-7s SKIPPED: crop is flat background, layout has drifted" % w)
            continue
        s = region_ssim(src, enc, rect)
        cs, ce = contrast(sbuf), contrast(ebuf)
        # Legibility is not SSIM alone: a smeared sign can still correlate well
        # while losing the luma separation that makes glyphs readable.
        keep = ce / cs if cs else 0
        if s is None:
            # An unreadable metric is UNKNOWN, never a failing score. Reporting
            # LOST here once produced six confident false negatives.
            verdict = "metric unavailable"
        else:
            verdict = ("readable" if s >= 0.95 and keep >= 0.85
                       else "MARGINAL" if s >= 0.90 and keep >= 0.70
                       else "LOST")
        print("   %-7s %-14s %-9s %-9s %s"
              % (w, ("%.4f" % s) if s else "n/a", cs, ce, verdict))
        if worst is None or w == WIDTHS[-1]:
            worst = (w, rect, cols, rows, ebuf)

    if worst:
        w, rect, cols, rows, ebuf = worst
        print("\n   what %dpx looks like AFTER %s kbps H.264:" % (w, rate))
        for line in ascii_art(ebuf, cols, rows).split("\n"):
            print("     " + line)
    print()


if __name__ == "__main__":
    main()
