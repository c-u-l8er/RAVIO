// The RAVIO cockpit — ported from tools/road/road-radio.html's drawDash family.
//
// gauge(), wheel(), saucer() and rr() are the original primitives, kept close
// to verbatim so this reads as the SAME instrument panel the music videos use
// rather than a lookalike. What changed is only what they are wired to: the
// needles now read amp's lane ratings instead of audio bands, and the EQ is the
// seven ratings rather than a spectrum.
//
// Drawn on a 2D canvas over the 3D scene, exactly as the original does. It is
// static in screen space, which is also the cheapest thing you can give an
// encoder (§6.3): an unchanging region costs almost nothing and leaves bits for
// the signs.

export const P = {
  accent: '#F2C14E', rim: '#C8862A', warn: '#FF5A3C',
  panel: '#140f08', panel2: '#241a10',
  cool: '#2DE2E6', label: 'traaviis.com',
};

export function rr(c, x, y, w, h, r) {
  c.beginPath(); rrPath(c, x, y, w, h, r);
}

// A palette colour at an alpha. Every translucent amber in this file used to be
// an `rgba(...)` literal, which is a colour the theme can never reach -- and a
// tube rack that stayed factory-amber inside an ION cockpit is the one surface
// that makes the whole repaint read as broken rather than as a choice. Reads
// its argument at CALL time, so a theme change takes on the next frame with
// nothing to invalidate.
export function tint(hex, a) {
  const h = String(hex).replace('#', '');
  const n = parseInt(h.length === 3
    ? h.split('').map(ch => ch + ch).join('') : h, 16);
  return 'rgba(' + ((n >> 16) & 255) + ',' + ((n >> 8) & 255) + ','
       + (n & 255) + ',' + a + ')';
}

// Toward white, for the parts of a lit filament that are hotter than the paint.
function lift(hex, k) {
  const h = String(hex).replace('#', '');
  const n = parseInt(h.length === 3
    ? h.split('').map(ch => ch + ch).join('') : h, 16);
  const up = v => Math.round(v + (255 - v) * k);
  return 'rgb(' + up((n >> 16) & 255) + ',' + up((n >> 8) & 255) + ','
       + up(n & 255) + ')';
}

// The same outline WITHOUT beginPath, so it can be a second subpath of one
// path -- which is what cutting a hole out of a clip region needs.
function rrPath(c, x, y, w, h, r) {
  c.moveTo(x + r, y);
  c.arcTo(x + w, y, x + w, y + h, r); c.arcTo(x + w, y + h, x, y + h, r);
  c.arcTo(x, y + h, x, y, r); c.arcTo(x, y, x + w, y, r); c.closePath();
}

export function saucer(c, s) {
  c.save(); c.scale(s, s); c.translate(-100, -64); c.lineWidth = 2;
  c.beginPath(); c.moveTo(30, 58); c.quadraticCurveTo(100, 110, 170, 58); c.closePath();
  c.fillStyle = '#16182a'; c.fill(); c.strokeStyle = '#6bf2c8'; c.stroke();
  c.beginPath(); c.ellipse(100, 58, 95, 18, 0, 0, Math.PI * 2);
  c.fillStyle = '#101220'; c.fill(); c.strokeStyle = '#6bf2c8'; c.stroke();
  c.beginPath(); c.ellipse(100, 56, 36, 30, 0, Math.PI, 2 * Math.PI, false); c.closePath();
  c.fillStyle = '#1a1d2e'; c.fill(); c.strokeStyle = '#e8b75a'; c.stroke();
  c.globalAlpha = 0.3;
  c.beginPath(); c.ellipse(93, 40, 14, 9, 0, 0, Math.PI * 2);
  c.fillStyle = '#6bf2c8'; c.fill(); c.globalAlpha = 1;
  for (const [x, y, col] of [[52,62,'#e8b75a'],[76,66,'#6bf2c8'],[100,67,'#e8b75a'],
                             [124,66,'#6bf2c8'],[148,62,'#e8b75a']]) {
    c.beginPath(); c.arc(x, y, 3.5, 0, Math.PI * 2); c.fillStyle = col; c.fill();
  }
  c.restore();
}

// An UNRECORDED reading gets no needle and no arc -- only a dashed rest and the
// letters n/r. Invariant 6: an absence is not a zero, and a needle pinned at the
// bottom of the dial would read as "measured, and it is nothing".
export function gauge(c, cx, cy, rad, val, label) {
  const a0 = Math.PI * 0.75, a1 = Math.PI * 2.25;
  c.beginPath(); c.arc(cx, cy, rad, 0, Math.PI * 2);
  c.fillStyle = '#05060a'; c.fill();
  c.lineWidth = 3; c.strokeStyle = P.rim; c.stroke();
  c.beginPath(); c.arc(cx, cy, rad - 10, a0, a1);
  c.lineWidth = 7; c.strokeStyle = 'rgba(255,255,255,0.12)'; c.stroke();

  if (val !== null && val !== undefined) {
    const v = Math.max(0, Math.min(1, val));
    c.beginPath(); c.arc(cx, cy, rad - 10, a0, a0 + (a1 - a0) * v);
    c.lineWidth = 7; c.strokeStyle = P.accent; c.stroke();
  }
  for (let k = 0; k <= 10; k++) {
    const a = a0 + (a1 - a0) * k / 10, r1 = rad - 17, r2 = rad - 25;
    c.beginPath();
    c.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
    c.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2);
    c.strokeStyle = k > 7 ? P.warn : 'rgba(255,255,255,0.55)';
    c.lineWidth = 2; c.stroke();
  }
  if (val !== null && val !== undefined) {
    const na = a0 + (a1 - a0) * Math.max(0, Math.min(1, val));
    c.beginPath(); c.moveTo(cx, cy);
    c.lineTo(cx + Math.cos(na) * (rad - 19), cy + Math.sin(na) * (rad - 19));
    c.strokeStyle = P.warn; c.lineWidth = 3.5; c.stroke();
  } else {
    c.save(); c.setLineDash([4, 5]);
    c.beginPath(); c.arc(cx, cy, rad - 19, a0, a1);
    c.strokeStyle = 'rgba(255,255,255,0.20)'; c.lineWidth = 2; c.stroke();
    c.restore();
    c.fillStyle = 'rgba(255,255,255,0.45)'; c.font = '700 13px Arial';
    c.textAlign = 'center'; c.fillText('n/r', cx, cy + 5);
  }
  c.beginPath(); c.arc(cx, cy, 7, 0, Math.PI * 2); c.fillStyle = P.accent; c.fill();
  c.fillStyle = 'rgba(255,255,255,0.75)'; c.font = '700 13px Arial';
  c.textAlign = 'center'; c.fillText(label, cx, cy + rad * 0.62);
}

// --- the yoke ---------------------------------------------------------------
// A hand controller with two rectangular grips, drawn as SOLID GEOMETRY rather
// than as strokes with a highlight painted on: every face is projected through
// one transform, so the depth answers to the controls instead of being a
// picture of depth that stays put while the thing under it moves.
//
// Yoke space is x right, y down, z toward the eye -- the same handedness as the
// rest of this file. Roll turns the face in its own plane (the shaft points at
// you); pitch tilts the whole column about the horizontal, so pulling back
// brings the top toward you and foreshortens the face. Roll first, then pitch:
// a rolled yoke pitches about the cockpit's horizontal, not about its own
// rotated axis, because the column is bolted to the console and not to you.
function yokeProject(roll, pitch, persp) {
  const cr = Math.cos(roll), sr = Math.sin(roll);
  const cp = Math.cos(pitch), sp = Math.sin(pitch);
  return (x, y, z) => {
    const rx = x * cr - y * sr, ry = x * sr + y * cr;
    const py = ry * cp + z * sp;
    const pz = -ry * sp + z * cp;
    const k = persp / (persp - pz);
    return [rx * k, py * k, pz];
  };
}

// Outlines as POINT LISTS, because a projected rounded rect is not a rounded
// rect and arcTo would quietly straighten the near corners -- the same reason
// rrTurned samples the mirror housings.
function rrPoints(x, y, w, h, r, seg = 3) {
  const pts = [];
  const corner = (ax, ay, a0) => {
    for (let i = 0; i <= seg; i++) {
      const a = a0 + (Math.PI / 2) * (i / seg);
      pts.push([ax + Math.cos(a) * r, ay + Math.sin(a) * r]);
    }
  };
  corner(x + w - r, y + r, -Math.PI / 2);
  corner(x + w - r, y + h - r, 0);
  corner(x + r, y + h - r, Math.PI / 2);
  corner(x + r, y + r, Math.PI);
  return pts;
}

function ringPoints(r, n = 20) {
  const pts = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * Math.PI * 2;
    pts.push([Math.cos(a) * r, Math.sin(a) * r]);
  }
  return pts;
}

// THE RIM IS ONE PIECE, and that is the whole difference between a yoke and two
// posts with a bar through them: a squared-off ring with the top centre missing,
// so the sides sweep up into tips and carry on round the bottom as one band.
// Drawn as a single closed outline -- centreline out to the outer edge, round
// the far tip, back along the inner edge, round the near tip -- which keeps it a
// simple polygon that `slab` can extrude without needing a hole.
//
// The centreline is an AUTHORED PROFILE, not a formula. A superellipse was the
// obvious reach and it is wrong in a way worth recording: its widest point is a
// corner, so cutting the top out leaves two tips that point SIDEWAYS and read as
// hooks. On the reference the grips rise and turn back INWARD, so the tips are
// inboard of the widest point and point up at you. No closed form does that;
// half of one side is written down and mirrored.
//
// Units are fractions of `rad`, x right and y down, running from the top-left
// tip round the bottom to the centre.
export const RIM_HALF = [
  [-0.44, -0.70], [-0.78, -0.50], [-0.95, -0.16], [-0.97, 0.20],
  [-0.80, 0.52], [-0.46, 0.72], [0.00, 0.78],
];

// Catmull-Rom through the profile: it passes THROUGH its control points, which
// is what makes a hand-placed outline editable -- a Bezier would need the points
// moved to somewhere the curve is not, and the next person to nudge the shape
// would be editing tangents instead of the rim.
function spline(pts, per) {
  const P = i => pts[Math.max(0, Math.min(pts.length - 1, i))];
  const out = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const [a, b, c2, d] = [P(i - 1), P(i), P(i + 1), P(i + 2)];
    for (let k = 0; k < per; k++) {
      const t = k / per, t2 = t * t, t3 = t2 * t;
      out.push([0, 1].map(j => 0.5 * (2 * b[j] + (-a[j] + c2[j]) * t
        + (2 * a[j] - 5 * b[j] + 4 * c2[j] - d[j]) * t2
        + (-a[j] + 3 * b[j] - 3 * c2[j] + d[j]) * t3)));
    }
  }
  out.push(pts[pts.length - 1]);
  return out;
}

