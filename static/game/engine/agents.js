// ═══════════════════════════════════════════════════════════════
//  AGENTS — ambient city life: pedestrians (instanced) + traffic
//  cars (GLB), both wandering the RoadGraph node network. Pure
//  decoration: cheap, quality-scaled, no physics/collisions.
// ═══════════════════════════════════════════════════════════════
import * as THREE from 'three';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { loadMany, loadGLB } from './assets.js?v=3.2.4';
import { remapClipToSkeleton } from '../player/controls.js?v=3.2.4';

// Rigged human models used for the "real-looking" ambient pedestrians.
const PED_MODELS = ['characters/player-M.glb', 'characters/player-F.glb'];

// Vehicle pool. `len` = desired world length so models from different packs
// (compact cars vs. larger trucks) are auto-scaled to a believable size
// instead of all sharing one hard-coded scale.
const VEHICLES = [
  { path: 'vehicles/car1.glb', len: 4.2 },
  { path: 'vehicles/car2.glb', len: 4.2 },
  { path: 'vehicles/car3.glb', len: 4.2 },
  { path: 'vehicles/car4.glb', len: 4.4 },
  { path: 'vehicles/car5.glb', len: 4.8 },
];
const CAR_PATHS = VEHICLES.map(v => v.path);
// Brighter, more varied clothing tones so pedestrians read as people, not dark shadows.
const NPC_COLORS = [0x5b8def, 0xef6f6f, 0x4fcf8a, 0xf2c14e, 0xb07ce8, 0xff9abf, 0x42c7d6, 0xf0855a, 0xe8e0d0, 0x7c9cff];
// Car paint palette — so cloned traffic doesn't look like one repeated model.
export const CAR_COLORS = [
  0xe63946, 0x457b9d, 0x2a9d8f, 0xf4a261, 0xe9c46a, 0x264653,
  0xf1faee, 0x1d3557, 0xee6c4d, 0x3d5a80, 0x9b5de5, 0x222831,
];

