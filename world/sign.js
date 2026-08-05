// Sign painting, shared by the renderer and by the encoder-legibility test.
//
// This lives in its own module for one reason: a legibility test that draws its
// own copy of a sign is testing the copy. When the road changes its type and the
// test does not, the test keeps passing and stops meaning anything.
//
// Typography obeys spec §6.3, which exists because H.264's 4:2:0 chroma
// subsampling stores colour at a QUARTER of luma resolution:
//
//   - contrast in LUMA, not chroma (white on near-black, never red-on-green)
//   - thick strokes; Arial Black, not a high-stroke-contrast face
//   - flat plates behind text; no gradients, dither or grain to eat bitrate
//   - no thin glyph outlines -- a 1px stroke is a chroma-boundary generator
//
// Billboards approach the camera continuously, so every frame is a new scale,
// the encoder cannot reuse blocks, and the rate controller spends bits on motion
// rather than on the sign. That is why this is measured rather than assumed.

export const KIND_COLOR = {
  change: '#2DE2E6', board: '#2DE2E6', direction: '#ffb84d', goal: '#ffb84d',
  ruling: '#FF5DA2', report: '#FF5DA2', consult: '#ffb84d',
  config: '#8f8fa0', note: '#8f8fa0', state: '#8f8fa0', quiet: '#5a5a68',
};

export const SIGN_W = 1024, SIGN_H = 600;

// A milepost with no record. Rendered as the number alone -- distance travelled
// is a fact, and it is the only thing that can be said honestly here.
function paintEmpty(g, m) {
  g.strokeStyle = '#23263a'; g.lineWidth = 14;
  g.strokeRect(20, 20, SIGN_W - 40, SIGN_H - 40);
  g.fillStyle = '#3a3d52'; g.textAlign = 'center';
  g.font = '900 120px "Arial Black",Arial';
  g.fillText(m.toLocaleString(), SIGN_W / 2, SIGN_H / 2 + 40);
}

export function paintSign(g, m, row) {
  g.clearRect(0, 0, SIGN_W, SIGN_H);
  g.fillStyle = '#0b0d16'; g.fillRect(0, 0, SIGN_W, SIGN_H);

  if (!row) { paintEmpty(g, m); return; }

  const accent = KIND_COLOR[row.kind] || '#8f8fa0';
  g.strokeStyle = accent; g.lineWidth = 16;
  g.strokeRect(20, 20, SIGN_W - 40, SIGN_H - 40);

  // The kicker is the ONLY coloured text. It is large and short, so losing
  // chroma resolution costs little; the body text that must survive is white.
  g.textAlign = 'center';
  g.fillStyle = accent; g.font = '700 44px Arial';
  g.fillText(String(row.kind || '').toUpperCase(), SIGN_W / 2, 108);

  g.fillStyle = '#ffffff';
  g.font = '900 84px "Arial Black",Arial';
  const words = String(row.headline || '').split(' ');
  const lines = []; let line = '';
  for (const w of words) {
    const t = line ? line + ' ' + w : w;
    if (g.measureText(t).width > SIGN_W - 130 && line) { lines.push(line); line = w; }
    else line = t;
  }
  if (line) lines.push(line);
  const shown = lines.slice(0, 3);
  let y = 250 - (shown.length - 1) * 46;
  for (const ln of shown) { g.fillText(ln, SIGN_W / 2, y); y += 96; }

  g.fillStyle = '#8f8fa0'; g.font = '700 38px Arial';
  g.fillText('MILE ' + m.toLocaleString()
    + (row.rung ? '   ·   ' + row.rung : ''), SIGN_W / 2, SIGN_H - 58);
}

// --- advertisement signs ----------------------------------------------------
// Spec §7: the lane's `direction` is eight hand-authored fields that are
// literally its pitch for its own existence. They are the billboard ad copy,
// and they are the answer to "why does every sign say unrecorded" -- a quiet
// milepost has nothing to REPORT, but the lane always has something to SAY.
//
// Which field a sign shows is a pure function of its own milepost, so it stays
// static while on screen exactly as a journal sign does (invariant 2).
export const AD_FIELDS = [
  ['thesis', 'THE BET'],
  ['for', 'THIS LANE IS FOR'],
  ['bar', 'THE BAR IT MUST CLEAR'],
  ['unknown', 'WHAT IT DOES NOT KNOW'],
  ['claim', 'THE CLAIM'],
  ['not_for', 'NOT FOR'],
  ['represents', 'REPRESENTS'],
  ['after_bar', 'AFTER THE BAR'],
];

export function paintAd(g, m, lane, direction) {
  g.clearRect(0, 0, SIGN_W, SIGN_H);
  g.fillStyle = '#0d0a06'; g.fillRect(0, 0, SIGN_W, SIGN_H);

  // pick the field from the milepost, skipping ones this lane left empty
  const have = AD_FIELDS.filter(([k]) => (direction || {})[k]);
  if (!have.length) return false;
  const [key, kicker] = have[Math.abs(m) % have.length];
  const body = String(direction[key]);

  g.strokeStyle = '#F2C14E'; g.lineWidth = 16;
  g.strokeRect(20, 20, SIGN_W - 40, SIGN_H - 40);

  g.textAlign = 'center';
  g.fillStyle = '#F2C14E'; g.font = '700 40px Arial';
  g.fillText(kicker, SIGN_W / 2, 92);

  g.fillStyle = '#ffffff';
  let size = 62;
  let lines = [];
  // shrink until it fits four lines -- an ad that is clipped mid-sentence is
  // worse than one set a size smaller
  for (; size >= 34; size -= 4) {
    g.font = '900 ' + size + 'px "Arial Black",Arial';
    lines = [];
    let line = '';
    for (const w of body.split(' ')) {
      const t = line ? line + ' ' + w : w;
      if (g.measureText(t).width > SIGN_W - 130 && line) { lines.push(line); line = w; }
      else line = t;
    }
    if (line) lines.push(line);
    if (lines.length <= 4) break;
  }
  lines = lines.slice(0, 4);
  let y = 190 - (lines.length - 1) * (size * 0.18);
  for (const ln of lines) { g.fillText(ln, SIGN_W / 2, y); y += size * 1.18; }

  g.fillStyle = '#C8862A'; g.font = '700 34px Arial';
  g.fillText(String(lane || '').toUpperCase() + '   ·   MILE ' + m.toLocaleString(),
             SIGN_W / 2, SIGN_H - 54);
  return true;
}