// Thickness follows the hand: widest out at nine and three where you hold it,
// narrowing across the bottom and into the tips. Keyed to |x| rather than to the
// angle, so it stays right however the profile above is nudged.
function rimPoints(rad) {
  const wSide = rad * 0.125, wBot = rad * 0.072, S = rad * 0.87;
  const full = RIM_HALF.concat(
    RIM_HALF.slice(0, -1).reverse().map(([x, y]) => [-x, y]));
  const line = spline(full, 4);
  const n = line.length - 1;
  const mid = line.map(([x, y]) => [x * S, y * S]);
  const half = line.map(([x]) => wBot + (wSide - wBot) * Math.min(1, Math.abs(x)));
  // Outward normal from the neighbours rather than from calculus: the shape is
  // sampled anyway, and a numeric normal cannot disagree with the points it is
  // taken between.
  const nrm = mid.map((_, i) => {
    const p0 = mid[Math.max(0, i - 1)], p1 = mid[Math.min(n, i + 1)];
    const dx = p1[0] - p0[0], dy = p1[1] - p0[1];
    const L = Math.hypot(dx, dy) || 1;
    return [dy / L, -dx / L];
  });
  const off = (i, s) => [mid[i][0] + nrm[i][0] * half[i] * s,
                         mid[i][1] + nrm[i][1] * half[i] * s];
  // A round cap at each tip. Square-ended, the grips finish on a hard edge and
  // the yoke reads as cut off rather than as something moulded.
  const cap = (i, from, to) => {
    const out = [];
    const a0 = Math.atan2(from[1] - mid[i][1], from[0] - mid[i][0]);
    const a1 = Math.atan2(to[1] - mid[i][1], to[0] - mid[i][0]);
    let d = a1 - a0;
    while (d <= -Math.PI) d += Math.PI * 2;
    while (d > Math.PI) d -= Math.PI * 2;
    for (let k = 1; k < 4; k++) {
      const ang = a0 + d * (k / 4);
      out.push([mid[i][0] + Math.cos(ang) * half[i],
                mid[i][1] + Math.sin(ang) * half[i]]);
    }
    return out;
  };
  const outer = mid.map((_, i) => off(i, 1));
  const inner = mid.map((_, i) => off(i, -1));
  return outer
    .concat(cap(n, outer[n], inner[n]))
    .concat(inner.slice().reverse())
    .concat(cap(0, inner[0], outer[0]));
}

// One slab: back face, then the wall around its edge, then the front face. The
// wall is what makes it a solid -- an offset drop-shadow gives the same first
// impression and then disagrees with the light the moment anything turns.
//
// Each wall segment is shaded by where it FACES on screen, which costs one dot
// product per edge and means the lit side follows the roll instead of being
// painted on the side that happened to be up when it was authored.
const LIGHT = [-0.55, -0.835];              // up and to the left
function slab(c, pts, project, t, face, rim) {
  const back = pts.map(([x, y]) => project(x, y, 0));
  const front = pts.map(([x, y]) => project(x, y, t));
  c.beginPath();
  back.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
  c.closePath(); c.fillStyle = '#04050a'; c.fill();
  // BANDED, not one fill per edge. The rim is a hundred-odd segments and a
  // fill() each cost 14ms a frame -- measured, p50 26 -> 40 on the same scene.
  // The shade is quantised into a few steps and every quad at a step goes into
  // ONE path as its own subpath, so the whole wall is a handful of fills. At 7
  // steps the banding is invisible against a matte surface this dark; the
  // saving is not.
  const BANDS = 7;
  const bucket = Array.from({ length: BANDS }, () => []);
  for (let i = 0; i < pts.length; i++) {
    const j = (i + 1) % pts.length;
    const ex = back[j][0] - back[i][0], ey = back[j][1] - back[i][1];
    const len = Math.hypot(ex, ey) || 1;
    // Outward normal of this edge in screen space. The winding is clockwise in
    // canvas coordinates, so the outward side is (ey, -ex).
    const sh = Math.max(0, (ey / len) * LIGHT[0] + (-ex / len) * LIGHT[1]);
    bucket[Math.min(BANDS - 1, Math.floor(sh * BANDS))].push(i);
  }
  for (let b = 0; b < BANDS; b++) {
    if (!bucket[b].length) continue;
    const m = 0.18 + 0.82 * ((b + 0.5) / BANDS);
    c.beginPath();
    for (const i of bucket[b]) {
      const j = (i + 1) % pts.length;
      c.moveTo(back[i][0], back[i][1]); c.lineTo(back[j][0], back[j][1]);
      c.lineTo(front[j][0], front[j][1]); c.lineTo(front[i][0], front[i][1]);
      c.closePath();
    }
    c.fillStyle = 'rgb(' + Math.round(9 + 96 * m) + ',' + Math.round(10 + 66 * m)
                + ',' + Math.round(17 + 26 * m) + ')';
    c.fill();
  }
  c.beginPath();
  front.forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y));
  c.closePath();
  c.fillStyle = face; c.fill();
  c.lineWidth = 2.5; c.strokeStyle = rim; c.stroke();
}

// Where the yoke is and how big, in design space. Exported because THREE things
// read it now -- the canvas fallback below, the rect the WebGL overlay is pinned
// to, and drawDash's call -- and three copies of a position is three chances to
// put the mesh somewhere the dashboard is not.
export const WHEEL = { x: 1246, y: 968, r: 160 };

// The square the overlay canvas takes, in canvas px. 1.04 because the farthest
// point of the rim under roll is ~0.99 of the radius and the bevel stands a
// little proud of that; anything tighter clips a tip at full deflection.
export function wheelRect(look, W, H, tvOn) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, tvOn);
  // Matched to yoke3d's HALF (1.17 units against a mesh reaching 1.11), so a
  // design px is the same size in both and the yoke lands at the radius this
  // constant promises. Tighter than the camera and the dash clips the picture;
  // wider and the mesh shrinks inside its own square.
  const R = WHEEL.r * 1.054;
  return { x: (WHEEL.x - R) * s, y: ty + (WHEEL.y - R) * s,
           w: R * 2 * s, h: R * 2 * s };
}

// STILL +-rad AT ITS WIDEST, deliberately. The gearbox gate sits in the only
// empty column on the console, which begins where this ends at design 1438
// (S10.4); a yoke that spread sideways to look more like a yoke would have
// taken the one place the stick fits.
//
// The hub keeps the saucer, and that is not decoration: `saucer()` draws the
// ship on c-u-l8er.link/ravio too, so this hub and that ship are one function
// on purpose -- going outside means seeing your own horn from the outside.
export function wheel(c, cx, cy, rad, roll, pitch) {
  // YOU ARE LOOKING DOWN AT IT. Straight on, a slab shows no side wall at all
  // and the whole extrusion is wasted -- the geometry is right and the picture
  // is flat, which is the honest failure of drawing depth rather than faking
  // it. The column stands out of the console below eye level, so its face is
  // tilted away from you at rest and the lit top edge is visible; the control
  // then moves either side of that pose instead of starting edge-on.
  // Both numbers are set by what the extrusion has to SHOW, not by taste. The
  // visible top wall is about T*sin(pitch): at 15 thick and 11 degrees that is
  // 3 design px, two on screen, and the whole solid read as a flat outline. A
  // yoke's rim is roughly a tenth of its span thick, which puts T near 34 here,
  // and 22 degrees of look-down turns that into ~13 design px of lit edge.
  const REST = 0.38;
  roll = roll || 0; pitch = REST + (pitch || 0);
  const T = 34;                                    // slab thickness, design px
  const project = yokeProject(roll, pitch, rad * 4);
  c.save(); c.translate(cx, cy);

  // Rim, then the spokes it carries, then the boss over both: the order the
  // parts are assembled in, so a spoke runs INTO the rim and BEHIND the horn.
  slab(c, rimPoints(rad), project, T, '#101219', P.rim);
  slab(c, rrPoints(-rad * 0.86, -rad * 0.085, rad * 1.72, rad * 0.17, rad * 0.06),
       project, T * 0.8, '#0c0d12', P.rim);
  slab(c, rrPoints(-rad * 0.115, 0, rad * 0.23, rad * 0.72, rad * 0.06),
       project, T * 0.8, '#0c0d12', P.rim);
  slab(c, ringPoints(rad * 0.3), project, T + 6, '#0a0b10', P.accent);

  // The horn rides the face it is mounted on: magnified by the hub's own `k`,
  // squashed by the pitch, turned by the roll. Screen-space order, because that
  // is the order the projection applies them in -- roll inside the pitch.
  const [hx, hy, hz] = project(0, 0, T + 6);
  const k = (rad * 4) / (rad * 4 - hz);
  c.save();
  c.translate(hx, hy);
  c.scale(k, k * Math.cos(pitch));
  c.rotate(roll);
  saucer(c, rad * 0.0041);
  c.restore();
  c.restore();
}

// The EQ was a 30-band audio spectrum at x0=982, base=798. It keeps that exact
// footprint, but the bands are now the seven lane ratings, each with amp's own
// `bar` drawn as a redline across its column -- so a column that clears its
// threshold is visibly over the line rather than merely tall.
// The 30-band spectrum becomes a rack of VACUUM TUBES, one per lane rating,
// in the strip's original footprint. A tube is the right instrument for this:
// it either glows or it doesn't, so an unrecorded rating is a DARK tube rather
// than a bar of length zero -- invariant 6 rendered as hardware.
function tube(c, x, y, w, h, v, bar, name) {
  const r = w * 0.5, baseH = h * 0.17;
  const gy = y, gh = h - baseH;

  // glass envelope: dome on top, straight sides
  c.beginPath();
  c.moveTo(x, gy + gh);
  c.lineTo(x, gy + r * 0.9);
  c.quadraticCurveTo(x, gy, x + r, gy);
  c.quadraticCurveTo(x + w, gy, x + w, gy + r * 0.9);
  c.lineTo(x + w, gy + gh);
  c.closePath();

  const glass = c.createLinearGradient(x, gy, x + w, gy);
  glass.addColorStop(0, 'rgba(120,140,180,0.10)');
  glass.addColorStop(0.35, 'rgba(200,220,255,0.05)');
  glass.addColorStop(1, 'rgba(80,100,140,0.12)');
  c.fillStyle = glass; c.fill();
  c.strokeStyle = 'rgba(180,200,240,0.28)'; c.lineWidth = 1.5; c.stroke();

  // the filament: height AND heat both track the value
  if (v !== null && v !== undefined) {
    const fh = Math.max(4, v * (gh - 22));
    const fy = gy + gh - 8 - fh;
    c.save();
    c.beginPath(); c.moveTo(x, gy + gh); c.lineTo(x, gy + r * 0.9);
    c.quadraticCurveTo(x, gy, x + r, gy);
    c.quadraticCurveTo(x + w, gy, x + w, gy + r * 0.9);
    c.lineTo(x + w, gy + gh); c.closePath(); c.clip();

    const glow = c.createRadialGradient(x + r, fy + fh * 0.6, 1,
                                        x + r, fy + fh * 0.6, w * 1.5);
    const hot = v >= (bar ?? 1);
    glow.addColorStop(0, hot ? tint(lift(P.accent, 0.45), 0.95)
                             : tint(P.rim, 0.85));
    glow.addColorStop(0.45, hot ? tint(P.accent, 0.35) : tint(P.rim, 0.28));
    glow.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = glow; c.fillRect(x - w, gy, w * 3, gh);

    // the element itself
    c.strokeStyle = hot ? lift(P.accent, 0.72) : lift(P.rim, 0.4);
    c.lineWidth = 2.4; c.beginPath();
    c.moveTo(x + r - w * 0.18, gy + gh - 8);
    c.lineTo(x + r - w * 0.18, fy);
    c.lineTo(x + r + w * 0.18, fy);
    c.lineTo(x + r + w * 0.18, gy + gh - 8);
    c.stroke();
    c.restore();
  }

  // the bar amp set, etched on the glass
  if (typeof bar === 'number') {
    const by = gy + gh - 8 - bar * (gh - 22);
    c.strokeStyle = tint(P.warn, 0.85); c.lineWidth = 1.5;
    c.beginPath(); c.moveTo(x - 2, by); c.lineTo(x + w + 2, by); c.stroke();
  }

  // bakelite base + pins
  c.fillStyle = '#0b0c12';
  c.fillRect(x - 2, gy + gh, w + 4, baseH);
  c.strokeStyle = tint(P.rim, 0.5); c.lineWidth = 1;
  c.strokeRect(x - 2, gy + gh, w + 4, baseH);
  c.fillStyle = tint(P.rim, 0.55);
  for (let i = 0; i < 3; i++) {
    c.fillRect(x + 3 + i * (w - 6) / 2.6, gy + gh + baseH, 2, 4);
  }

  if (v === null || v === undefined) {
    c.fillStyle = 'rgba(255,255,255,0.30)'; c.font = '700 10px Arial';
    c.textAlign = 'center'; c.fillText('n/r', x + r, gy + gh * 0.58);
  }

  c.fillStyle = 'rgba(255,255,255,0.62)'; c.font = '700 10px Arial';
  c.textAlign = 'center';
  c.fillText(name.toUpperCase(), x + r, gy + h + 16);
}

