// The yoke as a MESH, on its own WebGL canvas above the dashboard.
//
// Why a second context rather than the main scene: the dash is a 2D canvas
// painted OVER the 3D world (#gl at z1, #dashcv at z6), so a mesh added to the
// road's scene would be hidden behind the dashboard it is supposed to be part
// of. A small transparent canvas pinned to the wheel's own rect is the same
// trick #dialcv already uses to get two dials above the mirror glass, and it
// keeps this scene's camera, lights and clear colour out of the road's.
//
// Why not a modelled asset: nothing on this machine can produce one -- no
// Blender, no OpenSCAD, no glTF tooling -- and importing someone else's yoke
// would put a licence on a dashboard that is heading for a broadcast. Built
// from the profile dash.js already authored instead, so the shape is one
// definition and stays parametric at any window size.
import * as THREE from './assets/three.module.js';
import { RIM_HALF, saucer } from './dash.js';

// The rim's cross-section: a rounded bar, wide across the face and shallower
// through it, which is what a hand wraps around. ExtrudeGeometry sweeps a 2D
// shape along a path, so this is drawn in the plane PERPENDICULAR to the rim
// and carried round it.
function gripSection(w, h) {
  const s = new THREE.Shape();
  const r = Math.min(w, h) * 0.48;
  s.moveTo(-w / 2 + r, -h / 2);
  s.lineTo(w / 2 - r, -h / 2);
  s.quadraticCurveTo(w / 2, -h / 2, w / 2, -h / 2 + r);
  s.lineTo(w / 2, h / 2 - r);
  s.quadraticCurveTo(w / 2, h / 2, w / 2 - r, h / 2);
  s.lineTo(-w / 2 + r, h / 2);
  s.quadraticCurveTo(-w / 2, h / 2, -w / 2, h / 2 - r);
  s.lineTo(-w / 2, -h / 2 + r);
  s.quadraticCurveTo(-w / 2, -h / 2, -w / 2 + r, -h / 2);
  return s;
}

// The rim centreline, lifted out of dash.js's 2D profile into 3D. Same points,
// same mirror, so the mesh and the fallback are the same object -- and the tips
// are pulled slightly toward the pilot, which is what the reference does and
// what stops the grips reading as a flat ring seen at an angle.
function rimCurve() {
  const half = RIM_HALF.map(([x, y]) => [x, y]);
  const full = half.concat(half.slice(0, -1).reverse().map(([x, y]) => [-x, y]));
  return new THREE.CatmullRomCurve3(
    full.map(([x, y]) => new THREE.Vector3(x, -y, 0.10 * (1 - Math.abs(y)))),
    false, 'catmullrom', 0.5);
}

