// ═══════════════════════════════════════════════════════════════
//  CITY — turns a RoadGraph into a 3D Dubai-themed open world:
//  named districts (Deira → Burj Khalifa), landmarks, roads,
//  sidewalks, buildings, props, ambient life (pedestrians + traffic).
//  Optimised with merged geometry + instancing.
// ═══════════════════════════════════════════════════════════════
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { RoadGraph, DIR } from '../engine/roadgraph.js?v=3.0.0';
import { loadGLB, loadMany, sizeOf, measure, buildInstanced } from '../engine/assets.js?v=3.0.0';
import { buildAgents, tintVehicle, CAR_COLORS } from '../engine/agents.js?v=3.0.0';

// Building pools per archetype (Kenney City + Suburban kits).
const POOLS = {
  supertall: [
    'city/commercial/building-skyscraper-a.glb', 'city/commercial/building-skyscraper-c.glb',
    'city/commercial/building-skyscraper-e.glb',
  ],
  downtown: [
    'city/commercial/building-skyscraper-a.glb', 'city/commercial/building-skyscraper-b.glb',
    'city/commercial/building-skyscraper-c.glb', 'city/commercial/building-skyscraper-d.glb',
    'city/commercial/building-skyscraper-e.glb',
  ],
  commercial: [
    'city/commercial/building-a.glb', 'city/commercial/building-c.glb',
    'city/commercial/building-e.glb', 'city/commercial/building-g.glb',
    'city/commercial/building-i.glb', 'city/commercial/building-k.glb',
    'city/commercial/building-m.glb',
  ],
  residential: [
    'city/suburban/building-type-a.glb', 'city/suburban/building-type-c.glb',
    'city/suburban/building-type-e.glb', 'city/suburban/building-type-g.glb',
    'city/suburban/building-type-i.glb', 'city/suburban/building-type-k.glb',
    'city/suburban/building-type-m.glb', 'city/suburban/building-type-o.glb',
  ],
  waterfront: [
    'city/commercial/building-b.glb', 'city/commercial/building-d.glb',
    'city/commercial/building-f.glb', 'city/commercial/building-h.glb',
    'city/suburban/building-type-b.glb', 'city/suburban/building-type-d.glb',
  ],
};
const TREE_PATHS = ['city/suburban/tree-large.glb', 'city/suburban/tree-small.glb'];
const LIGHT_PATH = 'city/roads/light-square.glb';

const HEIGHT_TARGET = { supertall: 32, downtown: 24, commercial: 13, residential: 7.5, waterfront: 11 };

// ── DUBAI DISTRICTS — journey order, placed across the grid ──
// cr/cc are CELL-FRACTION centres (0..1). archetype drives the building
// pool/height. level = journey level it represents. feature = optional CRM
// building that opens a panel when you walk into it.
const DISTRICTS = [
  { key:'deira',          name:'ديرة',            icon:'🌅', cr:0.16, cc:0.30, archetype:'residential', level:1,  landmark:'city/suburban/building-type-c.glb',     lmH:9,
    feature:{ name:'feature_market', label:'🛍️ سوق ديرة',       open:'openCRM:store' } },
  { key:'bur_dubai',      name:'بر دبي',          icon:'🕌', cr:0.20, cc:0.62, archetype:'residential', level:2,  landmark:'city/suburban/building-type-g.glb',     lmH:9 },
  { key:'karama',         name:'الكرامة',         icon:'🏘️', cr:0.40, cc:0.20, archetype:'commercial',  level:3,  landmark:'city/commercial/building-a.glb',        lmH:14,
    feature:{ name:'feature_bank',   label:'🏦 بنك الكرامة',     open:'openCRM:wallet' } },
  { key:'al_quoz',        name:'القوز',           icon:'🎯', cr:0.42, cc:0.80, archetype:'commercial',  level:4,  landmark:'city/commercial/building-g.glb',        lmH:14,
    feature:{ name:'feature_quests', label:'🎯 مركز المهام',     open:'openCRM:quests' } },
  { key:'business_bay',   name:'الخليج التجاري',  icon:'🏢', cr:0.56, cc:0.42, archetype:'downtown',    level:5,  landmark:'city/commercial/building-skyscraper-b.glb', lmH:26 },
  { key:'dubai_marina',   name:'دبي مارينا',      icon:'🛥️', cr:0.80, cc:0.25, archetype:'waterfront',  level:6,  landmark:'city/commercial/building-d.glb',        lmH:20,
    feature:{ name:'feature_cafe',   label:'☕ كافيه مارينا',     open:'openBreakRoom' } },
  { key:'downtown_dubai', name:'وسط مدينة دبي',   icon:'✨', cr:0.50, cc:0.62, archetype:'downtown',    level:7,  landmark:'city/commercial/building-skyscraper-d.glb', lmH:28,
    feature:{ name:'feature_arena',  label:'🏆 صالة المتصدرين',  open:'openLeaderboard' } },
  { key:'jbr',            name:'شاطئ جميرا',      icon:'🏖️', cr:0.82, cc:0.56, archetype:'waterfront',  level:8,  landmark:'city/commercial/building-b.glb',        lmH:20,
    feature:{ name:'feature_competitions', label:'⚔️ أرينا JBR', open:'openCRM:competitions' } },
  { key:'palm_jumeirah',  name:'نخلة جميرا',      icon:'🌴', cr:0.80, cc:0.82, archetype:'waterfront',  level:9,  landmark:'city/suburban/building-type-a.glb',     lmH:14,
    feature:{ name:'feature_skills', label:'🌳 نادي المهارات',   open:'openCRM:skills' } },
  { key:'burj_khalifa',   name:'برج خليفة',       icon:'👑', cr:0.50, cc:0.50, archetype:'supertall',   level:10, landmark:'city/commercial/building-skyscraper-c.glb', lmH:46 },
];