// The tube rack's footprint in design space, named once. `x0/base/span` were
// recomputed inline at three sites already; dashClip() is a fourth reader and
// the one that has to agree with all of them, so it reads this rather than
// making a fourth copy of the arithmetic.
export const RACK = { x: 982, base: 790, w: 30 * (13 + 8) - 8, top: 790 - 74 };

function tubeRack(c, gauges, selected, hover, hoverT) {
  const x0 = RACK.x, base = RACK.base, span = RACK.w;
  // base+16 (the labels) must clear the wheel rim at ~809, and
  // base-th (the tube tops) must stay below the dash lip at ~713.
  const names = Object.keys(gauges || {});
  if (!names.length) return;
  const slot = span / names.length;
  const tw = slot - 14, th = 74;

  c.fillStyle = 'rgba(255,255,255,0.30)'; c.font = '600 11px Arial';
  c.textAlign = 'left';
  c.fillText('LANE RATINGS', x0, base - th - 14);

  names.forEach((name, i) => {
    const g = gauges[name] || {};
    const v = typeof g.value === 'number' ? g.value : null;
    // labels are the full rating name; the slot is sized so they fit
    const x = x0 + i * slot;
    // A hovered tube rises out of the rack. Small, and eased by the caller, so
    // it reads as the tube answering rather than as the layout jumping.
    // A hovered tube rises out of the rack. save/restore is not optional: an
    // unbalanced translate here shifts every instrument drawn after it.
    const lift = (name === hover) ? 9 * (hoverT || 0) : 0;
    c.save();
    if (lift) c.translate(0, -lift);
    if (name === selected) {
      c.strokeStyle = P.accent; c.lineWidth = 2;
      c.strokeRect(x - 5, base - th - 6, tw + 10, th + 30);
    }
    tube(c, x, base - th, tw, th, v, g.bar, name.slice(0, 9));
    c.restore();
  });
}

// --- the shifter ------------------------------------------------------------
// A four-position gate on the console, RIGHT OF THE WHEEL. The gap is real
// estate that already existed: the wheel's rim ends at x=1438 and the DRIVE
// dial's begins at 1622, so 1452..1604 is the one column on this dash wide
// enough for a control and empty.
//
// Why a shifter rather than a row of buttons. The cockpit's whole argument is
// that an instrument should be the thing it represents (§10) -- a rating is a
// tube because a tube is either lit or dark, the road is the page because the
// page is glued to a surface that is there. A mode selector in a car is a
// gearstick, it has detents you can feel, and it is always in exactly one of
// them. A tab bar would have been three pixels cheaper and one metaphor
// poorer.
//
// The gears, top to bottom, in the order a real gate has them:
//
//   P   PARK      pulled over on the shoulder; the drive-in is showing
//   R   REEL      the c u l8er films, full frame
//   C   CAMERA    the room, and the mic that records into the app
//   D   DRIVE     the road. Everything the cockpit did before this existed.
//
// P-R-C-D is P-R-N-D with the neutral position given a job. That is not a pun
// for its own sake: N is the gear where the engine runs and the car does not
// move, which is exactly what the camera scene is.
export const GEARS = [
  { id: 'P', name: 'PARK',   sub: 'the drive-in' },
  { id: 'R', name: 'REEL',   sub: 'c u l8er' },
  { id: 'C', name: 'CAMERA', sub: 'the room + mic' },
  { id: 'D', name: 'DRIVE',  sub: 'the road' },
];
export const SHIFT = { x: 1452, y: 828, w: 152, h: 240, r: 16 };

// One detent's rect, in design space. Shared by the painter and the hit test
// for the same reason monRect() is: a second copy of these numbers is a
// clickable region that drifts away from the drawn one on the first tweak.
function detent(i) {
  const padY = 34, gap = (SHIFT.h - padY * 2) / (GEARS.length - 1);
  return { cx: SHIFT.x + 42, cy: SHIFT.y + padY + i * gap, r: 21 };
}

// THE HOOD'S TOP EDGE, which is a curve and not a line. drawDash paints it as
// `moveTo(0, topY+40)` -> `quadraticCurveTo(DW/2, topY-46, DW, topY+40)`: it
// runs 752 at the outer corners and its crown reaches y=709 in the middle.
//
// Exported because the stage is CLIPPED to it. Same discipline as monRect and
// mirrorRect -- the thing that paints the shape and the thing that cuts against
// it read one definition, or the content stops following the dashboard the
// first time the hood moves.
// `lw` is the crown's own stroke, drawn CENTRED on this curve -- so anything
// cutting against the hood has to account for half of it lying above the line
// it is cutting at, or it takes the top off the stroke. See dashClip.
export const HOOD = { edge: 752, ctrl: 666, lw: 3 };

// Where the stage's picture goes: the WINDSHIELD, and it runs all the way DOWN
// TO THE HOOD rather than stopping short of it. The scenes deliberately do not
// take the whole frame -- you are sitting in a car looking at something, and the
// shifter that got you there has to stay under your hand.
//
// `h` is the rect down to the hood's DEEPEST point (the outer corners at 752).
// The dashboard is genuinely painted over the band above that -- the stage sits
// at z-index 5 and the dash canvas at 6, with dashClip() keeping the canvas
// from swallowing the pointer everywhere else. So the picture disappears behind
// the crown of the hood in the middle and reaches further down at the edges,
// exactly where the hood does.
export function stageRect(look, W, H) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, false);
  // A GAP ON THREE SIDES, the same one the park screen leaves. Flush to the
  // frame the reel and the camera were screens you could not see past, and the
  // road, the stars and the signs behind them are the reason this is a cockpit
  // and not a media player -- the argument the park settled, applied to the two
  // scenes that had not had it yet.
  //
  // NOT on the bottom. That edge runs behind the hood, which is the whole point
  // of the dashboard being painted in front: a margin there would lift the
  // picture off the dash and leave a stripe of sky between the two.
  const gap = edgeGap(W, H, 1);
  return { x: gap, y: gap, w: Math.max(40, W - gap * 2),
           h: Math.max(0, ty + HOOD.edge * s - gap) };
}

// HOW DEEP THE CURVE BITES, in client pixels -- the gap between the hood's
// deepest point (752, at the outer corners) and its crown, which for a
// quadratic is at t=0.5: 0.25*752 + 0.5*666 + 0.25*752 = 709.5.
//
// The renderer spends this as padding at the bottom of the stage. Without it
// the scenes lay content out all the way down to 752 and the clip then eats
// whatever landed in the middle -- observed as the reel's transport bar and the
// last row of the track list being sliced off by the crown of the hood. A clip
// is not a layout: the content has to be told where the shape ends.
export function hoodDepth(look, W, H, pr) {
  const s = W / DW;
  const crown = 0.25 * HOOD.edge + 0.5 * HOOD.ctrl + 0.25 * HOOD.edge;
  return (HOOD.edge - crown) * s / pr;
}

// HOW FAR ABOVE THE CROWN THE DASHBOARD REACHES, in client pixels.
//
// The monitor's bezel starts at design y 680 and the tube rack's label at 702,
// both well above the hood's crown at 709.5 -- so with the dash painted on top
// (dashClip), those two reach up into the scene. That is correct: an instrument
// panel overlapping the bottom of a windshield is what an instrument panel
// does. What must NOT happen is a CONTROL being hidden behind one, and the
// reel's transport bar sat exactly there.
//
// So this is spent on the few things that have to clear the instruments, not on
// the whole stage: paid as extra padding everywhere it would cost every scene
// its height to solve one bar's problem. Measured at 1280x577: 22.0px, which
// puts the bar's bottom edge at 307.6 against a bezel top of 307.7.
export function dashReach(look, W, H, pr) {
  const s = W / DW;
  const crown = 0.25 * HOOD.edge + 0.5 * HOOD.ctrl + 0.25 * HOOD.edge;
  const top = Math.min(MON.y - 44, RACK.top - 18);
  return Math.max(0, (crown - top) * s / pr);
}

// WHERE THE HOOD'S TOP EDGE IS AT A GIVEN x, in client pixels. The edge is a
// quadratic, so the dashboard reaches about 20px higher three quarters across
// than it does at the far corner -- anything that has to end where the hood
// BEGINS has to ask where the hood is at its own position rather than assume
// the crown or the corner.
export function hoodYAt(xClient, look, W, H, pr) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, false);
  const edge = (ty + HOOD.edge * s) / pr;
  const ctrl = (ty + HOOD.ctrl * s) / pr;
  const t = Math.max(0, Math.min(1, xClient / (W / pr)));
  const u = 1 - t;
  return u * u * edge + 2 * u * t * ctrl + t * t * edge;
}

// THE DASH CANVAS'S OWN CLIP: everything from the hood's curve DOWNWARD, in
// client pixels.
//
// This is what actually puts the dashboard above a scene. The canvas is
// `inset:0` with `pointer-events:auto` -- it is the cockpit's hit surface --
// so simply raising it over the stage would make the stage unclickable
// everywhere. Clipped to the hood, it only takes the pointer where the
// dashboard actually is, and the scene beneath it keeps every click above the
// curve while being genuinely painted over below it.
//
// Only applied out of D. In D the canvas also draws the mirror housings (536),
// the top-centre pill (40) and the morph plate, all of which are ABOVE the
// hood and would be clipped away.
export function dashClip(look, W, H, pr) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, false);
  const w = W / pr, h = H / pr;
  // THE CROWN'S STROKE STRADDLES THIS CURVE. drawDash strokes the hood with
  // HOOD.lw centred on it, so a clip starting exactly at the curve keeps the
  // lower half of that stroke and throws the upper half away -- the line came
  // out half weight in every scene. Not uniformly, either: over the tube rack
  // the rack's own box (below) lifts the region well above the hood, so the
  // full stroke survived there and nowhere else. That is what made the line
  // read as normal above the tubes and thin along the rest of its length.
  //
  // Lifted by half the stroke plus a hair for its antialiased edge. The cost is
  // that the canvas takes pointer events ~2 design px higher along the hood --
  // the width of a line nobody can click on purpose.
  const lift = (HOOD.lw / 2 + 0.5) * s / pr;
  const edge = (ty + HOOD.edge * s) / pr - lift;
  const ctrl = (ty + HOOD.ctrl * s) / pr - lift;
  // Design-space box -> a client-pixel subpath. Multiple subpaths in one
  // clip-path union under the nonzero rule, which is exactly what is wanted:
  // the dash keeps everything inside ANY of these shapes.
  const box = (x, y, bw, bh) => {
    const x0 = x * s / pr, y0 = (ty + y * s) / pr;
    const x1 = (x + bw) * s / pr, y1 = (ty + (y + bh) * s) / pr;
    return ' M ' + x0.toFixed(1) + ' ' + y0.toFixed(1)
         + ' L ' + x1.toFixed(1) + ' ' + y0.toFixed(1)
         + ' L ' + x1.toFixed(1) + ' ' + y1.toFixed(1)
         + ' L ' + x0.toFixed(1) + ' ' + y1.toFixed(1) + ' Z';
  };
  return 'M 0 ' + edge.toFixed(1)
       + ' Q ' + (w / 2).toFixed(1) + ' ' + ctrl.toFixed(1)
       + ' ' + w.toFixed(1) + ' ' + edge.toFixed(1)
       + ' L ' + w.toFixed(1) + ' ' + h.toFixed(1)
       + ' L 0 ' + h.toFixed(1) + ' Z'
    // THE MONITOR AND THE TUBE RACK POKE ABOVE THE HOOD, and clipping to the
    // curve alone cut them off. Reported as the TV screen not being in front of
    // the reel and camera scenes, and that is exactly what it was: the bezel
    // starts at design y 680 (drawMonitor's `m.y - 40`) and the rack's LANE
    // RATINGS label at 702, both above the hood's 752 -- so the top of the
    // monitor panel and the label were sliced flat by the clip while the scene
    // showed through where they should have been.
    //
    // Derived from the same constants the two are drawn with rather than a
    // hand-picked band, so a moved instrument keeps its own air.
    + box(MON.x - 20, MON.y - 44, MON.w + 40, MON.h + 62)
    + box(RACK.x - 8, RACK.top - 18, RACK.w + 16, 90);
}