// Lay a vehicle GLB flat on the ground and wrap it in a group whose origin is
// at ground level. Works with ANY authoring convention (Y-up, Z-up, X-up, on
// its side, standing on its nose).
//
// Strategy: brute-force all 4 candidate orientations and keep whichever makes
// Y the smallest bounding-box axis (= flattest car). No heuristics → no false
// positives regardless of how the model was exported.
export function prepVehicle(obj, targetLen) {
  obj.rotation.set(0, 0, 0);
  obj.updateWorldMatrix(true, true);

  // اجمع العجلات بالاسم — أقوى دليل على الاتجاه الصح: في الوضع السليم
  // العجل لازم يبقى في أقل جزء من ارتفاع العربية. من غير الدليل ده،
  // العربيات العالية (الفانات/الشاحنات) عرضها أقل من ارتفاعها، فقاعدة
  // "الأفلطح أحسن" كانت بترميها نايمة على جنبها.
  const wheels = [];
  obj.traverse(o => {
    if (/wheel|tyre|tire|rim/i.test(o.name || '')) wheels.push(o);
  });
  const wbox = new THREE.Box3();
  const wctr = new THREE.Vector3();

  // نجرّب كل الاتجاهات المحاذية للمحاور (دوران 0/90/180/270 حوالين X و Z مع
  // لفّة حوالين Y) عشان مهما كان الموديل متصدّر إزاي، نلاقي الوضع الصح.
  // المشكلة القديمة: اتشال الدوران حوالين محور Z، فالعربيات اللي محتاجة لفّة
  // على الجنب كانت بتفضل واقفة عمودي. دلوقتي بنجرّب كل الاحتمالات.
  const Q = Math.PI / 2;
  const CANDIDATES = [];
  for (const rx of [0, Q, 2 * Q, 3 * Q]) {
    for (const rz of [0, Q, 2 * Q, 3 * Q]) {
      for (const ry of [0, Q]) {
        CANDIDATES.push([rx, ry, rz]);
      }
    }
  }

  let bestScore = Infinity;
  let bestRot = [0, 0, 0];

  for (const [rx, ry, rz] of CANDIDATES) {
    obj.rotation.set(rx, ry, rz);
    obj.updateWorldMatrix(true, true);

    const box = new THREE.Box3().setFromObject(obj);
    const s = box.getSize(new THREE.Vector3());

    // العربية الصح: أقل ارتفاع (Y)، والطول أكبر من العرض.
    // الـ score بيعاقب الارتفاع العالي وكمان بيفضّل إن الطول يبقى على محور X.
    const flat = s.y / (Math.max(s.x, s.z) || 1);   // كل ما قلّ = أفلطح
    const wrongLong = s.x > s.z ? 0.15 : 0;          // الطول لازم يبقى على محور Z (اتجاه السير)
    let score = flat + wrongLong;

    // لو لقينا 3 عجلات أو أكتر بالاسم، نخلي مكانها هو الحَكَم الأساسي:
    // متوسط ارتفاع العجل (منسوب لصندوق العربية) لازم يبقى قريب من الأرض.
    // ده بيمسك الفانات اللي قاعدة "الأفلطح" بتنيّمها على جنبها.
    if (wheels.length >= 3) {
      let sumY = 0;
      for (const w of wheels) {
        wbox.setFromObject(w);
        wbox.getCenter(wctr);
        sumY += wctr.y;
      }
      const wheelNorm = ((sumY / wheels.length) - box.min.y) / (s.y || 1); // 0 = تحت خالص
      score = wheelNorm * 3 + flat * 0.25 + wrongLong;
    }

    if (score < bestScore) {
      bestScore = score;
      bestRot = [rx, ry, rz];
    }
  }

  // تطبيق الدوران الصحيح
  obj.rotation.set(bestRot[0], bestRot[1], bestRot[2]);
  obj.updateWorldMatrix(true, true);

  let box = new THREE.Box3().setFromObject(obj);
  let size = box.getSize(new THREE.Vector3());

  // ضبط الحجم
  if (targetLen) {
    const rawLen = Math.max(size.x, size.z) || 1;
    obj.scale.setScalar(targetLen / rawLen);
    obj.updateWorldMatrix(true, true);
    box.setFromObject(obj);
  }

  // السنترة وتثبيت العجل على الأسفلت
  const ctr = box.getCenter(new THREE.Vector3());
  obj.position.x -= ctr.x;
  obj.position.z -= ctr.z;
  obj.position.y = 0.16 - box.min.y;

  const g = new THREE.Group();
  g.add(obj);
  return g;
}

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
    try {
      const body = new THREE.CapsuleGeometry(0.22, 0.6, 4, 8); body.translate(0, 0.7, 0);
      const head = new THREE.SphereGeometry(0.17, 10, 10); head.translate(0, 1.22, 0);
      const geo = mergeGeometries([body, head], false);
      if (geo) {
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
    } catch (e) { console.warn('[agents] cheap peds failed (cars still load)', e); peds = null; }
  }

  // ── Realistic pedestrians (rigged human GLBs + walk anim) ──
  // A small, quality-scaled pool of fully modelled people so the
  // streets read as alive up close, while the cheap capsules above
  // keep overall crowd density without the cost.
  const nreal = q.realPedCount || 0;
  const realPeds = [];
  if (nreal > 0 && usable.length) {
    try {
      const [m, f, walkGltf] = await Promise.all([
        loadGLB(PED_MODELS[0]).catch(() => null),
        loadGLB(PED_MODELS[1]).catch(() => null),
        loadGLB('animations/Walking.glb').catch(() => null),
      ]);
      const bases = [m, f].filter(Boolean);
      const walkClip = walkGltf?.animations?.[0] || null;
      // طبّع طول المشاة على ~2.3م زي اللاعب عشان كله يبقى متماشي
      const PED_HEIGHT = 2.3;
      const baseScale = bases.map(b => {
        const h = new THREE.Box3().setFromObject(b.scene).getSize(new THREE.Vector3()).y || 1.8;
        return PED_HEIGHT / h;
      });
      if (bases.length && walkClip) {
        for (let i = 0; i < nreal; i++) {
          const base = bases[i % bases.length];
          const obj = SkeletonUtils.clone(base.scene);
          obj.scale.setScalar(baseScale[i % bases.length]);
          obj.traverse(o => {
            if (o.isMesh || o.isSkinnedMesh) { o.castShadow = true; o.receiveShadow = true; }
          });
          // index this clone's bone names and remap the Mixamo walk clip onto it
          const boneNames = new Set();
          obj.traverse(o => { if (o.isBone || o.type === 'Bone') boneNames.add(o.name); boneNames.add(o.name); });
          const mixer = new THREE.AnimationMixer(obj);
          const remapped = remapClipToSkeleton(walkClip, boneNames) || walkClip;
          const action = mixer.clipAction(remapped);
          action.setLoop(THREE.LoopRepeat);
          action.timeScale = 0.85 + Math.random() * 0.4; // vary stride so they don't march in sync
          action.play();
          scene.add(obj);
          realPeds.push({ obj, mixer, st: spawn(1.1, 1.7, cell * 0.42) });
        }
      }
    } catch (e) { console.warn('[agents] realistic pedestrians failed', e); }
  }

  // ── Vehicles: moving traffic + parked cars (cloned GLBs) ──
  const ncar = q.trafficCount || 0;
  const nparked = q.parkedCount || 0;
  const cars = [];
  if ((ncar > 0 || nparked > 0) && usable.length) {
    const gltfs = await loadMany(CAR_PATHS);
    // keep the model paired with its spec so we can auto-scale per pack
    const avail = [];
    gltfs.forEach((g, i) => { if (g) avail.push({ gltf: g, spec: VEHICLES[i] }); });

    // clone + auto-scale a random vehicle to its intended world length, then repaint
    const makeVehicle = () => {
      const pick = avail[(Math.random() * avail.length) | 0];
      const obj = pick.gltf.scene.clone(true);
      tintVehicle(obj, CAR_COLORS[(Math.random() * CAR_COLORS.length) | 0]);
      obj.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      // orient flat, scale to length, ground the base; returns a wrapper group
      return prepVehicle(obj, pick.spec.len || 4.2);
    };

    if (avail.length) {
      // moving traffic
      for (let i = 0; i < ncar; i++) {
        const obj = makeVehicle();
        scene.add(obj);
        cars.push({ obj, st: spawn(6, 11, cell * 0.22), honkCd: 4 + Math.random() * 12 });
      }
      // parked cars: dropped at random road nodes, nudged onto the curb,
      // aligned to a connected road direction. Static decor (no st => skipped in update).
      for (let i = 0; i < nparked; i++) {
        const n = usable[(Math.random() * usable.length) | 0];
        const nb = adj[n][(Math.random() * adj[n].length) | 0];
        const P = nodeW[n], Q = nodeW[nb];
        let dx = Q.x - P.x, dz = Q.z - P.z;
        const L = Math.hypot(dx, dz) || 1; dx /= L; dz /= L;
        const side = Math.random() < 0.5 ? 1 : -1;
        const off = cell * 0.34 * side;
        const along = (Math.random() * 0.5 + 0.2) * Math.min(L, cell);
        const obj = makeVehicle();
        obj.position.set(P.x + dx * along + dz * off, 0.16, P.z + dz * along - dx * off);
        obj.rotation.y = Math.atan2(dx, dz);
        scene.add(obj);
        cars.push({ obj, st: null });   // st null = parked, never moves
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
    realPeds,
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
      // realistic walkers: advance along the graph + tick their skeletons
      for (const rp of realPeds) {
        if (!rp.st) continue;
        const r = step(rp.st, dt);
        rp.obj.position.set(r.x, 0, r.z);
        rp.obj.rotation.y = r.heading;
        rp.mixer.update(dt);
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
