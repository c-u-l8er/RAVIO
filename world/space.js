// Procedural deep space — stars, planets, a horizon marker. No photograph.
//
// WHY THIS REPLACED backdrop.jpg. The encoder tests (§6.3) showed the sign
// typography survives H.264 comfortably, but every one of those runs used a
// FLAT background. The real scene had a 2.9 MB photographic starfield behind
// the signs, and a photographic starfield is high-frequency noise across the
// entire frame -- the single worst thing to put behind text in a bitrate-
// limited encode, because the rate controller spends its bits on the noise and
// starves the type.
//
// Procedural stars are the opposite: small bright points on near-black. Most of
// the frame is FLAT, which costs almost nothing, and the points are stable in
// world space so the encoder can track them. It also happens to look like space
// rather than like a JPEG of space.

import * as THREE from './assets/three.module.js';

// Star layers at different depths. The near layer parallaxes visibly as the
// ship moves; the far layer is effectively fixed, which is what sells distance.
const LAYERS = [
  { n: 1400, r: 2600, size: 5.0, color: 0xffffff, drift: 0.10 },
  { n: 1100, r: 5200, size: 4.0, color: 0xcfd6ff, drift: 0.04 },
  { n: 900, r: 9000, size: 3.2, color: 0xfff0d0, drift: 0.012 },
];