// THE STICK STAYS OUT WHILE THE CONTROLS ARE UP. It used to be culled the way
// mirrorClear() culls a housing -- measured against the monitor, which grows
// across the console as the eye goes down -- on the argument that losing it cost
// nothing, since a non-D gear forces `look` back to 0 and the stick is under
// your hand in the states you reach for it.
//
// That argument was wrong in the state it was written for. Leaning in is how you
// reach the controls, and taking the gearstick away exactly then leaves the one
// control that changes what the whole windshield is doing missing from the frame
// with nothing saying where it went.
//
// So it is no longer culled -- but it stays BEHIND the panel rather than riding
// over it. The panel covers the detents it covers and the rest stay under your
// hand, which is what a stick behind a screen actually looks like. The hit test
// pays for that: `hitTest` now drops any gear inside the panel's bezel, because
// the original comment's warning is exactly right and only gets sharper when the
// stick is drawn under -- a gear you cannot see must not take the click that
// belongs to the row you can.
//
// A page on the TV is still a refusal, and a different case: the screen is the
// whole face, and P's rail already carries its own way back to D.
//
// Kept as a predicate, and still read by BOTH the painter and the hit test.
export function shiftClear(look, nRows, tvOn) {
  return !tvOn;
}

// Which detent a design-space point is in, or -1. The plate's full width, and
// a band per gear rather than the 21px circle -- a detent is a thing you knock
// the stick into, not a target you have to hit.
export function shiftAt(x, y) {
  if (x < SHIFT.x || x > SHIFT.x + SHIFT.w) return -1;
  if (y < SHIFT.y || y > SHIFT.y + SHIFT.h) return -1;
  let best = -1, bd = 1e9;
  for (let i = 0; i < GEARS.length; i++) {
    const d = Math.abs(y - detent(i).cy);
    if (d < bd) { bd = d; best = i; }
  }
  return best;
}

function drawShifter(c, st) {
  const g = SHIFT, sel = Math.max(0, GEARS.findIndex(x => x.id === (st.gear || 'D')));
  const hov = (st.hover || {}).kind === 'gear' ? (st.hover.index ?? -1) : -1;
  const ht = st.hoverT || 0;

  // console plate
  rr(c, g.x, g.y, g.w, g.h, g.r);
  const plate = c.createLinearGradient(g.x, g.y, g.x, g.y + g.h);
  plate.addColorStop(0, '#1b1409'); plate.addColorStop(1, '#0a0a10');
  c.fillStyle = plate; c.fill();
  c.lineWidth = 2.5; c.strokeStyle = P.rim; c.globalAlpha = 0.75; c.stroke();
  c.globalAlpha = 1;

  // the gate: a slot the knob actually runs in
  const a = detent(0), z = detent(GEARS.length - 1);
  c.lineCap = 'round';
  c.beginPath(); c.moveTo(a.cx, a.cy); c.lineTo(z.cx, z.cy);
  c.lineWidth = 26; c.strokeStyle = '#04050a'; c.stroke();
  c.lineWidth = 22; c.strokeStyle = '#0b0d16'; c.stroke();
  c.lineCap = 'butt';

  GEARS.forEach((gr, i) => {
    const d = detent(i);
    const on = i === sel, hot = i === hov ? ht : 0;
    // the notch
    c.beginPath(); c.arc(d.cx, d.cy, 9, 0, Math.PI * 2);
    c.fillStyle = on ? 'rgba(0,0,0,0)' : 'rgba(255,255,255,' + (0.10 + 0.22 * hot).toFixed(3) + ')';
    c.fill();
    // the letter, out to the right of the gate
    c.textAlign = 'left'; c.textBaseline = 'middle';
    c.font = on ? '900 26px "Arial Black",Arial' : '800 22px Arial';
    c.fillStyle = on ? P.accent
               : 'rgba(255,255,255,' + (0.42 + 0.45 * hot).toFixed(3) + ')';
    c.fillText(gr.id, d.cx + 26, d.cy - 5);
    c.font = '600 10px Arial';
    c.fillStyle = on ? tint(P.accent, 0.72)
               : 'rgba(255,255,255,' + (0.22 + 0.3 * hot).toFixed(3) + ')';
    c.fillText(gr.name, d.cx + 26, d.cy + 10);
    // the SUBTITLE only under the pointer. It says what the gear is for, which
    // you want while choosing and not while driving -- four permanent captions
    // in a 152px column is a wall of small type on an instrument panel.
    if (hot > 0.02) {
      c.font = '600 10px Arial';
      c.fillStyle = 'rgba(45,226,230,' + (0.85 * hot).toFixed(3) + ')';
      c.fillText(gr.sub, d.cx + 26, d.cy + 23);
    }
    c.textBaseline = 'alphabetic';
  });

  // THE KNOB, at the selected detent. `st.gearT` is eased by the caller and is
  // a POSITION along the gate, not a flag -- the stick slides between notches
  // the way a stick does, so the gear you are in is legible from the hardware
  // and not only from which letter is amber.
  const t = typeof st.gearT === 'number' ? st.gearT : sel;
  const i0 = Math.max(0, Math.min(GEARS.length - 1, Math.floor(t)));
  const i1 = Math.max(0, Math.min(GEARS.length - 1, Math.ceil(t)));
  const d0 = detent(i0), d1 = detent(i1), f = t - i0;
  const kx = d0.cx + (d1.cx - d0.cx) * f, ky = d0.cy + (d1.cy - d0.cy) * f;

  c.beginPath(); c.arc(kx, ky, 16, 0, Math.PI * 2);
  const kn = c.createRadialGradient(kx - 5, ky - 6, 2, kx, ky, 18);
  kn.addColorStop(0, '#5b4a2a'); kn.addColorStop(0.55, '#241a10');
  kn.addColorStop(1, '#0a0a10');
  c.fillStyle = kn; c.fill();
  c.lineWidth = 2.5; c.strokeStyle = P.accent; c.stroke();
  c.beginPath(); c.arc(kx - 4, ky - 5, 4.5, 0, Math.PI * 2);
  c.fillStyle = 'rgba(255,255,255,0.20)'; c.fill();

  // NO PLATE CAPTION. `GEAR` sat at y 1059, and D's own label runs 1034..1057 --
  // so the bottom detent read as a three-line stack, "D / DRIVE / GEAR", and the
  // caption looked like part of the gear's name rather than a label for the
  // control. A shifter with four letters and a knob in a gate does not need to
  // announce that it is a shifter.
}

// The monitor. In the original this is where the film plays. Here it is the
// dashboard TV: a now-playing card while flying, and -- until the deck existed
// -- the TRAAVIIS controls swelling to fill the windshield when the pilot
// leaned in.
//
// THE SCREEN NO LONGER SWELLS. Growing it was the right answer while the
// controls had nowhere else to live, but it cost the one fixed landmark on the
// dash: the thing you were looking at moved and changed size every time you
// leaned. The rows moved to #deck (the page under the dash) and the monitor
// keeps its bezel, so leaning in now reveals a surface rather than inflating
// one. A page you PICKED still takes the frame -- that is a choice you made,
// not a side effect of where your eyes are.
const DW = 1920, DH = 1080;
const MON = { x: 352, y: 720, w: 576, h: 324 };

// The rows this panel will actually DRAW. Screens first, then actions -- the
// same list drawMonitor() renders and hitTest() indexes into.
export function monRows(st) {
  return ((st.screens || []).length + (st.actions || []).length) || 1;
}

// `nRows`, and it used to be `nActions`. The panel is sized from the rows it
// draws, and the rows are screens PLUS actions -- so sizing from actions alone
// was wrong whenever a lane had screens and no controls, which is exactly what
// a lane whose console is unreachable looks like. Measured on `core`/TRAAVIIS:
// 2 screens, 0 actions, panel sized for ONE row and drawing TWO.
//
// Three things read this rect, so one wrong number was three faults:
//   drawMonitor  drew rows past the bottom of its own panel
//   hitTest      offered a click region that did not match what was drawn
//   mirrorClear  believed the panel stopped 78px above where it did, so the
//                mirrors stayed up over it -- which is what "the controls panel
//                is broken because of the mirrors" actually was. The mirrors
//                inherited the fault; they did not cause it.
function monRect(look, nRows, tvOn) {
  // NO LEAN TERM WITHOUT A PAGE. `nRows` is kept in the signature because six
  // callers pass it and the row count still sizes nothing else -- but with the
  // control list living on the deck there is no list here to size a panel to,
  // and `t: 0` is what tells drawMonitor to keep painting the glance card and
  // hitTest to keep offering the small screen.
  if (!tvOn) return { x: MON.x, y: MON.y, w: MON.w, h: MON.h, t: 0 };
  const t = Math.min(1, Math.max(0, (look - 0.05) / 0.75));
  // A selected website takes almost the whole screen: you are reading a page
  // now, not glancing at a dash monitor.
  const big = { x: 40, y: 56, w: DW - 80, h: DH - 112 };
  return {
    x: MON.x + (big.x - MON.x) * t,
    y: MON.y + (big.y - MON.y) * t,
    w: MON.w + (big.w - MON.w) * t,
    h: MON.h + (big.h - MON.h) * t,
    t,
  };
}

// THE BEZEL IS BIGGER THAN THE SCREEN. drawMonitor draws the surround out here,
// not at monRect -- 16px to each side, 40 above for the station label and the ON
// AIR lamp, 18 below -- and anything deciding "where is the monitor" from
// monRect alone is asking about the picture when it meant the fitting. The dial
// layer cut out the screen rect and the dials went straight over the monitor's
// own amber rim, which is the visible half of exactly that mistake.
//
// `pad` is for callers that must clear the STROKE as well: it is 3px centred on
// this path, so half of it lies outside the rect it is drawn at.
export function monBezel(m, pad = 0) {
  return { x: m.x - 16 - pad, y: m.y - 40 - pad,
           w: m.w + 32 + pad * 2, h: m.h + 58 + pad * 2, r: 20 + pad };
}

