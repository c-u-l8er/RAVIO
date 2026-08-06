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
  c.beginPath(); c.moveTo(x + r, y);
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

export function wheel(c, cx, cy, rad, angle) {
  c.save(); c.translate(cx, cy); c.rotate(angle);
  c.beginPath(); c.arc(0, 0, rad, 0, Math.PI * 2);
  c.lineWidth = 30; c.strokeStyle = '#0c0d12'; c.stroke();
  c.lineWidth = 7; c.strokeStyle = P.rim; c.stroke();
  for (const sp of [-Math.PI / 2, Math.PI / 6, Math.PI - Math.PI / 6]) {
    c.save(); c.rotate(sp);
    c.beginPath(); c.moveTo(0, 0); c.lineTo(0, rad - 16);
    c.lineWidth = 24; c.strokeStyle = '#0c0d12'; c.stroke();
    c.lineWidth = 9; c.strokeStyle = P.rim; c.stroke();
    c.restore();
  }
  c.beginPath(); c.arc(0, 0, rad * 0.3, 0, Math.PI * 2);
  c.fillStyle = '#0a0b10'; c.fill();
  c.lineWidth = 3; c.strokeStyle = P.accent; c.stroke();
  saucer(c, rad * 0.0041);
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
    glow.addColorStop(0, hot ? 'rgba(255,214,120,0.95)' : 'rgba(232,150,70,0.85)');
    glow.addColorStop(0.45, hot ? 'rgba(242,193,78,0.35)' : 'rgba(200,134,42,0.28)');
    glow.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = glow; c.fillRect(x - w, gy, w * 3, gh);

    // the element itself
    c.strokeStyle = hot ? '#fff3cf' : '#ffb46b';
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
    c.strokeStyle = 'rgba(255,90,60,0.85)'; c.lineWidth = 1.5;
    c.beginPath(); c.moveTo(x - 2, by); c.lineTo(x + w + 2, by); c.stroke();
  }

  // bakelite base + pins
  c.fillStyle = '#0b0c12';
  c.fillRect(x - 2, gy + gh, w + 4, baseH);
  c.strokeStyle = 'rgba(200,134,42,0.5)'; c.lineWidth = 1;
  c.strokeRect(x - 2, gy + gh, w + 4, baseH);
  c.fillStyle = 'rgba(200,134,42,0.55)';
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