export async function buildCity(scene, { quality, onStatus = () => {}, playerLevel = 1 } = {}) {
  const graph = new RoadGraph({ cols: 33, rows: 33, cellSize: 12, roadEvery: 3, seed: 7 });
  const cell = graph.cell;
  const colliders = [];

  // district centre in CELL coords + resolved WORLD coords
  const districts = DISTRICTS.map(d => {
    const rCell = Math.round(d.cr * (graph.rows - 1));
    const cCell = Math.round(d.cc * (graph.cols - 1));
    const w = graph.cellToWorld(rCell, cCell);
    return { ...d, rCell, cCell, world: new THREE.Vector3(w.x, 0, w.z) };
  });
  // nearest-district lookup for any cell (Voronoi)
  function districtAt(r, c) {
    let best = districts[0], bd = Infinity;
    for (const d of districts) {
      const dr = r - d.rCell, dc = c - d.cCell;
      const dd = dr * dr + dc * dc;
      if (dd < bd) { bd = dd; best = d; }
    }
    return best;
  }

  // ── Lighting ──────────────────────────────────────────────
  scene.background = new THREE.Color(0x9ec9e8);
  scene.fog = new THREE.Fog(0x9ec9e8, quality.fogNear, quality.drawDistance);
  scene.add(new THREE.AmbientLight(0xffffff, 0.62));
  scene.add(new THREE.HemisphereLight(0xbfe3ff, 0x6e7a5e, 0.45));
  const sun = new THREE.DirectionalLight(0xfff6e0, 1.05);
  sun.position.set(80, 120, 60);
  if (quality.shadows) {
    sun.castShadow = true;
    sun.shadow.mapSize.set(quality.shadowMapSize, quality.shadowMapSize);
    const S = 100;
    sun.shadow.camera.near = 1; sun.shadow.camera.far = 360;
    sun.shadow.camera.left = -S; sun.shadow.camera.right = S;
    sun.shadow.camera.top = S; sun.shadow.camera.bottom = -S;
    sun.shadow.bias = -0.0004;
  }
  scene.add(sun);

  const bounds = graph.worldBounds();
  const groundW = (bounds.x + cell) * 2;
  const groundD = (bounds.z + cell) * 2;

  // ── Invisible perimeter walls: stop the player from walking off the
  //    edge of the world into the void. Placed just past the city edge. ──
  {
    const bx = bounds.x + cell * 1.2, bz = bounds.z + cell * 1.2;
    const t = cell; // wall thickness
    const wallH = 30;
    // North / South (run along X)
    colliders.push(new THREE.Box3(new THREE.Vector3(-bx - t, 0, -bz - t), new THREE.Vector3(bx + t, wallH, -bz)));
    colliders.push(new THREE.Box3(new THREE.Vector3(-bx - t, 0, bz), new THREE.Vector3(bx + t, wallH, bz + t)));
    // East / West (run along Z)
    colliders.push(new THREE.Box3(new THREE.Vector3(bx, 0, -bz - t), new THREE.Vector3(bx + t, wallH, bz + t)));
    colliders.push(new THREE.Box3(new THREE.Vector3(-bx - t, 0, -bz - t), new THREE.Vector3(-bx, wallH, bz + t)));
  }

  // ── Ground (grass) ───────────────────────────────────────
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(groundW, groundD),
    new THREE.MeshStandardMaterial({ color: 0x5cb46b, roughness: 0.97 }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);

  // ── Far grass skirt: extends well past the fog/draw distance so the
  //    player never sees the world's edge or the orange sky void. ──
  const skirtSize = Math.max(groundW, groundD) + (quality.drawDistance || 160) * 6;
  const skirt = new THREE.Mesh(
    new THREE.PlaneGeometry(skirtSize, skirtSize),
    new THREE.MeshStandardMaterial({ color: 0x53a863, roughness: 0.98 }),
  );
  skirt.rotation.x = -Math.PI / 2;
  skirt.position.y = -0.05; // just under the detailed ground to avoid z-fighting
  scene.add(skirt);

  // ── Sea on the south edge (waterfront feel) ──────────────
  const sea = new THREE.Mesh(
    new THREE.PlaneGeometry(groundW * 1.4, cell * 12),
    new THREE.MeshStandardMaterial({ color: 0x2a83c4, roughness: 0.35, metalness: 0.2, transparent: true, opacity: 0.92 }),
  );
  sea.rotation.x = -Math.PI / 2;
  sea.position.set(0, 0.06, bounds.z + cell * 6.5);
  scene.add(sea);

  // ── Roads (merged asphalt) + lane lines + crosswalks ─────
  onStatus('building roads');
  const roadGeos = [], laneGeos = [], crossGeos = [];
  const ROAD_W = cell;

  const pushPlane = (arr, w, d, x, y, z, rotZ = 0) => {
    const g = new THREE.PlaneGeometry(w, d);
    g.rotateX(-Math.PI / 2);
    if (rotZ) g.rotateY(rotZ);
    g.translate(x, y, z);
    arr.push(g);
  };

  graph.forEachRoadCell((r, c, x, z, mask) => {
    pushPlane(roadGeos, ROAD_W, ROAD_W, x, 0.02, z);
    const deg = countBits(mask);
    if (deg >= 3) {
      for (const [k, ang] of [['N', 0], ['S', 0], ['E', Math.PI / 2], ['W', Math.PI / 2]]) {
        if (!(mask & DIR[k])) continue;
        const off = cell * 0.34;
        const ox = k === 'E' ? off : k === 'W' ? -off : 0;
        const oz = k === 'S' ? off : k === 'N' ? -off : 0;
        for (let s = -2; s <= 2; s++) {
          pushPlane(crossGeos, 0.7, 0.18, x + ox + (ang ? 0 : s * 0.9), 0.04, z + oz + (ang ? s * 0.9 : 0), ang);
        }
      }
    } else if (mask === (DIR.N | DIR.S)) {
      for (let s = -1; s <= 1; s++) pushPlane(laneGeos, 0.18, 1.6, x, 0.035, z + s * (cell / 3));
    } else if (mask === (DIR.E | DIR.W)) {
      for (let s = -1; s <= 1; s++) pushPlane(laneGeos, 1.6, 0.18, x + s * (cell / 3), 0.035, z);
    }
  });

  addMerged(scene, roadGeos, new THREE.MeshStandardMaterial({ color: 0x33373d, roughness: 0.9 }), { receive: true });
  addMerged(scene, laneGeos, new THREE.MeshStandardMaterial({ color: 0xf4d35e, roughness: 0.6 }));
  addMerged(scene, crossGeos, new THREE.MeshStandardMaterial({ color: 0xf2f2f2, roughness: 0.7 }));

  // ── Sidewalks ────────────────────────────────────────────
  onStatus('laying sidewalks');
  const swGeos = [];
  graph.forEachBlockCell((r, c, x, z) => {
    const g = new THREE.BoxGeometry(cell, 0.16, cell);
    g.translate(x, 0.08, z);
    swGeos.push(g);
  });
  addMerged(scene, swGeos, new THREE.MeshStandardMaterial({ color: 0xb9b4ac, roughness: 0.95 }), { receive: true });

  // ── Buildings (instanced per type, by district) ──────────
  onStatus('raising buildings');
  const allPaths = [...new Set(Object.values(POOLS).flat())];
  const gltfs = {};
  const loaded = await loadMany(allPaths);
  allPaths.forEach((p, i) => { if (loaded[i]) gltfs[p] = loaded[i]; });

  const MAX_FOOTPRINT = cell * 0.82;
  const SIDEWALK_TOP = 0.16;
  const isLandmarkCell = new Set(districts.map(d => d.rCell + ',' + d.cCell));

  const byPath = {};
  graph.forEachBlockCell((r, c, x, z) => {
    if (isLandmarkCell.has(r + ',' + c)) return; // reserved for the district landmark
    const di = districtAt(r, c);
    const archetype = di.archetype;
    const pool = POOLS[archetype] || POOLS.commercial;
    if (archetype === 'residential' && graph.rand() < 0.08) return; // a few parks/gaps only — keep the city dense
    const path = pool[Math.floor(graph.rand() * pool.length)];
    const gltf = gltfs[path];
    if (!gltf) return;

    const box0 = measure(gltf, path);
    const size = new THREE.Vector3(); box0.getSize(size);
    const footprint = Math.max(size.x, size.z) || 1;
    const h = size.y || 1;

    let scale = (HEIGHT_TARGET[archetype] || 10) / h;
    scale = Math.min(scale, MAX_FOOTPRINT / footprint);
    const baseY = SIDEWALK_TOP - box0.min.y * scale;

    (byPath[path] ||= []).push({
      position: new THREE.Vector3(x, baseY, z),
      rotationY: Math.floor(graph.rand() * 4) * (Math.PI / 2),
      scale,
    });

    const half = (footprint * scale) / 2 * 0.85;
    colliders.push(new THREE.Box3(
      new THREE.Vector3(x - half, 0, z - half),
      new THREE.Vector3(x + half, h * scale, z + half),
    ));
  });

  let buildingCount = 0;
  for (const [path, transforms] of Object.entries(byPath)) {
    const inst = buildInstanced(gltfs[path], transforms);
    if (inst) { scene.add(inst); buildingCount += transforms.length; }
  }

  // ── Trees on residential blocks (instanced) ──────────────
  if (quality.treeDensity > 0) {
    onStatus('planting trees');
    const trees = await loadMany(TREE_PATHS);
    const treeTfms = TREE_PATHS.map(() => []);
    graph.forEachBlockCell((r, c, x, z) => {
      if (districtAt(r, c).archetype !== 'residential') return;
      if (graph.rand() > quality.treeDensity * 0.5) return;
      const ti = graph.rand() < 0.5 ? 0 : 1;
      if (!trees[ti]) return;
      const sz = sizeOf(trees[ti], TREE_PATHS[ti]);
      const scale = (cell * 0.22) / (Math.max(sz.x, sz.z) || 1);
      treeTfms[ti].push({
        position: new THREE.Vector3(x + (graph.rand() - 0.5) * cell * 0.5, 0.15, z + (graph.rand() - 0.5) * cell * 0.5),
        rotationY: graph.rand() * Math.PI * 2, scale,
      });
    });
    treeTfms.forEach((tf, i) => { if (tf.length && trees[i]) { const g = buildInstanced(trees[i], tf); if (g) scene.add(g); } });
  }

  // ── Street lights along roads (instanced) ────────────────
  if (quality.propDensity > 0) {
    onStatus('installing lights');
    const lightGltf = await loadGLB(LIGHT_PATH).catch(() => null);
    if (lightGltf) {
      const lsz = sizeOf(lightGltf, LIGHT_PATH);
      const scale = 5 / (lsz.y || 1);
      const tfms = [];
      graph.forEachRoadCell((r, c, x, z, mask) => {
        const straightV = mask === (DIR.N | DIR.S);
        const straightH = mask === (DIR.E | DIR.W);
        if (!straightV && !straightH) return;
        if ((r + c) % 2 !== 0) return;
        if (graph.rand() > quality.propDensity) return;
        const off = cell * 0.46;
        if (straightV) tfms.push({ position: new THREE.Vector3(x + off, 0.1, z), rotationY: -Math.PI / 2, scale });
        else tfms.push({ position: new THREE.Vector3(x, 0.1, z + off), rotationY: 0, scale });
      });
      if (tfms.length) { const g = buildInstanced(lightGltf, tfms); if (g) scene.add(g); }
    }
  }

  // ── Road edge lines ──────────────────────────────────────
  onStatus('painting road edges');
  const edgeGeos = [];
  graph.forEachRoadCell((r, c, x, z, mask) => {
    const sides = [['N', 0, -1], ['S', 0, 1], ['E', 1, 0], ['W', -1, 0]];
    for (const [k, dx, dz] of sides) {
      if (mask & DIR[k]) continue;
      const e = cell * 0.5 - 0.15;
      const horizontal = (dx === 0);
      const g = new THREE.PlaneGeometry(horizontal ? cell * 0.9 : 0.16, horizontal ? 0.16 : cell * 0.9);
      g.rotateX(-Math.PI / 2);
      g.translate(x + dx * e, 0.05, z + dz * e);
      edgeGeos.push(g);
    }
  });
  addMerged(scene, edgeGeos, new THREE.MeshStandardMaterial({ color: 0xe8e8e8, roughness: 0.7 }));

  // ── Parks in empty residential cells ─────────────────────
  if (quality.treeDensity > 0) {
    onStatus('growing parks');
    const parkTrees = await loadMany(TREE_PATHS);
    const parkGeos = [];
    const extraTreeTfms = TREE_PATHS.map(() => []);
    graph.forEachBlockCell((r, c, x, z) => {
      if (districtAt(r, c).archetype !== 'residential') return;
      if (graph.rand() > 0.18) return;
      const g = new THREE.BoxGeometry(cell * 0.92, 0.04, cell * 0.92);
      g.translate(x, 0.18, z);
      parkGeos.push(g);
      const n = 2 + Math.floor(graph.rand() * 2);
      for (let i = 0; i < n; i++) {
        const ti = graph.rand() < 0.5 ? 0 : 1;
        if (!parkTrees[ti]) continue;
        const sz = sizeOf(parkTrees[ti], TREE_PATHS[ti]);
        const sc = (cell * 0.25) / (Math.max(sz.x, sz.z) || 1);
        extraTreeTfms[ti].push({
          position: new THREE.Vector3(x + (graph.rand() - 0.5) * cell * 0.6, 0.2, z + (graph.rand() - 0.5) * cell * 0.6),
          rotationY: graph.rand() * Math.PI * 2, scale: sc,
        });
      }
    });
    addMerged(scene, parkGeos, new THREE.MeshStandardMaterial({ color: 0x6cc457, roughness: 0.95 }), { receive: true });
    extraTreeTfms.forEach((tf, i) => { if (tf.length && parkTrees[i]) { const g = buildInstanced(parkTrees[i], tf); if (g) scene.add(g); } });
  }

  // ── DISTRICT LANDMARKS + signs + feature zones ───────────
  onStatus('raising landmarks');
  const zones = [];
  const landmarkPaths = [...new Set(districts.map(d => d.landmark))];
  const lmLoaded = await loadMany(landmarkPaths);
  const lmGltf = {};
  landmarkPaths.forEach((p, i) => { if (lmLoaded[i]) lmGltf[p] = lmLoaded[i]; });

  for (const d of districts) {
    const wx = d.world.x, wz = d.world.z;
    let topY = 8;
    const iconic = ICONIC[d.key];
    if (iconic) {
      // Hand-built signature landmark (Burj Khalifa, Palm, Marina, …).
      const { group, height, foot } = iconic(d.lmH || 24);
      group.position.set(wx, SIDEWALK_TOP, wz);
      group.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      scene.add(group);
      topY = height + 4;
      colliders.push(new THREE.Box3(new THREE.Vector3(wx - foot, 0, wz - foot), new THREE.Vector3(wx + foot, height, wz + foot)));
    } else {
      const gltf = lmGltf[d.landmark];
      if (gltf) {
        const box0 = measure(gltf, 'lm_' + d.key);
        const size = new THREE.Vector3(); box0.getSize(size);
        const scale = (d.lmH || 16) / (size.y || 1);
        const obj = gltf.scene.clone(true);
        obj.scale.setScalar(scale);
        obj.position.set(wx, SIDEWALK_TOP - box0.min.y * scale, wz);
        obj.rotation.y = Math.floor(graph.rand() * 4) * (Math.PI / 2);
        obj.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
        scene.add(obj);
        topY = (d.lmH || 16) + 4;
        const fp = Math.max(size.x, size.z) * scale / 2 * 0.8;
        colliders.push(new THREE.Box3(new THREE.Vector3(wx - fp, 0, wz - fp), new THREE.Vector3(wx + fp, d.lmH, wz + fp)));
      }
    }

    // floating district sign — shows the name, or a lock if above the player's level
    const locked = d.level > playerLevel;
    const signText = locked ? `${d.icon} ${d.name} 🔒 Lv${d.level}` : `${d.icon} ${d.name}`;
    scene.add(makeLabel(signText, wx, topY, wz, 24, locked));

    // feature building zone (CRM panel) in front of the landmark
    if (d.feature) {
      const zx = wx, zz = wz + cell * 0.7;
      const color = locked ? 0x64748b : 0xf4c962;
      const ring = buildZoneMarker(scene, zx, SIDEWALK_TOP, zz, color, d.feature.label);
      zones.push({
        name: d.feature.name,
        position: new THREE.Vector3(zx, 0, zz),
        radius: 3.5,
        label: locked ? `${d.feature.label} (Lv${d.level})` : d.feature.label,
        ring,
        locked,
        open: d.feature.open,
        action: makeFeatureAction(d.feature.open, locked, d.level),
      });
    }
  }

  // ── Traffic lights at major intersections ────────────────
  onStatus('wiring traffic lights');
  const trafficLights = buildTrafficLights(scene, graph, cell);

  // ── Neon billboards on the tall districts (street life) ──
  onStatus('lighting neon signs');
  buildNeonSigns(scene, districts, cell);

  // ── Street market kiosks near commercial blocks ──────────
  onStatus('opening street stalls');
  buildKiosks(scene, graph, cell, districtAt, colliders);

  // ── Parked cars along the kerbs (static, varied paint) ───
  onStatus('parking cars');
  await buildParkedCars(scene, graph, cell, colliders, quality);

  // ── Spawn: snap to a road intersection near the centre ───
  const snap = (v) => Math.max(0, Math.round(v / graph.roadEvery) * graph.roadEvery);
  const sr = snap(Math.floor(graph.rows / 2));
  const sc = snap(Math.floor(graph.cols / 2));
  const spawnW = graph.cellToWorld(sr, sc);
  const spawn = { x: spawnW.x, y: 0, z: spawnW.z };

  // ── Home apartment landmark ──
  const homeW = graph.cellToWorld(sr - 1, sc - 1);
  const houseGltf = await loadGLB('city/suburban/building-type-a.glb').catch(() => null);
  if (houseGltf) {
    const house = houseGltf.scene.clone(true);
    house.scale.setScalar(2.8);
    house.position.set(homeW.x, 0.16, homeW.z);
    house.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    scene.add(house);
    colliders.push(new THREE.Box3(new THREE.Vector3(homeW.x - 3.5, 0, homeW.z - 3.5), new THREE.Vector3(homeW.x + 3.5, 6, homeW.z + 3.5)));
  }
  scene.add(makeLabel('🏠 بيتك', homeW.x, 6, homeW.z, 3.2));

  // ── Drivable sports car ──
  const carGltf = await loadGLB('vehicles/car1.glb').catch(() => null);
  let car = null;
  const carSpawnX = spawnW.x + 4, carSpawnZ = spawnW.z + 4;
  if (carGltf) {
    const m = carGltf.scene.clone(true);
    // حجم واقعي (~4.5م) بدل تكبير ثابت عشان متبقاش ضخمة والكاميرا تدخل جواها
    m.updateWorldMatrix(true, true);
    let bb = new THREE.Box3().setFromObject(m);
    const sz = bb.getSize(new THREE.Vector3());
    const maxDim = Math.max(sz.x, sz.z) || 1;
    m.scale.setScalar(4.5 / maxDim);
    // وسّط الموديل على مركزه وخلّي قاعدته على الأرض عشان يظهر مكان العربية بالظبط
    m.updateWorldMatrix(true, true);
    bb = new THREE.Box3().setFromObject(m);
    const ctr = bb.getCenter(new THREE.Vector3());
    m.position.x -= ctr.x; m.position.z -= ctr.z; m.position.y -= bb.min.y;
    car = new THREE.Group();
    car.add(m);
    car.position.set(carSpawnX, 0.16, carSpawnZ);
    car.rotation.y = -Math.PI / 2;
    car.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    scene.add(car);
  } else {
    car = new THREE.Group();
    const body = new THREE.Mesh(new THREE.BoxGeometry(2, 0.9, 4.2), new THREE.MeshStandardMaterial({ color: 0xef4444, metalness: 0.8, roughness: 0.2 }));
    body.position.y = 0.7; body.castShadow = true; car.add(body);
    const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.75, 2.2), new THREE.MeshStandardMaterial({ color: 0x222, metalness: 0.5 }));
    cabin.position.set(0, 1.55, -0.3); cabin.castShadow = true; car.add(cabin);
    car.position.set(carSpawnX, 0.16, carSpawnZ); car.rotation.y = -Math.PI / 2; scene.add(car);
  }
  const carBeam = new THREE.Mesh(
    new THREE.CylinderGeometry(0.4, 0.05, 12, 16, 1, true),
    new THREE.MeshBasicMaterial({ color: 0xfbbf24, transparent: true, opacity: 0.35, side: THREE.DoubleSide }),
  );
  carBeam.position.set(carSpawnX, 6, carSpawnZ);
  scene.add(carBeam);

  // ── Shop landmark ──
  const shopW = graph.cellToWorld(sr + 1, sc - 1);
  const shopGltf = await loadGLB('city/commercial/building-b.glb').catch(() => null);
  if (shopGltf) {
    const shop = shopGltf.scene.clone(true);
    shop.scale.setScalar(2.6);
    shop.position.set(shopW.x, 0.16, shopW.z);
    shop.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    scene.add(shop);
    colliders.push(new THREE.Box3(new THREE.Vector3(shopW.x - 3.5, 0, shopW.z - 3.5), new THREE.Vector3(shopW.x + 3.5, 6, shopW.z + 3.5)));
  }
  scene.add(makeLabel('🛍️ المتجر', shopW.x, 6, shopW.z, 3.2));

  // ── Core interact zones (home / office / shop / car) ─────
  const officeW = districts.find(d => d.key === 'business_bay').world;
  zones.push({ name: 'enter_home',   position: new THREE.Vector3(homeW.x, 0, homeW.z + 4.5), radius: 3.5, label: 'دخول البيت',  ring: buildZoneMarker(scene, homeW.x, 0.16, homeW.z + 4.5, 0xef4444, '🏠 دخول البيت') });
  zones.push({ name: 'enter_office', position: new THREE.Vector3(officeW.x, 0, officeW.z + 5.5), radius: 3.5, label: 'دخول الشركة', ring: buildZoneMarker(scene, officeW.x, 0.16, officeW.z + 5.5, 0x3b82f6, '🏢 دخول الشركة') });
  zones.push({ name: 'enter_shop',   position: new THREE.Vector3(shopW.x, 0, shopW.z + 4.5), radius: 3.5, label: 'افتح المتجر', ring: buildZoneMarker(scene, shopW.x, 0.16, shopW.z + 4.5, 0x06b6d4, '🛍️ افتح المتجر') });
  zones.push({ name: 'enter_car',    position: new THREE.Vector3(carSpawnX, 0, carSpawnZ), radius: 4.0, label: 'ركوب السيارة', ring: buildZoneMarker(scene, carSpawnX, 0.16, carSpawnZ, 0xfbbf24, '🚗 ركوب السيارة') });
  zones.push({ name: 'open_garage',  position: new THREE.Vector3(carSpawnX + 3.5, 0, carSpawnZ + 3.5), radius: 3.0, label: 'الجراج 🔧', ring: buildZoneMarker(scene, carSpawnX + 3.5, 0.16, carSpawnZ + 3.5, 0x9b5de5, '🔧 جراج العربيات') });

  // ── GPS waypoints: from spawn toward Burj Khalifa ────────
  const burj = districts.find(d => d.key === 'burj_khalifa').world;
  const wp1 = graph.cellToWorld(sr, Math.round(graph.cols / 2));
  const gpsWaypoints = [
    { position: new THREE.Vector3(wp1.x, 0, wp1.z), instruction: 'اتجه نحو وسط المدينة', arrow: '⬆️', turn: 'straight' },
    { position: new THREE.Vector3(burj.x, 0, burj.z + 5.5), instruction: 'وصلت برج خليفة 👑', arrow: '🅿️', turn: 'arrive' },
  ];

  // ── Ambient life: pedestrians + traffic ──────────────────
  onStatus('waking the city');
  let agents = null;
  try { agents = await buildAgents(scene, graph, { quality }); }
  catch (e) { console.warn('[city] agents failed', e); }

  onStatus('done');
  return {
    graph, colliders, bounds, sun,
    spawn, car, zones, gpsWaypoints, agents, districts, trafficLights,
    stats: { buildings: buildingCount, nodes: graph.nodes.length, edges: graph.edges.length },
  };
}

