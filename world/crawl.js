// The crawl — narration laid ON the road, receding into the distance.
//
// A plane lying flat along the corridor, textured with the spoken lines, moving
// away from the ship. Perspective does the rest: text at the near edge is large
// and legible, and it shrinks toward the vanishing point exactly like the
// Star Wars opening. It rides the SAME `drive` odometer as the road, so the
// crawl and the tarmac move as one surface rather than sliding against it.

import * as THREE from './assets/three.module.js';

const TEX_W = 1024, TEX_H = 4096;   // tall: this is a long strip of text
const PLANE_W = 150, PLANE_L = 1900;

export function makeCrawl(scene) {
  const cvs = document.createElement('canvas');
  cvs.width = TEX_W; cvs.height = TEX_H;
  const ctx = cvs.getContext('2d');
  const tex = new THREE.CanvasTexture(cvs);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.ClampToEdgeWrapping;
  tex.wrapT = THREE.RepeatWrapping;

  const mesh = new THREE.Mesh(
    new THREE.PlaneGeometry(PLANE_W, PLANE_L, 1, 64),
    new THREE.MeshBasicMaterial({
      map: tex, transparent: true, depthWrite: false,
      side: THREE.DoubleSide, fog: true }));
  mesh.rotation.x = -Math.PI / 2;      // lie flat on the deck
  mesh.position.y = 1.2;               // just above the tarmac
  scene.add(mesh);

  let painted = '';

  function repaint(lines) {
    const key = lines.join('|');
    if (key === painted) return;
    painted = key;
    ctx.clearRect(0, 0, TEX_W, TEX_H);

    // Text runs from the BOTTOM of the texture (nearest the ship) upward, so
    // the newest line is the one closest and largest.
    let y = TEX_H - 120;
    ctx.textAlign = 'center';
    for (const raw of lines) {
      const size = 46;
      ctx.font = '900 ' + size + 'px "Arial Black",Arial';
      const words = String(raw).split(' ');
      const wrapped = []; let line = '';
      for (const w of words) {
        const t = line ? line + ' ' + w : w;
        if (ctx.measureText(t).width > TEX_W - 90 && line) { wrapped.push(line); line = w; }
        else line = t;
      }
      if (line) wrapped.push(line);
      for (const ln of wrapped.reverse()) {
        // Plain white on the road itself -- no plate, no colour. The plate was
        // there for H.264 luma contrast, but the deck is already dark and flat,
        // so the text has its contrast without a box drawn around every line.
        ctx.fillStyle = '#ffffff';
        ctx.fillText(ln, TEX_W / 2, y);
        y -= size * 1.30;
      }
      y -= 46;                          // gap between utterances
      if (y < 80) break;
    }
    tex.needsUpdate = true;
  }

  function update(drive, corridorX, corridorY) {
    // scroll the texture with the odometer so the crawl travels with the road
    // Opposite to the centreline dashes: the dashes come toward the ship,
    // the crawl recedes away from it. The sign was flipped, so the text ran
    // against the road instead of up it.
    tex.offset.y = -(drive / PLANE_L) % 1;
    const NEAR = 90;                        // just ahead of the ship
    const d = PLANE_L * 0.5 + NEAR;
    mesh.position.z = -d + 60;
    mesh.position.x = corridorX(d);
    mesh.position.y = corridorY(d) + 1.2;
  }

  return { repaint, update, mesh };
}