function tubeRack(c, gauges, selected, hover, hoverT) {
  const x0 = 982, base = 790, span = 30 * (13 + 8) - 8;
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

// The monitor. In the original this is where the film plays. Here it is the
// dashboard TV: a now-playing card while flying, and the TRAAVIIS controls when
// the pilot leans in. `look` expands it toward the whole dash rather than
// dropping a separate panel over the instruments -- leaning in to read a screen
// is the gesture, and it keeps one surface instead of two fighting for space.
const DW = 1920, DH = 1080;
const MON = { x: 352, y: 720, w: 576, h: 324 };

function monRect(look, nActions, tvOn) {
  const t = Math.min(1, Math.max(0, (look - 0.05) / 0.75));
  const rows = Math.max(1, Math.min(7, nActions || 1));
  // A selected website takes almost the whole screen: you are reading a page
  // now, not glancing at a dash monitor. The control list keeps the smaller
  // target, because that one is meant to be read WITH the instruments.
  const big = tvOn
    ? { x: 40, y: 56, w: DW - 80, h: DH - 112 }
    : { x: 150, y: 300, w: 1620, h: Math.min(700, 130 + rows * 78) };
  return {
    x: MON.x + (big.x - MON.x) * t,
    y: MON.y + (big.y - MON.y) * t,
    w: MON.w + (big.w - MON.w) * t,
    h: MON.h + (big.h - MON.h) * t,
    t,
  };
}

function drawMonitor(c, m, st, i) {
  rr(c, m.x - 16, m.y - 40, m.w + 32, m.h + 58, 20);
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
  if (!st.tv) {
  c.fillStyle = P.accent; c.font = '700 17px Arial'; c.textAlign = 'left';
  c.fillText('traaviis.com', m.x + 6, m.y - 16);
  if (Math.floor(i / 12) % 2 === 0) {
    c.beginPath(); c.arc(m.x + m.w - 16, m.y - 21, 7, 0, Math.PI * 2);
    c.fillStyle = P.warn; c.fill();
    c.fillStyle = 'rgba(255,255,255,0.85)'; c.font = '700 13px Arial';
    c.textAlign = 'right'; c.fillText('ON AIR', m.x + m.w - 28, m.y - 16);
  }
  }

  // screen
  rr(c, m.x, m.y, m.w, m.h, 10); c.fillStyle = '#04060c'; c.fill();
  c.save(); rr(c, m.x, m.y, m.w, m.h, 10); c.clip();
  const g = c.createLinearGradient(0, m.y, 0, m.y + m.h);
  g.addColorStop(0, 'rgba(45,226,230,0.12)');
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
    c.textAlign = 'center';
    c.fillStyle = P.accent; c.font = '800 22px Arial';
    c.fillText('W.W.W. RAVIO', cx, m.y + 42);
    c.fillStyle = 'rgba(255,255,255,0.38)'; c.font = '600 12px Arial';
    c.fillText('NOW FLYING', cx, m.y + 64);
    c.fillStyle = '#fff'; c.font = '800 34px Arial';
    c.fillText(String(st.lane || '—'), cx, m.y + 128);
    c.fillStyle = 'rgba(255,255,255,0.55)'; c.font = '600 15px Arial';
    c.fillText(String(st.rung || 'unrecorded') + '  ·  ALT ' + (st.altitude || 0),
               cx, m.y + 162);
    c.strokeStyle = 'rgba(255,255,255,0.12)'; c.lineWidth = 1;
    c.beginPath(); c.moveTo(m.x + 40, m.y + m.h - 96);
    c.lineTo(m.x + m.w - 40, m.y + m.h - 96); c.stroke();
    c.fillStyle = 'rgba(255,255,255,0.30)'; c.font = '600 12px Arial';
    c.fillText('V · look down for controls', cx, m.y + m.h - 56);
  } else {
    // TRAAVIIS controls, on the screen
    const scr = st.screens || [];
    const acts = st.actions || [];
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
    c.textAlign = 'left';
    c.fillStyle = P.accent; c.font = '700 22px Arial';
    c.fillText('TRAAVIIS CONTROLS  ·  ' + String(st.lane || '—').toUpperCase()
      + '  ·  STAGE ' + String(st.stage || '—').toUpperCase(), m.x + 28, m.y + 44);
    if (!acts.length) {
      c.fillStyle = 'rgba(255,255,255,0.4)'; c.font = '600 22px Arial';
      c.fillText('no controls available — the console is not reachable',
                 m.x + 28, m.y + 110);
    }
    if (st.firing || st.result) {
      c.textAlign = 'right';
      c.fillStyle = st.firing ? P.accent
                  : /refused|failed/.test(st.result || '') ? P.warn : '#7be3a0';
      c.font = '700 18px Arial';
      c.fillText(st.firing ? 'SENDING · ' + st.firing : st.result,
                 m.x + m.w - 28, m.y + 44);
    }
    const rows = scr.concat(acts);
    const rowH = Math.max(44, Math.min(72, (m.h - 92) / Math.max(1, rows.length)));
    rows.slice(0, 9).forEach((a, k) => {
      const isScreen = k < scr.length;
      const ry = m.y + 70 + k * rowH;
      if (ry + rowH > m.y + m.h - 8) return;
      const on = k === (st.sel || 0);
      c.fillStyle = on ? 'rgba(242,193,78,0.18)'
                : isScreen ? 'rgba(45,226,230,0.07)' : 'rgba(255,255,255,0.045)';
      rr(c, m.x + 22, ry, m.w - 44, rowH - 10, 8); c.fill();
      if (on) { c.strokeStyle = P.accent; c.lineWidth = 2; c.stroke(); }
      c.fillStyle = on ? '#fff' : 'rgba(255,255,255,0.85)';
      c.font = '700 26px Arial'; c.textAlign = 'left';
      c.fillText((isScreen ? '\u25B6  ' : '') + (a.label || a.id || '(action)'),
                 m.x + 42, ry + rowH * 0.52);
      c.fillStyle = 'rgba(255,255,255,0.45)'; c.font = '600 17px Arial';
      c.textAlign = 'right';
      c.fillText(a.why || '', m.x + m.w - 42, ry + rowH * 0.52);
      if (on) {
        c.fillStyle = P.accent; c.font = '700 15px Arial'; c.textAlign = 'left';
        c.fillText(isScreen ? 'ENTER · put on screen' : 'ENTER · run',
                   m.x + 42, ry + rowH * 0.52 + 20);
      }
    });
  }
  c.restore();
}

let frameI = 0;

// The monitor's rect in real screen pixels, using the same transform drawDash
// applies. The iframe is positioned with this, so the live page lands exactly
// inside the bezel instead of being eyeballed into place.
export function tvRect(look, nActions, W, H, tvOn) {
  const s = W / DW;
  const ty = H - DH * s - (tvOn ? 0 : look * (H * 0.17));
  const m = monRect(look, nActions, tvOn);
  return { x: m.x * s, y: ty + m.y * s, w: m.w * s, h: m.h * s };
}