// ── Traffic lights: poles with 3 emissive lamps at intersections ──
// Returns array of { set(phase) } — phase 0=red, 1=green, 2=yellow.
function buildTrafficLights(scene, graph, cell, max = 26) {
  const lights = [];
  const poleMat = new THREE.MeshStandardMaterial({ color: 0x2b2f36, roughness: 0.6, metalness: 0.4 });
  const housingMat = new THREE.MeshStandardMaterial({ color: 0x1a1d23, roughness: 0.7 });

  const candidates = [];
  graph.forEachRoadCell((r, c, x, z, mask) => {
    if (countBits(mask) >= 3) candidates.push({ x, z });
  });
  if (!candidates.length) return lights;
  const stride = Math.max(1, Math.floor(candidates.length / max));

  for (let i = 0; i < candidates.length && lights.length < max; i += stride) {
    const { x, z } = candidates[i];
    const px = x + cell * 0.4, pz = z + cell * 0.4; // tuck into the corner

    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.11, 4.4, 8), poleMat);
    pole.position.set(px, 2.2, pz); pole.castShadow = true; scene.add(pole);

    const housing = new THREE.Mesh(new THREE.BoxGeometry(0.42, 1.25, 0.4), housingMat);
    housing.position.set(px, 4.55, pz); housing.castShadow = true; scene.add(housing);

    const mkLamp = (color, y) => {
      const m = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.05, roughness: 0.35 });
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(0.13, 12, 12), m);
      lamp.position.set(px, y, pz + 0.22); scene.add(lamp);
      return m;
    };
    const redM = mkLamp(0xff3b30, 4.95);
    const yelM = mkLamp(0xffcc00, 4.55);
    const grnM = mkLamp(0x34c759, 4.15);

    lights.push({
      set(phase) {
        redM.emissiveIntensity = phase === 0 ? 2.0 : 0.05;
        grnM.emissiveIntensity = phase === 1 ? 2.0 : 0.05;
        yelM.emissiveIntensity = phase === 2 ? 2.0 : 0.05;
      },
    });
  }
  return lights;
}