// A deterministic PRNG so the sky is the SAME sky every run. A star field that
// reshuffles on restart makes a soft restart (§6.5) visible in the output,
// which is exactly what a soft restart is supposed to avoid.
function mulberry(seed) {
  return function () {
    seed |= 0; seed = seed + 0x6D2B79F5 | 0;
    let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}

export function makeStars(scene) {
  const layers = [];
  let seed = 0x5A17;
  for (const L of LAYERS) {
    const rnd = mulberry(seed++);
    const pos = new Float32Array(L.n * 3);
    const alpha = new Float32Array(L.n);
    for (let i = 0; i < L.n; i++) {
      // Uniform on a sphere shell, then squashed slightly so the field reads
      // as a galactic plane rather than a perfect ball.
      const u = rnd() * 2 - 1, th = rnd() * Math.PI * 2;
      const s = Math.sqrt(1 - u * u);
      const rr = L.r * (0.72 + 0.28 * rnd());
      pos[i * 3] = rr * s * Math.cos(th);
      pos[i * 3 + 1] = rr * u * 0.55;
      pos[i * 3 + 2] = rr * s * Math.sin(th);
      alpha[i] = 0.35 + 0.65 * rnd();
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    g.setAttribute('alpha', new THREE.BufferAttribute(alpha, 1));
    const m = new THREE.PointsMaterial({
      color: L.color, size: L.size, sizeAttenuation: false,
      transparent: true, opacity: 0.9, depthWrite: false,
      fog: false,
    });
    const pts = new THREE.Points(g, m);
    pts.frustumCulled = false;
    scene.add(pts);
    layers.push({ pts, drift: L.drift, spin: L.drift * 0.0009 });
  }
  return layers;
}

// --- warp field ------------------------------------------------------------
// The star SHELLS above are fixed scenery -- they parallax but never streak,
// because a star 9000 units away does not visibly move in a few seconds and
// faking it would be the same lie as an idle sway.
//
// The warp streaks are a separate, nearer field of particles the ship is
// actually passing. They are LineSegments whose length is driven by speed, so
// at idle they are specks and under boost they stretch into the classic warp
// tunnel. The length IS the speedometer -- which keeps §1 honest: the streaks
// lengthen because the ship is genuinely moving faster, and speed itself is a
// readout of the backlog.
const WARP_N = 1100;
// The tube is a HOLLOW SHELL that clears the signs entirely.
//
// It used to run 114..520 while the sign panels occupy |x| 264..396, so streaks
// were genuinely flying between the camera and the sign faces -- depth-correct,
// and wrong: the field threaded straight through the panels and read as stars
// in front of the text. The shell now starts OUTSIDE the sign band, so streaks
// sweep past the cockpit on the outside and the corridor stays clean.
const WARP_R_IN = 620;       // > sign outer edge (SIDE_X 330 + PANEL_W/2)
const WARP_R_OUT = 1750;
const WARP_Z = 3400;         // depth it recycles over

export function makeWarp(scene) {
  const pos = new Float32Array(WARP_N * 2 * 3);   // 2 endpoints per segment
  const seed = { s: 0x1234 };
  const rnd = () => {
    seed.s = (seed.s * 1103515245 + 12345) & 0x7fffffff;
    return seed.s / 0x7fffffff;
  };
  const base = [];
  for (let i = 0; i < WARP_N; i++) {
    // Hollow tube: keep a clear core so streaks never wash out the signs.
    const th = rnd() * Math.PI * 2;
    const rr = WARP_R_IN + (WARP_R_OUT - WARP_R_IN) * Math.sqrt(rnd());
    base.push({ x: Math.cos(th) * rr, y: Math.sin(th) * rr * 0.55,
                z: -rnd() * WARP_Z });
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const m = new THREE.LineBasicMaterial({
    color: 0xbfe6ff, transparent: true, opacity: 0.55, fog: false });
  const lines = new THREE.LineSegments(g, m);
  lines.frustumCulled = false;
  scene.add(lines);

  return function update(drive, speed, shipX, shipY) {
    const arr = g.attributes.position.array;
    // Streak length: a short dash at rest, a long trail under boost.
    // Strongly non-linear: at cruise these are specks, under boost they are
    // long trails. The jump has to be UNMISSABLE or the boost reads as a
    // number changing rather than as the ship moving.
    const len = 6 + speed * 26;
    for (let i = 0; i < WARP_N; i++) {
      const b = base[i];
      let z = ((b.z + drive) % WARP_Z);
      if (z > 0) z -= WARP_Z;              // keep it ahead of the camera
      const o = i * 6;
      const x = b.x - shipX * 0.15, y = b.y - shipY * 0.15;
      arr[o] = x; arr[o + 1] = y; arr[o + 2] = z;
      arr[o + 3] = x; arr[o + 4] = y; arr[o + 5] = z + len;
    }
    g.attributes.position.needsUpdate = true;
    m.opacity = 0.10 + Math.min(0.55, speed * 0.045);
  };
}

// Planets: smooth spheres, flat-shaded with a single directional key. Smooth
// gradients over a small area encode cheaply, unlike full-frame noise. Placed
// deliberately off the flight path so they never sit behind a sign.
const PLANETS = [
  { r: 520, at: [-3400, 900, -7600], c: 0xffb84d, rim: 0xff7a3d, ring: false },
  { r: 300, at: [3100, 1500, -9000], c: 0x2DE2E6, rim: 0x1b6fa8, ring: true },
  { r: 180, at: [1800, -700, -5200], c: 0xFF5DA2, rim: 0x7a2350, ring: false },
];

export function makePlanets(scene) {
  const out = [];
  for (const P of PLANETS) {
    const g = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.SphereGeometry(P.r, 48, 32),
      new THREE.MeshLambertMaterial({ color: P.c, fog: false }));
    g.add(body);
    // A thin rim shell reads as atmosphere and costs one extra draw.
    const rim = new THREE.Mesh(
      new THREE.SphereGeometry(P.r * 1.03, 32, 20),
      new THREE.MeshBasicMaterial({
        color: P.rim, transparent: true, opacity: 0.22,
        side: THREE.BackSide, fog: false }));
    g.add(rim);
    if (P.ring) {
      const ring = new THREE.Mesh(
        new THREE.RingGeometry(P.r * 1.5, P.r * 2.3, 96),
        new THREE.MeshBasicMaterial({
          color: 0x9fb8ff, transparent: true, opacity: 0.30,
          side: THREE.DoubleSide, fog: false }));
      ring.rotation.x = -Math.PI / 2.3;
      ring.rotation.z = 0.4;
      g.add(ring);
    }
    g.position.set(P.at[0], P.at[1], P.at[2]);
    scene.add(g);
    out.push({ group: g, spin: 0.004 + P.r * 1e-5 });
  }
  const key = new THREE.DirectionalLight(0xfff2d8, 2.1);
  key.position.set(-1, 0.55, 0.4);
  scene.add(key);
  scene.add(new THREE.AmbientLight(0x2a3050, 1.0));
  return out;
}