export function drawDash(c, W, H, st) {
  const look = st.look || 0;
  frameI++;
  c.clearRect(0, 0, W, H);

  // Everything is drawn in the ORIGINAL 1920x1080 design space and mapped by
  // one transform, which is the only way the authored layout survives a
  // different window size. Looking down lifts the whole panel rather than
  // re-laying it out, so the instruments never move relative to each other.
  const s = W / DW;
  c.save();
  const lift = st.tv ? 0 : look * (H * 0.17);
  c.translate(0, H - DH * s - lift);
  c.scale(s, s);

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
  c.lineWidth = 3; c.strokeStyle = P.accent;
  c.globalAlpha = 0.5; c.stroke(); c.globalAlpha = 1;

  // BASS became EVIDENCE; DRIVE keeps its place and reads real speed.
  // Hovering a dial swells it. Both of these are clickable and neither looked
  // it -- a control that does something on click has to say so on approach.
  const hv = st.hover || {}, ht = st.hoverT || 0;
  const dialR = which => 122 * (1 + (hv.kind === 'gauge' && hv.name === which
                                     ? 0.09 * ht : 0));
  gauge(c, 176, 892, dialR('evidence'), st.evidence, 'EVIDENCE');
  gauge(c, 1744, 892, dialR('drive'), st.speedNorm, 'DRIVE');
  c.fillStyle = P.accent; c.font = '700 30px Arial'; c.textAlign = 'center';
  c.fillText((st.speed || 0).toFixed(1), 1744, 1004);
  c.fillStyle = 'rgba(255,255,255,0.5)'; c.font = '600 13px Arial';
  c.fillText('UNITS/SEC', 1744, 1024);

  tubeRack(c, st.gauges, st.tube,
           (st.hover || {}).kind === 'tube' ? st.hover.name : null, st.hoverT || 0);
  wheel(c, 1246, 1016, 192, st.roll || 0);
  drawMonitor(c, monRect(look, (st.actions || []).length, !!st.tv), st, frameI);

  // top-centre pill: the milepost where the year used to be.
  //
  // NOT WHILE A PAGE IS UP. At full lean the iframe starts a few pixels below
  // the pill's top edge, so all that survives is a sliver of its amber stroke
  // running across the middle of the screen -- a rounded rectangle with only
  // its lid showing. There is no flight to report while you are reading a web
  // page anyway; this is the same call as hiding the HUD panels and the voice
  // controls, which the same page already displaces.
  if (!st.tv) {
  const pillW = 520, pillH = 92, pillX = DW / 2 - pillW / 2, pillY = 40;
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
  c.fillText(look > 0.5 ? 'V · look up      ↑/↓ · select'
                        : 'V · look down into the cockpit', W * 0.5, H - 14);

  // Last, and inside the same design transform the instruments were drawn in,
  // so the plate grows out of the dial rather than appearing on top of it.
  if (st.morph) {
    const s2 = W / DW;
    c.save();
    c.translate(0, H - DH * s2 - (st.tv ? 0 : look * (H * 0.17)));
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
    const m = monRect(st.look || 0, (st.actions || []).length, !!st.tv);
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
  const lift = st.tv ? 0 : look * (H * 0.17);
  const ty = H - DH * s - lift;
  // back into design space
  const x = px / s, y = (py - ty) / s;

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

  // control rows, only while leaning in and only when no page is on the TV
  if (look > 0.35 && !st.tv) {
    const rows = (st.screens || []).concat(st.actions || []);
    const m = monRect(look, (st.actions || []).length, false);
    const rowH = Math.max(44, Math.min(72, (m.h - 92) / Math.max(1, rows.length)));
    for (let k = 0; k < Math.min(9, rows.length); k++) {
      const ry = m.y + 70 + k * rowH;
      if (ry + rowH > m.y + m.h) break;
      if (x >= m.x + 22 && x <= m.x + m.w - 22 && y >= ry && y <= ry + rowH - 10)
        return { kind: 'row', index: k };
    }
  }

  // The two round gauges. EVIDENCE was drawn at 176,892 r122 and had no hit
  // region at all -- the most loaded number on the dash and nothing happened
  // when you clicked it. DRIVE is the same instrument for speed and backlog.
  for (const [gx, gy, kind] of [[176, 892, 'evidence'], [1744, 892, 'drive']]) {
    if (Math.hypot(x - gx, y - gy) <= 132) return { kind: 'gauge', name: kind };
  }

  // THE MONITOR ITSELF, while you are leaning in and no page is loaded. This is
  // the screen, not the frame around it: the rows sit on it and are tested
  // first above, so anything else on the glass opens the screen.
  if (look > 0.35 && !st.tv) {
    const m = monRect(look, (st.actions || []).length, false);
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
