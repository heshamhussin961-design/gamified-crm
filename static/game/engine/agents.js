// ═══════════════════════════════════════════════════════════════
//  AGENTS — ambient city life: pedestrians (instanced) + traffic
//  cars (GLB), both wandering the RoadGraph node network. Pure
//  decoration: cheap, quality-scaled, no physics/collisions.
// ═══════════════════════════════════════════════════════════════
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { loadMany } from './assets.js?v=2.2.0';

const CAR_PATHS = ['vehicles/car1.glb', 'vehicles/car2.glb', 'vehicles/car3.glb'];
// Brighter, more varied clothing tones so pedestrians read as people, not dark shadows.
const NPC_COLORS = [0x5b8def, 0xef6f6f, 0x4fcf8a, 0xf2c14e, 0xb07ce8, 0xff9abf, 0x42c7d6, 0xf0855a, 0xe8e0d0, 0x7c9cff];
// Car paint palette — so cloned traffic doesn't look like one repeated model.
export const CAR_COLORS = [
  0xe63946, 0x457b9d, 0x2a9d8f, 0xf4a261, 0xe9c46a, 0x264653,
  0xf1faee, 0x1d3557, 0xee6c4d, 0x3d5a80, 0x9b5de5, 0x222831,
];

// Repaint a cloned vehicle GLB body without touching glass/tyres/lights.
// Clones each material (so instances stay independent) and only recolours the
// "paint" — mid-luminance, fairly saturated surfaces — leaving very dark
// (tyres/glass) and very bright (lights) parts alone.
export function tintVehicle(obj, hex) {
  const target = new THREE.Color(hex);
  obj.traverse(o => {
    if (!o.isMesh || !o.material) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    o.material = mats.map(m => {
      const mm = m.clone();
      const name = (m.name || '').toLowerCase();
      const c = mm.color;
      const lum = c ? (c.r * 0.299 + c.g * 0.587 + c.b * 0.114) : 0;
      const isPaint = /body|paint|main|carpaint|colour|color/.test(name)
        || (lum > 0.12 && lum < 0.92);
      if (isPaint && c) mm.color.copy(target);
      return mm;
    });
    o.material.length === 1 && (o.material = o.material[0]);
  });
}