// ── Neon billboards: self-lit glowing brand signs on tall districts ──
function buildNeonSigns(scene, districts, cell) {
  const SIGNS = ['AL SAEB', 'دبي', 'SALES CITY', 'النجوم', 'BURJ', 'MARINA'];
  const NEON = [0x06b6d4, 0xf472b6, 0xf4c962, 0x22d3ee, 0xa855f7, 0xff5e7e];
  const tall = districts.filter(d => d.archetype === 'downtown' || d.archetype === 'supertall');
  let n = 0;
  for (const d of tall) {
    const txt = SIGNS[n % SIGNS.length];
    const color = NEON[n % NEON.length];
    const wx = d.world.x, wz = d.world.z;
    const y = (d.lmH || 20) * 0.72;

    const canvas = document.createElement('canvas');
    canvas.width = 512; canvas.height = 160;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, 512, 160);
    const hex = '#' + color.toString(16).padStart(6, '0');
    ctx.font = 'bold 92px Cairo, sans-serif';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.shadowColor = hex; ctx.shadowBlur = 32;
    ctx.fillStyle = '#ffffff';
    ctx.fillText(txt, 256, 84);
    ctx.fillStyle = hex; ctx.globalAlpha = 0.6; ctx.fillText(txt, 256, 84);

    const tex = new THREE.CanvasTexture(canvas);
    const mat = new THREE.MeshBasicMaterial({ map: tex, transparent: true, side: THREE.DoubleSide,
      blending: THREE.AdditiveBlending, depthWrite: false });
    const plane = new THREE.Mesh(new THREE.PlaneGeometry(7, 2.2), mat);
    plane.position.set(wx, y, wz + cell * 0.45);
    scene.add(plane);
    // back side facing the other way for more visibility
    const plane2 = plane.clone();
    plane2.position.z = wz - cell * 0.45;
    plane2.rotation.y = Math.PI;
    scene.add(plane2);
    n++;
  }
}