function drawMonitor(c, m, st, i) {
  const b = monBezel(m);
  rr(c, b.x, b.y, b.w, b.h, b.r);
  c.fillStyle = '#05060b'; c.fill();
  // NO AMBER RIM WHILE A PAGE IS UP. At full lean the monitor is nearly the
  // whole face, so this stroke lands as a bright line straight across the top
  // of the screen, a few pixels above the iframe -- a piece of dashboard
  // furniture drawn around something that is no longer a dashboard readout.
  // The dark fill stays: it is the surround the page sits in.
  if (!st.tv) { c.lineWidth = 3; c.strokeStyle = P.rim; c.stroke(); }
  rr(c, m.x - 4, m.y - 4, m.w + 8, m.h + 8, 10);
  c.lineWidth = 5; c.strokeStyle = '#000'; c.stroke();
  // The station label and the ON AIR lamp sit ABOVE the screen rect, so with a
  // page loaded they are the only dashboard left on screen -- furniture around
  // something that is no longer a dashboard readout.
  //
  // The framed page's ADDRESS deliberately does not go here. Measured at full
  // lean, 1280x577: the screen rect starts at y = -106, so this line lands at
  // -122 and is never drawn; and anywhere lower is behind the iframe, which is
  // DOM at z-index 9 against this canvas at 6. The address bar is #tvbar,
  // positioned by placeTv() alongside the frame it labels.
  if (!st.tv) {
  // It opens the controls, so it has to look like something you can press.
  // A label that acts on click and never says so is the same defect the dials
  // had: a control that does something has to say so on approach.
  const labHot = (st.hover || {}).kind === 'label' ? (st.hoverT || 0) : 0;
  c.fillStyle = P.accent; c.font = '700 17px Arial'; c.textAlign = 'left';
  const lw = c.measureText(P.label).width;
  c.globalAlpha = 0.55 + 0.45 * labHot;
  c.fillText(P.label, m.x + 6, m.y - 16);
  c.fillRect(m.x + 6, m.y - 11, lw, 1);
  c.globalAlpha = 1;
  if (labHot > 0.01) {
    c.font = '700 12px Arial';
    c.globalAlpha = labHot;
    c.fillText('CONTROLS', m.x + 14 + lw, m.y - 16);
    c.globalAlpha = 1;
    c.font = '700 17px Arial';
  }
  if (Math.floor(i / 12) % 2 === 0) {
    c.beginPath(); c.arc(m.x + m.w - 16, m.y - 21, 7, 0, Math.PI * 2);
    c.fillStyle = P.warn; c.fill();
    c.fillStyle = 'rgba(255,255,255,0.85)'; c.font = '700 13px Arial';
    c.textAlign = 'right'; c.fillText('ON AIR', m.x + m.w - 28, m.y - 16);
  }
  }

  // screen
  rr(c, m.x, m.y, m.w, m.h, 10); c.fillStyle = '#04060c'; c.fill();

  // HOVER, and only as an instrument. `hitTest` offers `monitor` exactly when
  // the screen is a thing you could open -- leaned in far enough to aim at,
  // and no page on it yet -- so the glow answers the same question the click
  // does. It is deliberately NOT on the open page: the frame you are already
  // reading does not need to be told it is under the pointer.
  // Drawn as a shadow rather than a stroke so it reads as the glass lighting
  // up, and outside the clip below so it is not cut off at the screen edge.
  const monHot = (st.hover || {}).kind === 'monitor' ? (st.hoverT || 0) : 0;
  if (monHot > 0.004) {
    c.save();
    c.shadowColor = 'rgba(45,226,230,' + (0.55 * monHot).toFixed(3) + ')';
    c.shadowBlur = 26 * monHot;
    rr(c, m.x, m.y, m.w, m.h, 10);
    c.lineWidth = 2; c.strokeStyle = 'rgba(45,226,230,' + (0.7 * monHot).toFixed(3) + ')';
    c.stroke(); c.stroke();          // twice: one pass is a faint bloom
    c.restore();
  }

  c.save(); rr(c, m.x, m.y, m.w, m.h, 10); c.clip();
  const g = c.createLinearGradient(0, m.y, 0, m.y + m.h);
  // The glass brightens under the pointer as well as rimming, so the whole
  // panel responds rather than just its outline.
  g.addColorStop(0, 'rgba(45,226,230,' + (0.12 + 0.1 * monHot).toFixed(3) + ')');
  g.addColorStop(1, 'rgba(0,0,0,0)');
  c.fillStyle = g; c.fillRect(m.x, m.y, m.w, m.h);

  if (m.t < 0.35 && st.tube && (st.gauges || {})[st.tube]) {
    // A SELECTED TUBE puts its own reading on the screen: the value, how many
    // samples it rests on, the bar it has to clear, and amp's own sentence
    // explaining it. That prose is the whole reason the rating is legible.
    const g = st.gauges[st.tube];
    const cx = m.x + m.w / 2;
    c.textAlign = 'left';
    c.fillStyle = P.accent; c.font = '700 20px Arial';
    c.fillText(st.tube.toUpperCase(), m.x + 24, m.y + 38);
    c.textAlign = 'right';
    c.fillStyle = '#fff'; c.font = '900 40px "Arial Black",Arial';
    c.fillText(typeof g.value === 'number' ? g.value.toFixed(2) : 'n/r',
               m.x + m.w - 24, m.y + 46);
    c.textAlign = 'left';
    c.fillStyle = 'rgba(255,255,255,0.55)'; c.font = '600 14px Arial';
    c.fillText('n = ' + (g.n ?? 0)
      + (typeof g.bar === 'number' ? '   ·   bar ' + g.bar.toFixed(2) : '   ·   no bar'),
      m.x + 24, m.y + 66);
    c.fillStyle = '#e8e2d0'; c.font = '600 17px Arial';
    const words = String(g.why || '').split(' ');
    let line = '', ly = m.y + 104;
    for (const w of words) {
      const tt = line ? line + ' ' + w : w;
      if (c.measureText(tt).width > m.w - 48 && line) {
        c.fillText(line, m.x + 24, ly); ly += 24; line = w;
        if (ly > m.y + m.h - 44) break;
      } else line = tt;
    }
    if (line && ly <= m.y + m.h - 24) c.fillText(line, m.x + 24, ly);
    c.fillStyle = 'rgba(255,255,255,0.32)'; c.font = '600 12px Arial';
    c.fillText('1-7 tube · V controls · B status · M mute · click a sign to read it',
               m.x + 24, m.y + m.h - 16);
  } else if (m.t < 0.35) {
    // now-playing card
    const cx = m.x + m.w / 2;
    const gi = Math.max(0, GEARS.findIndex(x => x.id === (st.gear || 'D')));
    const parked = (st.gear || 'D') !== 'D';
    c.textAlign = 'center';
    c.fillStyle = P.accent; c.font = '800 22px Arial';
    c.fillText(parked ? GEARS[gi].id + ' · ' + GEARS[gi].name : 'W.W.W. RAVIO',
               cx, m.y + 42);
    c.fillStyle = 'rgba(255,255,255,0.38)'; c.font = '600 12px Arial';
    // NOT "NOW FLYING" WHILE PARKED. The card is the one readout that names
    // what the cockpit is doing, and a car stopped on the shoulder reporting
    // flight is invariant 1 in its plainest form -- a state the viewer cannot
    // read off anything in front of them, because it is not happening.
    c.fillText(parked ? GEARS[gi].sub.toUpperCase() : 'NOW FLYING', cx, m.y + 64);
    c.fillStyle = '#fff'; c.font = '800 34px Arial';
    c.fillText(String(st.lane || '—'), cx, m.y + 128);
    c.fillStyle = 'rgba(255,255,255,0.55)'; c.font = '600 15px Arial';
    c.fillText(String(st.rung || 'unrecorded') + '  ·  ALT ' + (st.altitude || 0),
               cx, m.y + 162);
    c.strokeStyle = 'rgba(255,255,255,0.12)'; c.lineWidth = 1;
    c.beginPath(); c.moveTo(m.x + 40, m.y + m.h - 96);
    c.lineTo(m.x + m.w - 40, m.y + m.h - 96); c.stroke();
    c.fillStyle = 'rgba(255,255,255,0.30)'; c.font = '600 12px Arial';
    c.fillText(parked ? 'the shifter is beside the wheel · Esc for D'
                      : 'V · look down for controls', cx, m.y + m.h - 56);
  } else {
    // A PAGE IS ON THE TV. That is the only way to reach this branch now:
    // monRect() returns t:0 whenever there is not one.
    // When a live page is on the TV the canvas must NOT paint over it -- the
    // iframe sits on top of this rect, and drawing rows underneath would only
    // show through at the edges.
    if (st.tv) {
      c.restore();
      // Nothing above the page. This drew "LIVE · <label> · ENTER to close"
      // right-aligned just over the screen, and at full lean that strip is the
      // only dashboard still visible -- a caption for a page that already has
      // its own title bar, in the one place the eye lands first. Closing is a
      // click anywhere beside the page now, so the instruction is gone too.
      return;
    }
    // EVERYTHING BELOW THIS USED TO BE THE CONTROL ROWS, and it is gone: the
    // rows are DOM in #deck now. This branch is only ever reached with a page
    // on the TV -- monRect() returns t:0 whenever there is not one -- so the
    // rest of it could not run, and a hundred lines painting a panel this file
    // no longer grows is a claim the code has stopped making.
  }
  c.restore();
}

let frameI = 0;

// The monitor's rect in real screen pixels, using the same transform drawDash
// applies. The iframe is positioned with this, so the live page lands exactly
// inside the bezel instead of being eyeballed into place.
// THE PARK SCREEN. In P the drive-in is not a panel on the windshield -- it is
// the dashboard's own TV, GROWN, the same gesture the `traaviis.com` label
// makes when it opens the controls: the monitor swells out of its own bezel
// rather than a new surface appearing over the top of it. `t` is eased by the
// renderer, so this is a pure lerp from where the monitor rests to where it
// ends up.
//
// A GAP ON EVERY SIDE. It stopped at the frame's edges first and that was
// wrong: a screen flush to the glass is a screen you cannot see past, and the
// road, the stars and the signs behind it are the reason this is a cockpit and
// not a browser. `gap` is design-space, so the margin scales with everything
// else instead of thinning out on a large window.
export const PARK = { gap: 0.045, right: 0.75, bottom: MON.y + MON.h };

// THE GAP EVERY SCREEN LEAVES AROUND ITSELF, in client pixels. One definition
// for the park screen and the stage, so the two cannot drift into being nearly
// the same margin -- which is worse than either being wrong, because it reads
// as a mistake rather than as a choice.
//
// Off the VIEWPORT, not the design canvas: the dash is anchored to the bottom
// of the frame, so on a short window design y=0 is already above the top of the
// screen and a design-space margin computed there lands off it entirely.
export function edgeGap(W, H, pr) {
  return Math.max(14, Math.round(Math.min(W, H) * PARK.gap)) / (pr || 1);
}

// `from` is the rect the screen grows OUT of, handed in by the renderer as
// tvRect(...) -- the live monitor glass, not a copy of MON.
//
// It used to hard-code MON, and that is only the right answer at look=0. Shifting
// into P from a leaned-in cockpit eases `look` down while this eases up, so the
// monitor was being drawn lifted and swollen (monRect grows with the lean) while
// the box started from the RESTING rect: the grow began somewhere the screen was
// not, which is exactly the "doesn't even match the size of the tv screen" that
// was reported. Reading the same function #tv is pinned with means the two
// cannot disagree.
export function parkRect(W, H, t, from) {
  const s = W / DW;
  const ty = H - DH * s;
  const k = Math.max(0, Math.min(1, t === undefined ? 1 : t));
  const e = k * k * (3 - 2 * k);  // smoothstep; a linear grow reads mechanical

  // THE GAP IS MEASURED OFF THE VIEWPORT, not off the design canvas -- and the
  // first version got that wrong in a way only a short window shows. The dash
  // is anchored to the BOTTOM of the frame, so on a 1280x577 window design y=0
  // is already 143px above the top of the screen: a 52-design-px top margin
  // computed there put the screen's top edge at client y = -108. A margin has
  // to be a margin against the thing it is a margin from.
  const gap = edgeGap(W, H, 1);

  // End: inset by the gap on the left, top and right, and stopping at the bezel
  // line, so the screen grows out of its own housing rather than sliding away
  // from it.
  const at = from || { x: MON.x * s, y: ty + MON.y * s,
                       w: MON.w * s, h: MON.h * s };
  const bottom = ty + PARK.bottom * s;
  const to = { x: gap, y: gap, w: W - gap * 2, h: Math.max(60, bottom - gap) };

  const x = at.x + (to.x - at.x) * e;
  const y = at.y + (to.y - at.y) * e;
  const w = at.w + (to.w - at.w) * e;
  const h = at.h + (to.h - at.h) * e;
  // The SCREEN half ends three quarters of the way across the FRAME, so the
  // split is expressed against the box actually being drawn -- held as a
  // constant fraction it would slide across the picture while the box grew.
  const split = w > 1 ? Math.max(0.35, Math.min(0.94, (W * PARK.right - x) / w)) : 0.76;
  // FADE THROUGH THE MONITOR'S OWN POSITION. At t=0 the box sits exactly where
  // the screen already is, and no lerp makes a bordered, rounded div line up
  // pixel-for-pixel with a bezel painted on a canvas -- the mismatch is at its
  // most visible precisely where the two shapes are closest. So for the first
  // third of the travel it is not drawn at all and the monitor you are looking
  // at is the monitor; it becomes opaque once it has left, which is the only
  // stretch where there is anything to see. Symmetric, so leaving folds back
  // into the bezel the same way.
  // 0.5, not 0.32. Measured every frame: at 0.32 the fade was complete by 72ms
  // -- three frames at the ~30fps this page runs while a scene is opening --
  // which reads as a pop rather than a dissolve. Half the travel gives it five
  // or six, and the box is still inside the monitor's own footprint for most of
  // them, which is the stretch the fade exists to cover.
  const kf = Math.max(0, Math.min(1, e / 0.5));
  return { x, y, w, h, t: e, split, gap, fade: kf * kf * (3 - 2 * kf) };
}