export async function buildAgents(scene, graph, { quality } = {}) {
  const q = quality || {};
  const cell = graph.cell;

  // ── Build node adjacency from the road graph ──────────────
  const key = (r, c) => r + ',' + c;
  const idxOf = {};
  graph.nodes.forEach((n, i) => { idxOf[key(n.r, n.c)] = i; });
  const adj = graph.nodes.map(() => []);
  graph.edges.forEach(e => {
    const a = idxOf[key(e.a.r, e.a.c)], b = idxOf[key(e.b.r, e.b.c)];
    if (a != null && b != null) { adj[a].push(b); adj[b].push(a); }
  });
  const nodeW = graph.nodes.map(n => new THREE.Vector3(n.x, 0, n.z));
  const usable = graph.nodes.map((_, i) => i).filter(i => adj[i].length > 0);
  // intersections (3+ ways) carry traffic lights — cars must yield here on red
  const isIntersection = adj.map(a => a.length >= 3);

  function spawn(speedMin, speedMax, lane) {
    if (!usable.length) return null;
    const from = usable[(Math.random() * usable.length) | 0];
    const to = adj[from][(Math.random() * adj[from].length) | 0];
    return { from, to, t: Math.random(), speed: speedMin + Math.random() * (speedMax - speedMin), lane };
  }
  // advance an agent along its current segment; returns {x,z,heading}
  function step(a, dt) {
    let P = nodeW[a.from], Q = nodeW[a.to];
    let segLen = P.distanceTo(Q) || 1;
    a.t += (a.speed * dt) / segLen;
    let guard = 0;
    while (a.t >= 1 && guard++ < 4) {
      a.t -= 1;
      const cur = a.to;
      let opts = adj[cur].filter(n => n !== a.from);
      if (!opts.length) opts = adj[cur];
      a.from = cur;
      a.to = opts[(Math.random() * opts.length) | 0];
      P = nodeW[a.from]; Q = nodeW[a.to];
      segLen = P.distanceTo(Q) || 1;
    }
    const x = P.x + (Q.x - P.x) * a.t;
    const z = P.z + (Q.z - P.z) * a.t;
    let dx = Q.x - P.x, dz = Q.z - P.z;
    const L = Math.hypot(dx, dz) || 1; dx /= L; dz /= L;
    // offset to the right-hand curb / lane
    const ox = dz * a.lane, oz = -dx * a.lane;
    return { x: x + ox, z: z + oz, heading: Math.atan2(dx, dz) };
  }

  // ── Pedestrians (single instanced low-poly figure) ────────
  const nped = q.npcCount || 0;
  let peds = null;
  const pedState = [];
  if (nped > 0 && usable.length) {
    const body = new THREE.CapsuleGeometry(0.22, 0.6, 4, 8); body.translate(0, 0.7, 0);
    const head = new THREE.SphereGeometry(0.17, 10, 10); head.translate(0, 1.22, 0);
    const geo = mergeGeometries([body, head], false);
    const mat = new THREE.MeshStandardMaterial({ roughness: 0.6, metalness: 0.0 });
    peds = new THREE.InstancedMesh(geo, mat, nped);
    peds.castShadow = true;
    peds.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    const col = new THREE.Color();
    for (let i = 0; i < nped; i++) {
      pedState.push(spawn(1.1, 1.9, cell * 0.42));
      col.setHex(NPC_COLORS[i % NPC_COLORS.length]);
      peds.setColorAt(i, col);
    }
    if (peds.instanceColor) peds.instanceColor.needsUpdate = true;
    peds.frustumCulled = true;
    scene.add(peds);
  }

  // ── Traffic cars (cloned GLBs) ────────────────────────────
  const ncar = q.trafficCount || 0;
  const cars = [];
  if (ncar > 0 && usable.length) {
    const gltfs = await loadMany(CAR_PATHS);
    const avail = gltfs.filter(Boolean);
    if (avail.length) {
      for (let i = 0; i < ncar; i++) {
        const obj = avail[i % avail.length].scene.clone(true);
        obj.scale.setScalar(2.0);
        tintVehicle(obj, CAR_COLORS[(Math.random() * CAR_COLORS.length) | 0]);
        obj.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
        scene.add(obj);
        cars.push({ obj, st: spawn(6, 11, cell * 0.22), honkCd: 4 + Math.random() * 12 });
      }
    }
  }

  // ── Birds — instanced flock circling above the city ───────
  const nbird = q.birdCount || 0;
  let birds = null;
  const birdState = [];
  if (nbird > 0) {
    const bounds = graph.worldBounds ? graph.worldBounds() : { x: 180, z: 180 };
    // simple gliding-bird silhouette: a wide, thin diamond (octahedron)
    const bgeo = new THREE.OctahedronGeometry(0.5, 0);
    bgeo.scale(1.7, 0.18, 0.6);
    const bmat = new THREE.MeshStandardMaterial({ color: 0x2b3445, roughness: 0.9, metalness: 0.0 });
    birds = new THREE.InstancedMesh(bgeo, bmat, nbird);
    birds.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    birds.frustumCulled = true;
    for (let i = 0; i < nbird; i++) {
      birdState.push({
        cx: (Math.random() - 0.5) * bounds.x * 1.4,
        cz: (Math.random() - 0.5) * bounds.z * 1.4,
        radius: 14 + Math.random() * 40,
        angle: Math.random() * Math.PI * 2,
        angVel: (0.18 + Math.random() * 0.35) * (Math.random() < 0.5 ? 1 : -1),
        height: 26 + Math.random() * 34,
        flap: Math.random() * Math.PI * 2,
        flapSpeed: 8 + Math.random() * 6,
      });
    }
    scene.add(birds);
  }

  const dummy = new THREE.Object3D();

  return {
    pedestrians: peds,
    cars,
    birds,
    // wired up by main.js; returns occasional 'honk' events so audio can react
    update(dt, opts = {}) {
      const stopCars = !!opts.stopCars;
      const honks = [];
      if (peds) {
        const now = performance.now() * 0.006;
        for (let i = 0; i < nped; i++) {
          if (!pedState[i]) continue;
          const r = step(pedState[i], dt);
          const stride = Math.sin(now * 1.6 + i) * 0.06;          // bob up/down
          dummy.position.set(r.x, 0.16 + Math.abs(stride), r.z);
          dummy.rotation.set(Math.sin(now * 1.6 + i) * 0.07, r.heading, 0); // forward sway
          dummy.scale.set(1, 1 + stride * 0.4, 1);                 // tiny squash/stretch
          dummy.updateMatrix();
          peds.setMatrixAt(i, dummy.matrix);
        }
        peds.instanceMatrix.needsUpdate = true;
      }
      for (const c of cars) {
        if (!c.st) continue;
        const a = c.st;
        // distance left on the current segment until the next node
        const P = nodeW[a.from], Q = nodeW[a.to];
        const segLen = P.distanceTo(Q) || 1;
        const remaining = (1 - a.t) * segLen;
        const yielding = stopCars && isIntersection[a.to] && remaining < 4.2;
        if (yielding) {
          // wait at the stop line; an impatient honk now and then
          c.honkCd -= dt;
          if (c.honkCd <= 0) { honks.push({ x: c.obj.position.x, z: c.obj.position.z }); c.honkCd = 10 + Math.random() * 18; }
          continue;
        }
        const r = step(a, dt);
        c.obj.position.set(r.x, 0.16, r.z);
        c.obj.rotation.y = r.heading;
        c.honkCd -= dt;
        if (c.honkCd <= 0) { honks.push({ x: r.x, z: r.z }); c.honkCd = 8 + Math.random() * 22; }
      }
      if (birds) {
        for (let i = 0; i < nbird; i++) {
          const b = birdState[i];
          b.angle += b.angVel * dt;
          b.flap += b.flapSpeed * dt;
          const x = b.cx + Math.cos(b.angle) * b.radius;
          const z = b.cz + Math.sin(b.angle) * b.radius;
          const y = b.height + Math.sin(b.flap * 0.25) * 2.2;     // slow soaring drift
          const heading = b.angle + (b.angVel > 0 ? Math.PI / 2 : -Math.PI / 2);
          const flapWing = 1 + Math.sin(b.flap) * 0.5;            // wing-beat (scale span)
          dummy.position.set(x, y, z);
          dummy.rotation.set(0, heading, Math.sin(b.flap) * 0.35); // bank with the beat
          dummy.scale.set(flapWing, 1, 1);
          dummy.updateMatrix();
          birds.setMatrixAt(i, dummy.matrix);
        }
        birds.instanceMatrix.needsUpdate = true;
      }
      return honks;
    }
  };
}