// ── Street market kiosks: colourful canopied stalls for street life ──
function buildKiosks(scene, graph, cell, districtAt, colliders, max = 14) {
  const CANOPY = [0xef4444, 0x22c55e, 0x3b82f6, 0xf59e0b, 0xec4899, 0x06b6d4];
  const standMat = new THREE.MeshStandardMaterial({ color: 0x8a6d4f, roughness: 0.9 });
  const postMat = new THREE.MeshStandardMaterial({ color: 0x5b4636, roughness: 0.9 });
  let placed = 0;
  graph.forEachBlockCell((r, c, x, z) => {
    if (placed >= max) return;
    const arch = districtAt(r, c).archetype;
    if (arch !== 'commercial' && arch !== 'downtown') return;
    if (graph.rand() > 0.10) return;
    const ox = (graph.rand() - 0.5) * cell * 0.4;
    const oz = (graph.rand() - 0.5) * cell * 0.4;
    const bx = x + ox, bz = z + oz;
    const g = new THREE.Group();

    const stand = new THREE.Mesh(new THREE.BoxGeometry(1.6, 0.9, 0.9), standMat);
    stand.position.y = 0.55; stand.castShadow = true; g.add(stand);
    for (const sx of [-0.7, 0.7]) for (const sz of [-0.35, 0.35]) {
      const post = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 1.8, 6), postMat);
      post.position.set(sx, 0.9, sz); g.add(post);
    }
    const canopyMat = new THREE.MeshStandardMaterial({
      color: CANOPY[(placed) % CANOPY.length], roughness: 0.8, side: THREE.DoubleSide });
    const canopy = new THREE.Mesh(new THREE.ConeGeometry(1.4, 0.6, 4), canopyMat);
    canopy.position.y = 2.1; canopy.rotation.y = Math.PI / 4; canopy.castShadow = true; g.add(canopy);

    g.position.set(bx, 0.16, bz);
    g.rotation.y = graph.rand() * Math.PI * 2;
    scene.add(g);
    colliders.push(new THREE.Box3(
      new THREE.Vector3(bx - 1, 0, bz - 0.7), new THREE.Vector3(bx + 1, 1.2, bz + 0.7)));
    placed++;
  });
}