export function tvRect(look, nRows, W, H, tvOn) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, tvOn);
  const m = monRect(look, nRows, tvOn);
  return { x: m.x * s, y: ty + m.y * s, w: m.w * s, h: m.h * s };
}

// --- the mirrors ------------------------------------------------------------
// Two housings on stalks, mounted at the outer top corners of the hood and
// extending well ABOVE it -- wing mirrors, not another panel on the dash face.
// Each one centres on one of the two big dials (evidence at 176, drive at
// 1744), because the stalk has to come from somewhere and the dial bosses are
// the only structure out there.
//
// Design space, like everything else here, so the pair holds its place relative
// to the instruments through every lean and every window shape. The hood's top
// edge runs y=752 at the outer corners; a housing bottom at 707 clears it, and
// the stalk crosses the last 50px into the shell.
//
// The GLASS is not drawn. A <video> is pinned inside each housing by the
// renderer, the same arrangement the monitor already uses for its iframe --
// canvas paints the fitting, DOM plays the picture.
export const MIRROR = { w: 304, h: 171, y: 536, r: 12, inset: 7,
                        lx: 24, rx: DW - 328 };

// --- turning a head ---------------------------------------------------------
// A mirror head is ONE object made of two things: the housing is painted here,
// the glass is a <video> that CSS transforms. Aiming it therefore has to be the
// same projection on both sides, computed from one rule -- two ends each
// choosing their own perspective is how a frame and the picture inside it come
// apart at the edges, and the mismatch is worst exactly where they touch.
//
// The distance is a RATIO of the glass's width, and that is what lets a single
// number serve two unit systems: index.html hands in client px and gets client
// px back, this file hands in design px and gets design px. It is also why the
// turn is the same SHAPE at every window size -- a fixed distance would read as
// a gentle cant on a wide window and a swung door on a narrow one.
export const MIRROR_PERSP_X = 3;
export const mirrorPersp = glassW => glassW * MIRROR_PERSP_X;

// `perspective(P) rotateY(deg)` about (cx, cy), written out longhand. rotateY
// takes a point dx off the axis to dx*cos and pushes it dx*sin away from the
// eye; the divide that follows IS the foreshortening -- near edge grows, far
// edge shrinks, top and bottom cant toward each other. Returns a function, so a
// path can be walked through it point by point.
// `k` comes back as a third value: it is how much the surface is magnified AT
// that point, which is what anything drawn ON the face has to be scaled by.
export function mirrorTurn(deg, persp, cx, cy) {
  const t = deg * Math.PI / 180, cos = Math.cos(t), sin = Math.sin(t);
  return (x, y) => {
    const dx = x - cx, k = persp / (persp + dx * sin);
    return [cx + dx * cos * k, cy + (y - cy) * k, k];
  };
}

// Text on a turned face, drawn a CHARACTER AT A TIME. One `scale()` for the
// whole line is an affine again, and an affine cannot taper: at a few degrees
// that error is a third of a pixel and beneath noticing, but at MIR_TILT the
// near end of a caption is magnified some 17% more than the far end, and a line
// of type that ignores that sits on the surface like a decal rather than like
// something printed on it. Each character is placed at its own projected point
// and scaled by its own `k`, which is piecewise-correct and costs one measure
// per glyph on two short captions.
function turnedText(c, text, cx, cy, turn, cos) {
  const total = c.measureText(text).width;
  let dx = -total / 2;
  for (const ch of text) {
    const cw = c.measureText(ch).width;
    const [px, py, k] = turn(cx + dx + cw / 2, cy);
    c.save();
    c.translate(px, py); c.scale(cos * k, k);
    c.fillText(ch, 0, 0);
    c.restore();
    dx += cw;
  }
}

// The outline `rr` lays down, walked as points and put through `turn`. Canvas
// 2D cannot do this with its own transform: that transform is AFFINE, and an
// affine maps a rectangle to a parallelogram -- it can squeeze and it can shear
// but it cannot taper, which is the one thing a turn is made of. So the taper
// is built into the path. The corners are sampled for the same reason: the
// projection of an arc is not an arc, and `arcTo` would quietly straighten the
// near corners back out.
function rrTurned(c, x, y, w, h, r, turn) {
  const SEG = 5;
  const pts = [];
  const corner = (ax, ay, a0) => {
    for (let i = 0; i <= SEG; i++) {
      const a = a0 + (Math.PI / 2) * (i / SEG);
      pts.push([ax + Math.cos(a) * r, ay + Math.sin(a) * r]);
    }
  };
  corner(x + w - r, y + r, -Math.PI / 2);
  corner(x + w - r, y + h - r, 0);
  corner(x + r, y + h - r, Math.PI / 2);
  corner(x + r, y + r, Math.PI);
  c.beginPath();
  for (let i = 0; i < pts.length; i++) {
    const [px, py] = turn(pts[i][0], pts[i][1]);
    if (i) c.lineTo(px, py); else c.moveTo(px, py);
  }
  c.closePath();
}

// Where a mirror's GLASS lands in canvas pixels, under drawDash's transform.
// Same job and same discipline as tvRect(): the thing that paints the housing
// and the thing that pins the video into it read one definition.
export function mirrorRect(side, look, W, H, tvOn) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, tvOn);
  const i = MIRROR.inset;
  const x = (side === 'left' ? MIRROR.lx : MIRROR.rx) + i;
  return { x: x * s, y: ty + (MIRROR.y + i) * s,
           w: (MIRROR.w - i * 2) * s, h: (MIRROR.h - i * 2) * s };
}

// DOES THIS MIRROR STILL HAVE ITS OWN AIR?
//
// The monitor grows toward the full frame as the eye goes down -- 352..928 at
// rest, 150..1770 leaned in -- and on the way it takes the space the housings
// are mounted in. The canvas handles that by itself, because drawMonitor()
// paints after drawMirror() and simply covers it; the <video> pinned into the
// housing does NOT, and floated over the control rows at z-index 7. Reported as
// the camera being z-indexed above the screen, which is what it looked like.
//
// A measured overlap and not a threshold on `look`: the two rects reach each
// other at different leans (the monitor is not centred at rest), and a constant
// picked by eye would need re-picking the first time MON or MIRROR moves.
export function mirrorClear(side, look, nRows, tvOn) {
  if (tvOn) return false;
  // AND NOT WHILE THE DECK IS UP. The mirrors are dash furniture at design
  // y 536, so a raised dash carries them honestly up the frame -- measured at
  // full rise, the right housing lands at client y 38, straight through the
  // MILEPOST panel, and the left one through DISTRICT. Both of those are pinned
  // to the WINDOW and cannot move out of the way (see pillTopY: that is the
  // whole point of them). So the thing that moved is the thing that yields.
  //
  // It costs nothing to give up: you are reading a page. The camera and the
  // reel are what is behind and beside a car that is driving.
  if (deckRise > 0.35) return false;
  const m = monRect(look, nRows, tvOn);
  const x = side === 'left' ? MIRROR.lx : MIRROR.rx;
  // The label plate sits 19px above the housing and is part of the fitting.
  const y = MIRROR.y - 19, h = MIRROR.h + 19;
  return !(x < m.x + m.w && x + MIRROR.w > m.x &&
           y < m.y + m.h && y + h > m.y);
}

function drawMirror(c, side, st) {
  const x = side === 'left' ? MIRROR.lx : MIRROR.rx;
  const y = MIRROR.y, w = MIRROR.w, h = MIRROR.h;
  const live = side === 'left' ? st.camOn : st.vidOn;

  // the stalk, drawn first so the housing sits on top of its own mount
  const sx = x + w / 2;
  c.beginPath();
  c.moveTo(sx - 13, y + h - 6); c.lineTo(sx + 13, y + h - 6);
  c.lineTo(sx + 9, 764); c.lineTo(sx - 9, 764); c.closePath();
  const sg = c.createLinearGradient(sx - 13, 0, sx + 13, 0);
  sg.addColorStop(0, '#0b0f1c'); sg.addColorStop(0.5, P.panel2); sg.addColorStop(1, '#0b0f1c');
  c.fillStyle = sg; c.fill();
  c.lineWidth = 2; c.strokeStyle = P.rim; c.globalAlpha = 0.6; c.stroke();
  c.globalAlpha = 1;

  // The head turns on the stalk drawn above -- the mount stays put, the fitting
  // and its glass swing together. `turn` is null at rest so a mirror nobody is
  // touching keeps `rr`'s real arcs instead of a polygon standing in for them.
  const deg = (st.mirTilt && st.mirTilt[side]) || 0;
  const turn = deg
    ? mirrorTurn(deg, mirrorPersp(w - MIRROR.inset * 2), x + w / 2, y + h / 2)
    : null;
  if (turn) rrTurned(c, x, y, w, h, MIRROR.r, turn);
  else rr(c, x, y, w, h, MIRROR.r);
  c.fillStyle = '#05070e'; c.fill();
  c.lineWidth = 3; c.strokeStyle = live ? P.accent : P.rim;
  c.globalAlpha = live ? 1 : 0.55; c.stroke(); c.globalAlpha = 1;

  // A DARK HOUSING WITH NOTHING IN IT is indistinguishable from a rendering
  // fault, and the left one is off by default -- so the empty state has to say
  // which nothing it is. Only drawn when the glass is dark; a live mirror has
  // its own picture and does not want a caption over it.
  if (!live) {
    // This caption is painted ON the glass -- a dark mirror's <video> is
    // transparent, so the words ARE its face -- which means it turns with the
    // head or the head visibly turns without its own reflection. A 2D context
    // cannot project text, so the anchor goes through the real projection and
    // the lettering takes the cosine alone: across a caption this size that
    // drops the taper term below a third of a pixel, and a third of a pixel is
    // not worth a second way of drawing text.
    c.save();
    c.textAlign = 'center'; c.textBaseline = 'middle';
    const cos = Math.cos(deg * Math.PI / 180);
    const line = (text, dy, fill, font) => {
      c.fillStyle = fill; c.font = font;
      if (turn) turnedText(c, text, x + w / 2, y + h / 2 + dy, turn, cos);
      else c.fillText(text, x + w / 2, y + h / 2 + dy);
    };
    line(side === 'left' ? 'CAMERA OFF' : 'NO REEL LOADED', -7,
         'rgba(255,255,255,0.30)', '700 13px Arial');
    line(side === 'left' ? 'click to look behind the scenes' : 'c-u-l8er.link', 13,
         'rgba(255,255,255,0.18)', '600 11px Arial');
    c.textBaseline = 'alphabetic';
    c.restore();
  }
  // The label sits ABOVE the housing, which is open sky -- and open sky is
  // where the billboards are. Amber text straight onto a passing sign is two
  // pieces of writing in the same place, so it gets its own ground first.
  const tag = side === 'left' ? 'BEHIND THE SCENES' : 'C U L8ER';
  c.textAlign = 'left';
  c.font = '700 11px Arial';
  const tw = c.measureText(tag).width;
  rr(c, x + 1, y - 19, tw + 14, 16, 5);
  c.fillStyle = 'rgba(4,6,12,0.82)'; c.fill();
  c.fillStyle = live ? P.accent : 'rgba(255,255,255,0.42)';
  c.fillText(tag, x + 8, y - 8);
}