export function makeYoke(canvas, palette) {
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
  } catch (e) { return null; }
  if (!renderer || !renderer.getContext()) return null;
  renderer.setClearColor(0x000000, 0);

  const scene = new THREE.Scene();
  // Framed so the yoke fills the square the dash reserves for it. A narrow
  // field: this is an object an arm's length away on a console, and a wide one
  // gives it the splay of something being held up to the lens.
  // ON AXIS, and framed from the mesh's actual extent rather than by eye. The
  // yoke reaches +-1.11 units (`stats().box`) and the first camera framed
  // +-1.05, so both grips were sliced down their outer edge -- and because the
  // canvas is exactly the square the dash reserves, it read as the DASH
  // trimming them rather than as the camera. HALF is that extent plus room for
  // a tip to swing through at full roll.
  //
  // The look-down comes from the yoke's own resting rotation below, not from
  // lifting the camera: an off-axis camera makes the visible width depend on
  // the tilt, and then framing has to be re-derived every time the pose moves.
  const HALF = 1.17;
  const camera = new THREE.PerspectiveCamera(26, 1, 0.1, 40);
  camera.position.set(0, 0, HALF / Math.tan(26 / 2 * Math.PI / 180));
  camera.lookAt(0, 0, 0);

  const yoke = new THREE.Group();
  scene.add(yoke);

  // MOSTLY DIFFUSE, and that is not a style choice. A metal in a
  // MeshStandardMaterial is lit by what it REFLECTS, so with no environment map
  // in the scene a high metalness renders very nearly black -- which is exactly
  // what the first attempt did: the mesh was there, correctly placed, and
  // invisible. There is no env map here on purpose (one more texture to ship,
  // for an object 200px across), so the material has to earn its shading from
  // the lights instead.
  const body = new THREE.MeshStandardMaterial({
    color: 0x1c2233, metalness: 0.22, roughness: 0.55,
  });
  const trim = new THREE.MeshStandardMaterial({
    color: palette.rim, metalness: 0.25, roughness: 0.35,
    emissive: palette.rim, emissiveIntensity: 0.35,
  });

  // ---- the rim, swept along the profile
  const rim = new THREE.Mesh(
    new THREE.ExtrudeGeometry(gripSection(0.2, 0.26), {
      // 64, not 120. The rim was 15k triangles at 120 and cost 11.7ms a frame
      // (p50 27 -> 39 on the same scene); halving the steps is invisible on a
      // curve this smooth at 200px across, and it is the only place in this
      // scene where the count is large enough to matter.
      extrudePath: rimCurve(), steps: 64, bevelEnabled: false,
    }), body);
  yoke.add(rim);

  // ---- the spokes: the crossbar into each grip, and one down to the rim
  // RUN INTO THE RIM, not up to it. The rim's centreline is at |x| 0.97 across
  // the middle and y -0.78 at the bottom; a spoke stopping at its own length
  // leaves a seam of background between the two and the yoke reads as parts
  // laid next to each other. Each one is pushed past the centreline so it
  // finishes INSIDE the tube, where the join is hidden by the rim itself --
  // which is also how it is actually made.
  const bar = new THREE.Mesh(
    new THREE.ExtrudeGeometry(gripSection(0.17, 0.15),
      { depth: 2.06, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02,
        bevelSegments: 2 }), body);
  bar.rotation.y = Math.PI / 2; bar.position.set(-1.03, 0, 0);
  yoke.add(bar);
  const stem = new THREE.Mesh(
    new THREE.ExtrudeGeometry(gripSection(0.2, 0.14),
      { depth: 0.9, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02,
        bevelSegments: 2 }), body);
  stem.rotation.x = Math.PI / 2; stem.position.set(0, 0.04, 0);
  yoke.add(stem);

  // ---- the boss, and the horn painted on its face
  const boss = new THREE.Mesh(
    new THREE.CylinderGeometry(0.36, 0.4, 0.2, 40), body);
  boss.rotation.x = Math.PI / 2; boss.position.z = 0.06;
  yoke.add(boss);
  const ring = new THREE.Mesh(
    new THREE.TorusGeometry(0.365, 0.016, 10, 44), trim);
  ring.position.z = 0.16;
  yoke.add(ring);

  // THE HORN IS THE SAME `saucer()`, drawn once into an offscreen canvas and
  // used as a texture. Re-drawing that ship in geometry here would be a second
  // copy of the one function that is deliberately shared with the ship on
  // c-u-l8er.link/ravio -- and the two would drift the first time either moved.
  const face = document.createElement('canvas');
  face.width = face.height = 256;
  const fc = face.getContext('2d');
  fc.translate(128, 132);
  saucer(fc, 1.15);
  // TAGGED sRGB, or it comes out washed out. The renderer's output is sRGB, so
  // a texture that does not say what space it is in is taken as linear and
  // converted a second time -- which lifts every dark value and drains the
  // colour. It reads exactly like a faded decal, which is what it was.
  const tex = new THREE.CanvasTexture(face);
  if ('colorSpace' in tex) tex.colorSpace = THREE.SRGBColorSpace;
  else if ('encoding' in tex) tex.encoding = THREE.sRGBEncoding;
  tex.anisotropy = 4;
  const horn = new THREE.Mesh(
    new THREE.CircleGeometry(0.34, 40),
    new THREE.MeshBasicMaterial({ map: tex, transparent: true }));
  horn.position.z = 0.165;
  yoke.add(horn);

  // ---- light. One key from up and to the left so the top faces catch it (the
  // same direction the flat version shaded its walls from), a dim fill so the
  // underside is not a silhouette, and a warm bounce off the amber console.
  // Weighted toward the COOL sky term, with the warm key kept down. The first
  // pass ran a 2.1 key at 0xffe6bd and the yoke came out pale and tan -- a prop
  // lit for a different room, sitting in a cockpit whose every other surface is
  // dark navy under amber. The console has to look like it is in the console.
  scene.add(new THREE.HemisphereLight(0x4a5878, 0x05060b, 0.95));
  const key = new THREE.DirectionalLight(0xffe6bd, 1.35);
  key.position.set(-2.4, 3.2, 2.6);
  scene.add(key);
  // The dash's own amber, thrown up from below -- the light this thing would
  // actually be sitting in.
  const bounce = new THREE.PointLight(palette.rim, 9, 9, 2);
  bounce.position.set(0.6, -1.5, 1.4);
  scene.add(bounce);

  let lastW = 0, lastH = 0;
  return {
    // `roll` turns the face in its own plane; `pitch` tilts the column. The
    // resting lean is the same idea as the flat version's REST -- you are above
    // this thing, looking down -- but here it is the object that leans and the
    // light that finds the top faces, rather than a projection standing in.
    render(roll, pitch, w, h) {
      if (w !== lastW || h !== lastH) {
        lastW = w; lastH = h;
        // Capped at 1.5 where the road takes 2: this is one small matte object
        // with no text on it, and the pixels are the expensive part of putting
        // a second context on the page.
        renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
        renderer.setSize(w, h, false);
        camera.aspect = w / h; camera.updateProjectionMatrix();
      }
      yoke.rotation.z = roll;
      yoke.rotation.x = -0.34 + pitch;
      renderer.render(scene, camera);
    },
    // REPAINT, don't rebuild. A theme change is a change of colour, and tearing
    // this scene down to make one would drop the WebGL context -- which on this
    // page is the expensive part (measured: the context, not the 15k triangles).
    // The horn is redrawn because `saucer()` reads the same palette every other
    // surface does, and a ship that stayed amber on a cool console would be the
    // one part of the cockpit that did not hear about the theme.
    retint(palette) {
      trim.color.set(palette.rim);
      trim.emissive.set(palette.rim);
      bounce.color.set(palette.rim);
      fc.setTransform(1, 0, 0, 1, 0, 0);
      fc.clearRect(0, 0, face.width, face.height);
      fc.translate(128, 132);
      saucer(fc, 1.15);
      tex.needsUpdate = true;
    },
    // A mesh on its own context cannot be asked what it is showing by looking
    // at the DOM, and a screenshot of it is a black square whether it is empty
    // or merely unlit. So it reports.
    stats() {
      const box = new THREE.Box3().setFromObject(yoke);
      return {
        calls: renderer.info.render.calls,
        tris: renderer.info.render.triangles,
        parts: yoke.children.length,
        box: [box.min.toArray().map(n => +n.toFixed(2)),
              box.max.toArray().map(n => +n.toFixed(2))],
        size: [renderer.domElement.width, renderer.domElement.height],
        cam: camera.position.toArray().map(n => +n.toFixed(2)),
      };
    },
    dispose() { renderer.dispose(); },
  };
}