// ── Parked cars: static vehicles tucked against the kerb on straight ──
// roads. Pure set-dressing (with colliders) — makes the city feel lived-in.
const PARK_CAR_PATHS = ['vehicles/car1.glb', 'vehicles/car2.glb', 'vehicles/car3.glb'];
async function buildParkedCars(scene, graph, cell, colliders, quality) {
  const max = Math.round(18 * (quality.propDensity || 0.5)) + 6;
  const gltfs = await loadMany(PARK_CAR_PATHS);
  const avail = gltfs.filter(Boolean);
  if (!avail.length) return;
  let placed = 0;
  graph.forEachRoadCell((r, c, x, z, mask) => {
    if (placed >= max) return;
    const straightV = mask === (DIR.N | DIR.S);
    const straightH = mask === (DIR.E | DIR.W);
    if (!straightV && !straightH) return;
    if (graph.rand() > 0.22) return;
    const off = cell * 0.30;                       // tuck against the kerb
    const side = graph.rand() < 0.5 ? 1 : -1;
    const px = straightV ? x + off * side : x;
    const pz = straightH ? z + off * side : z;
    const obj = avail[(graph.rand() * avail.length) | 0].scene.clone(true);
    obj.scale.setScalar(2.0);
    tintVehicle(obj, CAR_COLORS[(graph.rand() * CAR_COLORS.length) | 0]);
    obj.position.set(px, 0.16, pz);
    obj.rotation.y = straightV ? 0 : Math.PI / 2;
    obj.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    scene.add(obj);
    colliders.push(new THREE.Box3(
      new THREE.Vector3(px - 1.4, 0, pz - 1.4), new THREE.Vector3(px + 1.4, 1.6, pz + 1.4)));
    placed++;
  });
}

// ═══════════════════════════════════════════════════════════════
//  ICONIC LANDMARKS — hand-built procedural replicas of real Dubai
//  silhouettes, so key districts read instantly instead of using a
//  generic GLB. Each returns { group, height, foot } centred at origin.
// ═══════════════════════════════════════════════════════════════
const MAT = {
  glass: () => new THREE.MeshStandardMaterial({ color: 0xbcd6ea, metalness: 0.65, roughness: 0.14 }),
  glassDark: () => new THREE.MeshStandardMaterial({ color: 0x7fa6c4, metalness: 0.7, roughness: 0.18 }),
  white: () => new THREE.MeshStandardMaterial({ color: 0xf3f6fb, roughness: 0.5 }),
  gold: () => new THREE.MeshStandardMaterial({ color: 0xd4a847, metalness: 0.8, roughness: 0.25 }),
  trunk: () => new THREE.MeshStandardMaterial({ color: 0x8a5a2b, roughness: 0.85 }),
  frond: () => new THREE.MeshStandardMaterial({ color: 0x2f9e44, roughness: 0.7, side: THREE.DoubleSide }),
};

// برج خليفة — three-winged (Y-plan) tapering tower + central spire.
function lmBurjKhalifa(H = 46) {
  const g = new THREE.Group();
  const glass = MAT.glass();
  const tiers = 16, segH = H / tiers;
  for (let w = 0; w < 3; w++) {
    const ang = w * (Math.PI * 2 / 3);
    for (let i = 0; i < tiers; i++) {
      const t = i / tiers;
      const len = THREE.MathUtils.lerp(5.2, 0.6, t);
      const seg = new THREE.Mesh(new THREE.BoxGeometry(2.4, segH * 1.02, len), glass);
      seg.position.set(Math.cos(ang) * (len / 2), segH * i + segH / 2, Math.sin(ang) * (len / 2));
      seg.rotation.y = ang;
      g.add(seg);
    }
  }
  // central core
  const core = new THREE.Mesh(new THREE.CylinderGeometry(1.6, 2.2, H, 6), glass);
  core.position.y = H / 2; g.add(core);
  // spire
  const spire = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.45, H * 0.36, 8), MAT.gold());
  spire.position.y = H + H * 0.17; g.add(spire);
  return { group: g, height: H, foot: 6 };
}