// The dash's one transform: design space onto the canvas, anchored to the
// bottom and lifted by the lean. Exported because the two big dials are painted
// on a SECOND canvas that sits above the mirror glass (see drawDials), and two
// layers of the same instrument panel drifting apart by a pixel is exactly what
// a shared definition is for. Leaves the context saved -- the caller restores.
export function dashXform(c, W, H, st) {
  const s = W / DW;
  c.save();
  c.translate(0, H - DH * s - dashLift(st.look || 0, H, !!st.tv));
  c.scale(s, s);
  return s;
}

// THE DECK IS THE LIFT. The dash is anchored to the bottom, so every pixel it
// is raised by is a pixel of empty frame underneath it -- that band was already
// there as a by-product of the lean, and #deck is what now lives in it. Which
// means the band's height must not be computed anywhere: it IS this number, and
// a deck placed off a second copy would slide against the dash it hangs from.
//
// Two terms, deliberately separate. `look` is the PEEK -- leaning in shows you
// there is something down there without committing the frame to it. `deck` is
// what the wheel drives, and it is the one that makes the band a page.
//
// No lift at all while a page is on the TV: that state already spends the whole
// frame on the page, and raising the dash under it would open a band nothing
// could be read in.
export const DECK = { peek: 0.17, rise: 0.34 };

// MODULE STATE, and it is the lesser of two evils. Ten functions in this file
// convert design coordinates to client ones, and every one of them used to
// spell `look * (H * 0.17)` out for itself -- which was already ten copies of
// one number and became a real fault the moment a second term joined it: the
// dash would ride up and the mirrors, the pill, the stage, the hood clip and
// the TV would all stay where the dash used to be. (That is precisely what the
// first build of the deck did, visibly, in one screenshot.)
//
// The alternative was threading a `deck` argument through eight exported
// signatures and every call site, where a missed one is a silently misplaced
// rectangle rather than an error. A per-frame property of the whole transform
// is what this is, so it is held once and read by everything, and `setDeckRise`
// is called at the top of the frame before anything asks for geometry.
let deckRise = 0;
export function setDeckRise(v) {
  deckRise = Math.max(0, Math.min(1, v || 0));
}

// THE ONE DEFINITION OF HOW FAR THE DASH IS RAISED. `look` is the peek, the
// deck's rise is the rest, and a page on the TV suppresses both -- that state
// already spends the whole frame on the page, and raising the dash under it
// would open a band nothing could be read in.
export function dashLift(look, H, tvOn) {
  if (tvOn) return 0;
  return (look || 0) * (H * DECK.peek) + deckRise * (H * DECK.rise);
}

// Where the band starts, in the same pixels the caller measured H in. The dash
// design box ends at `ty + DH*s` = `H - lift`, so the deck is exactly the strip
// below that -- no arithmetic of its own, which is the point.
export function deckTop(look, H, tvOn) { return H - dashLift(look, H, tvOn); }

// How swollen a dial is drawn. Hover grows it, and the growth has to be the
// same number in the layer that PAINTS the dial and the hit test that decides
// what you clicked -- they are two readings of one control.
export function dialRadius(which, st) {
  const hv = st.hover || {};
  return 122 * (1 + (hv.kind === 'gauge' && hv.name === which
                     ? 0.09 * (st.hoverT || 0) : 0));
}

// EVIDENCE and DRIVE, on their own layer above the mirrors. They are the only
// instruments a mirror can reach, being the two directly under the housings,
// and a housing swinging over the speed you are doing is an ornament covering a
// reading -- §10.4's rule that an instrument may sit over the windshield but
// never over something you are meant to read, applied the other way up.
//
// Its own canvas rather than a z-index, because the dash is ONE canvas and the
// glass is a DOM <video> between it and the sky: a layer is the only way for
// part of a canvas to come out above an element that is above the rest of it.
export function drawDials(c, W, H, st) {
  c.clearRect(0, 0, W, H);
  dashXform(c, W, H, st);
  // UNDER THE MONITOR, THOUGH. This layer exists to beat the mirror GLASS, and
  // it must not beat the console: the monitor grows across the dash as the eye
  // goes down and had always painted over these two dials, so lifting them up
  // here put a speed reading over the controls you leaned in to read. The panel
  // is on the canvas BELOW and cannot simply be drawn on top of a layer above
  // it, so its rect is cut out of this one instead -- same answer as the hood's
  // clip on #dashcv, one storey up.
  const b = monBezel(monRect(st.look || 0, monRows(st), !!st.tv), 2);
  c.beginPath();
  c.rect(-DW, -DH, DW * 3, DH * 3);
  rrPath(c, b.x, b.y, b.w, b.h, b.r);
  c.clip('evenodd');
  gauge(c, 176, 892, dialRadius('evidence', st), st.evidence, 'EVIDENCE');
  gauge(c, 1744, 892, dialRadius('drive', st), st.speedNorm, 'DRIVE');
  // The speed itself, and it comes UP HERE WITH ITS DIAL. Left behind on the
  // dash canvas it was drawn at y 1004, which is inside a disc running to 1014
  // -- so the face now painted on this layer covered the number while
  // 'UNITS/SEC' at 1024 cleared the edge and stayed. One readout, half of it
  // visible, is worse than either layer alone: **a reading and its units are
  // one instrument and belong on one layer.**
  c.fillStyle = P.accent; c.font = '700 30px Arial'; c.textAlign = 'center';
  c.fillText((st.speed || 0).toFixed(1), 1744, 1004);
  c.fillStyle = 'rgba(255,255,255,0.5)'; c.font = '600 13px Arial';
  c.fillText('UNITS/SEC', 1744, 1024);
  c.restore();
}

export function drawDash(c, W, H, st) {
  const look = st.look || 0;
  frameI++;
  c.clearRect(0, 0, W, H);

  // Everything is drawn in the ORIGINAL 1920x1080 design space and mapped by
  // one transform, which is the only way the authored layout survives a
  // different window size. Looking down lifts the whole panel rather than
  // re-laying it out, so the instruments never move relative to each other.
  const s = dashXform(c, W, H, st);

  const topY = 712;
  const grad = c.createLinearGradient(0, topY - 46, 0, DH + 460);
  grad.addColorStop(0, P.panel2);
  grad.addColorStop(0.18, P.panel);
  grad.addColorStop(1, '#04050a');
  const BOT = DH + 460;                 // past the design height; see note above
  c.beginPath();
  c.moveTo(0, BOT); c.lineTo(0, topY + 40);
  c.quadraticCurveTo(DW / 2, topY - 46, DW, topY + 40);
  c.lineTo(DW, BOT); c.closePath();
  c.fillStyle = grad; c.fill();
  c.beginPath();
  c.moveTo(0, topY + 40);
  c.quadraticCurveTo(DW / 2, topY - 46, DW, topY + 40);
  c.lineWidth = HOOD.lw; c.strokeStyle = P.accent;
  c.globalAlpha = 0.5; c.stroke(); c.globalAlpha = 1;

  // BASS became EVIDENCE; DRIVE keeps its place and reads real speed. Both
  // dials AND the speed readout under DRIVE are painted by drawDials onto a
  // layer above the mirror glass, so a swinging housing cannot come over a
  // reading. Everything else about them -- the hit test, the hover swell, the
  // design coordinates -- is unchanged and still lives in this file.
  // `st.hover`/`st.hoverT` went with them: the dials were the only thing in
  // here reading either.

  // Mounted on the hood, so they are painted after it and before everything
  // that stands in front of it. Gone while a page is up, for the same reason
  // the pill and the HUD panels are: the screen takes the whole frame and two
  // mirrors floating over a web page are two mirrors in the way. Gone as soon
  // as the growing monitor reaches them, too -- drawMonitor() below would cover
  // the housing anyway, but the LABEL sits above it and would survive as a
  // caption for something no longer there.
  const nRows = monRows(st);
  // Not out of D. The housings are mounted in the windshield, which is the
  // exact rectangle a scene takes (stageRect), so painting them under a scene
  // is a fitting drawn behind something opaque -- and its label plate, which
  // sits in open sky above the housing, would be the one part that showed.
  if ((st.gear || 'D') === 'D')
    for (const side of ['left', 'right'])
      if (mirrorClear(side, look, nRows, !!st.tv)) drawMirror(c, side, st);

  tubeRack(c, st.gauges, st.tube,
           (st.hover || {}).kind === 'tube' ? st.hover.name : null, st.hoverT || 0);
  // RAISED AND SHRUNK TOGETHER, because it cannot be raised alone. At full roll
  // the rim's farthest point is ~0.99 of the radius, and the tube rack's labels
  // sit at design y 806 -- so the old 192 at y 1016 was already within 21px of
  // them and had nowhere to go. 160 at 968 lifts it 48px and still stops at 810
  // when hard over. Its bottom then reaches 1088 against a design space that
  // ends at 1080: the last 8px of the bottom curve stay under the frame, which
  // is 5 screen px and the part of a yoke you never see anyway.
  //
  // SKIPPED WHEN THE MESH IS UP. yoke3d.js draws the same object with real
  // lights on its own canvas above this one; painting both would put a flat
  // yoke behind a lit one at the same coordinates. This branch is the fallback
  // and has to stay: a second WebGL context is a thing that can fail to be
  // granted, and a dashboard with no wheel at all is worse than a flat one.
  if (!st.yoke3d) wheel(c, WHEEL.x, WHEEL.y, WHEEL.r, st.roll || 0, st.pitch || 0);
  // BEFORE the monitor: console furniture mounted beside the column, so it sits
  // on the dash face and under anything that grows over the dash face. What
  // changed is that it is no longer CULLED when the panel reaches it -- it is
  // drawn every time and the panel simply covers the part it covers, so the
  // detents below the panel stay under your hand instead of the whole stick
  // vanishing. Being partly hidden is a thing you can see; being gone is not.
  if (shiftClear(look, nRows, !!st.tv)) drawShifter(c, st);
  drawMonitor(c, monRect(look, monRows(st), !!st.tv), st, frameI);

  // top-centre pill: the milepost where the year used to be.
  //
  // NOT OUT OF D EITHER. The pill sits at design y 40..132, which is inside the
  // stage -- so with a scene up it is painted underneath one, contributing
  // nothing but a rectangle ghosting through wherever the stage is less than
  // opaque. There is no flight to report while you are parked, which is the
  // same argument the page branch below already makes.
  //
  // NOT WHILE A PAGE IS UP. At full lean the iframe starts a few pixels below
  // the pill's top edge, so all that survives is a sliver of its amber stroke
  // running across the middle of the screen -- a rounded rectangle with only
  // its lid showing. There is no flight to report while you are reading a web
  // page anyway; this is the same call as hiding the HUD panels and the voice
  // controls, which the same page already displaces.
  //
  // NOT WITH THE DECK UP, for the same reason as both of those: the pill is
  // pinned to the top of the window and the risen dash brings the mirrors and
  // the tube rack up through it. Same call, third state.
  if (!st.tv && (st.gear || 'D') === 'D' && deckRise <= 0.35) {
  const pillW = PILL.w, pillH = PILL.h, pillX = PILL.x;
  // Pinned to the window's top rather than the design space's -- see pillTopY.
  const pillY = pillTopY(look, W, H);
  const bearing = (st.steer > 0.04 ? 'BEARING RIGHT'
                 : st.steer < -0.04 ? 'BEARING LEFT' : 'HOLDING STRAIGHT');
  c.save();
  c.globalAlpha = 0.86; rr(c, pillX, pillY, pillW, pillH, 18);
  c.fillStyle = '#05060b'; c.fill();
  c.globalAlpha = 1; c.lineWidth = 2.5; c.strokeStyle = P.rim; c.stroke();
  c.textAlign = 'left'; c.textBaseline = 'middle';
  c.fillStyle = 'rgba(255,255,255,0.5)'; c.font = '700 13px Arial';
  c.fillText('TRAAVIIS · ' + String(st.lane || '—').toUpperCase() + ' IS ON',
             pillX + 26, pillY + 24);
  c.fillStyle = P.accent; c.font = '900 52px "Arial Black", Arial';
  c.shadowColor = P.accent; c.shadowBlur = 16;
  c.fillText(String(st.milepost ?? 0), pillX + 24, pillY + 60);
  c.shadowBlur = 0;
  c.fillStyle = (st.steer || 0) >= 0 ? P.accent : P.warn;
  c.font = '700 15px Arial'; c.textAlign = 'right';
  c.fillText(bearing + ' · ' + (st.backlog > 0 ? 'work landing' : 'quiet'),
             pillX + pillW - 26, pillY + 46);
  c.textBaseline = 'alphabetic';
  c.restore();
  }

  c.restore();

  c.textAlign = 'center';
  c.fillStyle = 'rgba(255,255,255,0.42)';
  c.font = '600 ' + Math.max(13, Math.round(H * 0.015)) + 'px Arial';
  // V DOES NOTHING OUT OF D -- a scene owns the keyboard -- so offering it
  // there is a caption for a control that has been taken away. G walks the
  // gate and Esc drops back into D, which are the two that still answer.
  c.fillText((st.gear || 'D') !== 'D' ? 'G · next gear      Esc · back to the road'
             : look > 0.5 ? 'V · look up      ↑/↓ · select'
                          : 'V · look down into the cockpit', W * 0.5, H - 14);

  // Last, and inside the same design transform the instruments were drawn in,
  // so the plate grows out of the dial rather than appearing on top of it.
  if (st.morph) {
    const s2 = W / DW;
    c.save();
    c.translate(0, H - DH * s2 - dashLift(look, H, !!st.tv));
    c.scale(s2, s2);
    drawMorph(c, st.morph, st.morphT || 0);
    c.restore();
  }
}