// برج العرب — sail-shaped tower (curved mast + billowing sail face).
function lmBurjAlArab(H = 24) {
  const g = new THREE.Group();
  const white = MAT.white();
  // leaning mast (curved front edge approximated by stacked leaning boxes)
  const segs = 12, segH = H / segs;
  for (let i = 0; i < segs; i++) {
    const t = i / segs;
    const w = THREE.MathUtils.lerp(5.5, 1.2, t);
    const seg = new THREE.Mesh(new THREE.BoxGeometry(w, segH * 1.04, 1.4), MAT.glassDark());
    seg.position.set(0, segH * i + segH / 2, THREE.MathUtils.lerp(0, -2.2, t));
    g.add(seg);
  }
  // sail membrane — a tall curved white face
  const sailShape = new THREE.Shape();
  sailShape.moveTo(0, 0); sailShape.quadraticCurveTo(6.5, H * 0.5, 0.4, H);
  sailShape.lineTo(0, 0);
  const sail = new THREE.Mesh(new THREE.ShapeGeometry(sailShape, 16), white);
  sail.position.set(-2.8, 0, 0); sail.rotation.y = Math.PI / 2;
  sail.material.side = THREE.DoubleSide;
  g.add(sail);
  const sail2 = sail.clone(); sail2.position.x = 2.8; g.add(sail2);
  // helipad ring near the top
  const heli = new THREE.Mesh(new THREE.TorusGeometry(1.6, 0.18, 8, 20), MAT.gold());
  heli.rotation.x = Math.PI / 2; heli.position.y = H * 0.92; g.add(heli);
  return { group: g, height: H, foot: 5 };
}

// نخلة جميرا — a giant palm tree landmark.
function lmPalm(H = 16) {
  const g = new THREE.Group();
  const trunkH = H * 0.7;
  const trunk = new THREE.Mesh(new THREE.CylinderGeometry(0.7, 1.1, trunkH, 10), MAT.trunk());
  trunk.position.y = trunkH / 2; trunk.rotation.z = 0.05; g.add(trunk);
  const frondMat = MAT.frond();
  const fronds = 9;
  for (let i = 0; i < fronds; i++) {
    const ang = i * (Math.PI * 2 / fronds);
    const frond = new THREE.Mesh(new THREE.ConeGeometry(0.7, H * 0.55, 4), frondMat);
    frond.position.set(Math.cos(ang) * 1.6, trunkH + 0.4, Math.sin(ang) * 1.6);
    frond.rotation.z = Math.PI / 2.4 * Math.cos(ang);
    frond.rotation.x = Math.PI / 2.4 * Math.sin(ang);
    g.add(frond);
  }
  // crown
  const crown = new THREE.Mesh(new THREE.SphereGeometry(1.0, 10, 10), frondMat);
  crown.position.y = trunkH + 0.3; g.add(crown);
  return { group: g, height: H, foot: 3.5 };
}

// دبي مارينا — twin curved glass towers of differing heights.
function lmMarinaTowers(H = 20) {
  const g = new THREE.Group();
  const mk = (x, h, r) => {
    const t = new THREE.Mesh(new THREE.CylinderGeometry(r, r * 1.15, h, 18), MAT.glass());
    t.position.set(x, h / 2, 0); g.add(t);
    const cap = new THREE.Mesh(new THREE.ConeGeometry(r, r * 1.6, 18), MAT.glassDark());
    cap.position.set(x, h + r * 0.8, 0); g.add(cap);
  };
  mk(-2.4, H, 1.7);
  mk(2.4, H * 0.78, 1.4);
  return { group: g, height: H, foot: 4.5 };
}

// وسط مدينة دبي — stepped (setback) glass skyscraper.
function lmSteppedTower(H = 28) {
  const g = new THREE.Group();
  const glass = MAT.glass();
  const steps = 5;
  for (let i = 0; i < steps; i++) {
    const t = i / steps;
    const w = THREE.MathUtils.lerp(7, 2.4, t);
    const h = H / steps;
    const box = new THREE.Mesh(new THREE.BoxGeometry(w, h * 1.02, w), glass);
    box.position.y = h * i + h / 2; box.rotation.y = t * 0.25; g.add(box);
  }
  const antenna = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.2, H * 0.2, 6), MAT.gold());
  antenna.position.y = H + H * 0.1; g.add(antenna);
  return { group: g, height: H, foot: 4.5 };
}

// ديرة — بيت تراثي ببراجيل (wind towers) من دبي القديمة.
function lmWindTower(H = 9) {
  const g = new THREE.Group();
  const sand = new THREE.MeshStandardMaterial({ color: 0xd9c3a0, roughness: 0.9 });
  const capMat = new THREE.MeshStandardMaterial({ color: 0xb89b72, roughness: 0.9 });
  const base = new THREE.Mesh(new THREE.BoxGeometry(6, H * 0.7, 6), sand);
  base.position.y = H * 0.35; g.add(base);
  const towerH = H * 0.5;
  for (const [x, z] of [[-2, -2], [2, -2], [-2, 2], [2, 2]]) {
    const t = new THREE.Mesh(new THREE.BoxGeometry(1.4, towerH, 1.4), sand);
    t.position.set(x, H * 0.7 + towerH / 2, z); g.add(t);
    const cap = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.22, 1.7), capMat);
    cap.position.set(x, H * 0.7 + towerH, z); g.add(cap);
  }
  const door = new THREE.Mesh(new THREE.BoxGeometry(1.2, H * 0.4, 0.2),
    new THREE.MeshStandardMaterial({ color: 0x5b4636 }));
  door.position.set(0, H * 0.2, 3.05); g.add(door);
  return { group: g, height: H * 1.2 + 1, foot: 3.2 };
}

// بر دبي — مسجد بقبة ومئذنة.
function lmMosque(H = 9) {
  const g = new THREE.Group();
  const wall = new THREE.MeshStandardMaterial({ color: 0xf3ead7, roughness: 0.85 });
  const hall = new THREE.Mesh(new THREE.BoxGeometry(6, H * 0.6, 6), wall);
  hall.position.y = H * 0.3; g.add(hall);
  const dome = new THREE.Mesh(
    new THREE.SphereGeometry(2.4, 18, 12, 0, Math.PI * 2, 0, Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0xc8a24a, metalness: 0.5, roughness: 0.3 }));
  dome.position.y = H * 0.6; g.add(dome);
  const finial = new THREE.Mesh(new THREE.SphereGeometry(0.3, 8, 8), MAT.gold());
  finial.position.y = H * 0.6 + 2.7; g.add(finial);
  const minH = H * 1.4;
  const min = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.62, minH, 12), wall);
  min.position.set(4, minH / 2, -4); g.add(min);
  const minTop = new THREE.Mesh(new THREE.ConeGeometry(0.72, 1.4, 12), MAT.gold());
  minTop.position.set(4, minH + 0.7, -4); g.add(minTop);
  return { group: g, height: minH + 1.4, foot: 3.4 };
}

// الكرامة — عمارة سكنية ملوّنة بشرفات.
function lmKaramaBlock(H = 14) {
  const g = new THREE.Group();
  const body = new THREE.Mesh(new THREE.BoxGeometry(7, H, 6),
    new THREE.MeshStandardMaterial({ color: 0xe8d6b3, roughness: 0.85 }));
  body.position.y = H / 2; g.add(body);
  const stripe = [0x3b82f6, 0xef4444, 0x22c55e, 0xf59e0b];
  const floors = 4;
  for (let i = 0; i < floors; i++) {
    const y = (i + 0.6) * (H / floors);
    const balcony = new THREE.Mesh(new THREE.BoxGeometry(7.2, 0.4, 0.3),
      new THREE.MeshStandardMaterial({ color: stripe[i % 4] }));
    balcony.position.set(0, y, 3.05); g.add(balcony);
  }
  return { group: g, height: H, foot: 3.6 };
}

// القوز — مستودع فني بسقف منشاري وجدارية.
function lmWarehouse(H = 14) {
  const g = new THREE.Group();
  const wall = new THREE.MeshStandardMaterial({ color: 0xb9c2cc, roughness: 0.8, metalness: 0.2 });
  const body = new THREE.Mesh(new THREE.BoxGeometry(8, H * 0.6, 7), wall);
  body.position.y = H * 0.3; g.add(body);
  for (let i = -2; i <= 2; i++) {
    const tooth = new THREE.Mesh(new THREE.BoxGeometry(1.4, 1.6, 7), wall);
    tooth.position.set(i * 1.6, H * 0.6 + 0.7, 0); tooth.rotation.z = 0.5; g.add(tooth);
  }
  const mural = new THREE.Mesh(new THREE.BoxGeometry(8.1, 2, 0.1),
    new THREE.MeshBasicMaterial({ color: 0xec4899 }));
  mural.position.set(0, H * 0.3, 3.55); g.add(mural);
  return { group: g, height: H, foot: 4.2 };
}

// الخليج التجاري — برج زجاجي ملتوي (twist tower).
function lmTwistTower(H = 26) {
  const g = new THREE.Group();
  const glass = MAT.glass();
  const floors = 22, fh = H / floors;
  for (let i = 0; i < floors; i++) {
    const slab = new THREE.Mesh(new THREE.BoxGeometry(5, fh * 1.02, 5), glass);
    slab.position.y = fh * i + fh / 2; slab.rotation.y = i * 0.09; g.add(slab);
  }
  return { group: g, height: H, foot: 3.8 };
}

const ICONIC = {
  deira: lmWindTower,
  bur_dubai: lmMosque,
  karama: lmKaramaBlock,
  al_quoz: lmWarehouse,
  business_bay: lmTwistTower,
  dubai_marina: lmMarinaTowers,
  downtown_dubai: lmSteppedTower,
  jbr: lmBurjAlArab,
  palm_jumeirah: lmPalm,
  burj_khalifa: lmBurjKhalifa,
};

// Map a feature's `open` directive to a click handler using the global
// window.* CRM helpers defined in main.js (resolved lazily at call time).
function makeFeatureAction(open, locked, level) {
  return () => {
    if (locked) {
      if (window.notify) window.notify(`🔒 يفتح عند المستوى ${level}`, 'info');
      return;
    }
    if (!open) return;
    if (open.startsWith('openCRM:')) { window.openCRM?.(open.split(':')[1] || ''); return; }
    if (open === 'openLeaderboard') { window.openLeaderboard?.(); return; }
    if (open === 'openBreakRoom') { window.openBreakRoom?.(); return; }
    window.openCRM?.('');
  };
}

// ── helpers ──────────────────────────────────────────────────
function buildZoneMarker(scene, x, y, z, color, label) {
  if (window.gameT) label = window.gameT(label);
  const ring = new THREE.Mesh(
    new THREE.RingGeometry(0.8, 1.0, 32),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.55, side: THREE.DoubleSide }),
  );
  ring.rotation.x = -Math.PI / 2;
  ring.position.set(x, y + 0.02, z);
  scene.add(ring);
  const pillar = new THREE.Mesh(
    new THREE.CylinderGeometry(0.05, 0.4, 3, 12, 1, true),
    new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.25, side: THREE.DoubleSide }),
  );
  pillar.position.set(x, y + 1.5, z);
  scene.add(pillar);
  scene.add(makeLabel(label, x, y + 3.2, z, 4));
  return ring;
}

function addMerged(scene, geos, material, { receive = false, cast = false } = {}) {
  if (!geos.length) return null;
  const merged = mergeGeometries(geos, false);
  geos.forEach(g => g.dispose());
  const mesh = new THREE.Mesh(merged, material);
  mesh.receiveShadow = receive;
  mesh.castShadow = cast;
  scene.add(mesh);
  return mesh;
}
function countBits(m) { let d = 0; while (m) { d += m & 1; m >>= 1; } return d; }

// Floating text label (canvas → sprite). worldY = height above ground.
function makeLabel(text, x, worldY, z, worldWidth = 16, dim = false) {
  if (window.gameT) text = window.gameT(text);
  const canvas = document.createElement('canvas');
  canvas.width = 512; canvas.height = 128;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = dim ? 'rgba(15,18,30,0.75)' : 'rgba(15,18,30,0.85)';
  roundRect(ctx, 8, 8, 496, 112, 24); ctx.fill();
  ctx.strokeStyle = dim ? 'rgba(100,116,139,0.7)' : 'rgba(212,168,71,0.7)'; ctx.lineWidth = 4;
  roundRect(ctx, 8, 8, 496, 112, 24); ctx.stroke();
  ctx.font = 'bold 52px Cairo, sans-serif';
  ctx.fillStyle = dim ? '#94a3b8' : '#F4C962'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(text, 256, 68);
  const tex = new THREE.CanvasTexture(canvas);
  tex.anisotropy = 4;
  const mat = new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false });
  const sprite = new THREE.Sprite(mat);
  sprite.position.set(x, worldY, z);
  sprite.scale.set(worldWidth, worldWidth * 0.25, 1);
  return sprite;
}
function roundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}