// --- hit testing ------------------------------------------------------------
// The same geometry drawDash paints with, run backwards. Deriving the rects
// here rather than hard-coding a second copy is what stops the clickable areas
// drifting away from the drawn ones the first time a layout constant changes.
// --- morphing an instrument into its own page -------------------------------
// The road folds up when you click the ROAD. Everything on the dashboard is a
// different surface, and each one should become the page in its own right: the
// dial you clicked grows into the panel, the monitor you clicked grows into the
// panel. Standing the road up to read a gauge was answering a question nobody
// asked -- the gauge is right there.
//
// All of these are DESIGN-space rectangles (1920x1080). The renderer converts.
export const DESIGN = { w: DW, h: DH };

// The top-centre pill, in design space. Exported because the cockpit's voice
// plate has to sit UNDER it and there is no other way to find out where it is:
// it is painted on the canvas, so the document cannot see it, and it was
// therefore invisible to every scan for overlapping boxes. Same discipline as
// monRect/tvRect -- the thing that draws it and the thing that avoids it read
// one definition, so they cannot drift apart.
export const PILL = { w: 520, h: 92, x: DW / 2 - 260, y: 40 };

// Where the pill lands in CANVAS pixels, under the same transform drawDash()
// uses. Returns null when a page is up, because the pill is not drawn then.
// THE PILL HANGS FROM THE TOP OF THE WINDOW, not from the top of the design
// space -- and those are the same thing only when the window happens to have
// the design's own aspect ratio. Everything else on the dash is furniture in a
// car and is rightly anchored to the BOTTOM with it (`ty = H - DH*s`), but the
// pill and the narration plate below it are a HEADS-UP READOUT: they belong to
// the frame, not to the car. On a 2000x1662 window the bottom anchor put design
// y 40 some 578px down, which is the middle of the picture.
//
// Returns the design-space y that lands PILL.y below the top of the viewport,
// so drawDash can keep drawing inside the one design transform. Identical to
// PILL.y when ty is 0, which is the case the layout was authored at.
export function pillTopY(look, W, H) {
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, false);
  return PILL.y - ty / s;
}

export function pillRect(look, W, H, tvOn) {
  if (tvOn) return null;
  const s = W / DW;
  const ty = H - DH * s - dashLift(look, H, false);
  // Read through pillTopY so the rect and the painting cannot disagree about
  // where the pill is; it reduces to PILL.y * s, and writing THAT here instead
  // would be the second copy of a rule that has already moved once.
  return { x: PILL.x * s, y: ty + pillTopY(look, W, H) * s,
           w: PILL.w * s, h: PILL.h * s };
}

// Where any instrument grows to. Inset rather than full-bleed so the thing it
// grew out of is still visible around the edge -- otherwise the morph reads as
// a screen change rather than as this object opening.
// Nearly the whole face. The first version stopped at 780 of 1080 -- about
// 72% of the height -- which left a band of dashboard under the panel and made
// a full page look like a widget that had failed to finish opening.
export const PANEL = { x: 130, y: 46, w: DW - 260, h: DH - 108, r: 22 };

export function sourceRect(kind, name, st) {
  if (kind === 'gauge') {
    const cx = name === 'drive' ? 1744 : 176, cy = 892, r = 122;
    return { x: cx - r, y: cy - r, w: r * 2, h: r * 2, r };
  }
  if (kind === 'tube') {
    const names = Object.keys(st.gauges || {});
    const i = Math.max(0, names.indexOf(name));
    const x0 = 982, base = 790, span = 30 * (13 + 8) - 8;
    const slot = span / Math.max(1, names.length), tw = slot - 14, th = 74;
    return { x: x0 + i * slot, y: base - th, w: tw, h: th, r: 5 };
  }
  if (kind === 'monitor' || kind === 'screens') {
    const m = monRect(st.look || 0, monRows(st), !!st.tv);
    return { x: m.x, y: m.y, w: m.w, h: m.h, r: 14 };
  }
  return { x: DW / 2 - 60, y: DH / 2 - 40, w: 120, h: 80, r: 10 };
}

export function lerpRect(a, b, t) {
  const k = t * t * (3 - 2 * t);          // smoothstep; a linear grow reads mechanical
  return { x: a.x + (b.x - a.x) * k, y: a.y + (b.y - a.y) * k,
           w: a.w + (b.w - a.w) * k, h: a.h + (b.h - a.h) * k,
           r: a.r + (b.r - a.r) * k };
}

// The plate the instrument becomes. Drawn on the dash canvas, in the same
// design space as the instrument, so the growth is continuous with the thing
// that started it rather than a DOM box appearing over the top of it.
export function drawMorph(c, m, t) {
  // THE PLATE IS THE TRANSITION, NOT THE FRAME.
  //
  // It used to stay at full strength once open, sitting a little proud of the
  // DOM panel -- so a finished modal had two borders around it, the canvas
  // plate outside and the page's own edge inside. The plate now fades out as
  // the page becomes opaque: it carries the growth and then gets out of the
  // way, leaving exactly one frame. (It also drew its own inner rim, which
  // made three lines at the corner.)
  const fade = 1 - Math.max(0, Math.min(1, (t - 0.82) / 0.16));
  const a = Math.min(1, t * 2.2) * fade;
  if (a <= 0.002) return;
  c.save();
  c.globalAlpha = a;
  rr(c, m.x, m.y, m.w, m.h, Math.max(2, m.r));
  c.fillStyle = 'rgba(7,11,22,0.96)';
  c.fill();
  c.lineWidth = 2.5;
  c.strokeStyle = 'rgba(45,226,230,' + (0.30 + 0.45 * t).toFixed(3) + ')';
  c.stroke();
  c.restore();
}

export function hitTest(px, py, W, H, st) {
  const look = st.look || 0;
  const s = W / DW;
  // THE SAME LIFT dashXform APPLIES. This used to spell `look * (H * 0.17)` out
  // again, which was already one copy too many and became a real fault the
  // moment the deck added a second term: the dash would ride up and every hit
  // region would stay where the dash used to be.
  const ty = H - DH * s - dashLift(look, H, !!st.tv);
  // back into design space
  const x = px / s, y = (py - ty) / s;

  // THE STATION LABEL, and it is a control rather than a caption. `traaviis.com`
  // sits on the bezel above the glass and did nothing: it is outside the monitor
  // rect, so hitTest fell through to "the click was meant for the world behind
  // it" and picked a billboard instead. Tested FIRST because at rest it lands at
  // y=704, a few pixels above the tube rack's band and inside `lookToggle`'s.
  //
  // Only drawn when no page is up (drawMonitor), so only offered then -- the
  // one state where the menu it opens is the thing that would appear.
  if (!st.tv) {
    const m = monRect(look, monRows(st), false);
    if (x >= m.x && x <= m.x + 150 && y >= m.y - 34 && y <= m.y - 4)
      return { kind: 'label' };
  }

  // THE SHIFTER, before the tube rack and long before `lookToggle`. It lives on
  // the dash face at y 828..1068, which `lookToggle`'s `y > 712` swallows
  // whole -- so tested late it would never be reached and every click on the
  // gate would toggle the lean instead of changing gear.
  if (shiftClear(look, monRows(st), !!st.tv)) {
    const gi = shiftAt(x, y);
    // ...but not through the panel. The stick is drawn UNDER the monitor, so
    // once the panel has grown over the top of the gate those detents are
    // painted over -- and a gear you cannot see must not take a click from the
    // row that is visibly sitting there. Tested against the BEZEL, which is
    // what is actually painted (monBezel), not the screen rect inside it.
    // Naturally false at rest, where the monitor is nowhere near the gate.
    const b = monBezel(monRect(look, monRows(st), false));
    const buried = !st.tv && x >= b.x && x <= b.x + b.w
                          && y >= b.y && y <= b.y + b.h;
    if (gi >= 0 && !buried) return { kind: 'gear', index: gi, name: GEARS[gi].id };
  }

  // tube rack
  const names = Object.keys(st.gauges || {});
  if (names.length) {
    const x0 = 982, base = 790, span = 30 * (13 + 8) - 8;
    const slot = span / names.length, tw = slot - 14, th = 74;
    if (y >= base - th - 8 && y <= base + 26) {
      for (let i = 0; i < names.length; i++) {
        const bx = x0 + i * slot;
        if (x >= bx - 6 && x <= bx + tw + 6) return { kind: 'tube', name: names[i] };
      }
    }
  }

  // THE CONTROL ROWS ARE GONE FROM HERE. They were a hit region on the canvas
  // matching rows drawMonitor painted into the swollen panel; both are now DOM
  // in #deck, which takes its own clicks. A `row` kind returned from here would
  // be a region nothing draws -- an invisible control, which is the worse half
  // of the pair of faults the shifter's `buried` test exists to prevent.

  // The two round gauges. EVIDENCE was drawn at 176,892 r122 and had no hit
  // region at all -- the most loaded number on the dash and nothing happened
  // when you clicked it. DRIVE is the same instrument for speed and backlog.
  for (const [gx, gy, kind] of [[176, 892, 'evidence'], [1744, 892, 'drive']]) {
    if (Math.hypot(x - gx, y - gy) <= 132) return { kind: 'gauge', name: kind };
  }

  // THE MONITOR ITSELF, at ANY lean, whenever no page is loaded. This is the
  // screen, not the frame around it: the rows sit on it and are tested first
  // above, so anything else on the glass opens the screen.
  //
  // The `look > 0.35` gate that used to be here made the screen unaimable in
  // the state you are actually in most of the time. Measured while flying
  // (look = 0) across the whole frame: `monitor` appeared 0 times, and the
  // glass returned `lookToggle` like the rest of the dash face -- so pointing
  // at the screen did nothing and hovering it could not light anything up.
  // The rows stay gated, because the rows are only drawn while leaning in.
  if (!st.tv) {
    const m = monRect(look, monRows(st), false);
    if (x >= m.x && x <= m.x + m.w && y >= m.y && y <= m.y + m.h)
      return { kind: 'monitor' };
  }

  // The bezel around the monitor while a page IS up. The iframe takes its own
  // clicks -- it is a real page -- so the frame is the only part of the screen
  // the cockpit still owns while something is showing on it.
  if (st.tv && y > 712) return { kind: 'screens' };

  // the dash face itself toggles the lean, so the cockpit is reachable by mouse
  if (y > 712 && !st.tv) return { kind: 'lookToggle' };
  return null;
}
