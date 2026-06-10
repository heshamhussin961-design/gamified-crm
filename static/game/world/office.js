import * as THREE from 'three';
import { loadGLB } from '../engine/assets.js?v=3.2.5';

export async function buildOffice(scene, { colliders = [], zones = [], onStatus = () => {}, accessToken = '' } = {}) {
  onStatus('تجهيز المكتب الرئيسي...');

  // Floor (polished gray stone)
  const floorMat = new THREE.MeshStandardMaterial({ color: 0x414856, roughness: 0.3, metalness: 0.4 });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 30), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  // Floor grid helper for aesthetics
  const grid = new THREE.GridHelper(40, 20, 0x1e293b, 0x1e293b);
  grid.position.y = 0.005;
  grid.material.opacity = 0.35;
  grid.material.transparent = true;
  scene.add(grid);

  // Walls (colliders)
  const wallMat = new THREE.MeshStandardMaterial({ color: 0x8ba2b8, roughness: 0.95 });
  const wallH = 3.5;
  const makeWall = (w, d, x, z) => {
    const wall = new THREE.Mesh(new THREE.BoxGeometry(w, wallH, d), wallMat);
    wall.position.set(x, wallH / 2, z);
    wall.receiveShadow = true; wall.castShadow = true;
    scene.add(wall);
    colliders.push(new THREE.Box3().setFromObject(wall));
  };

  makeWall(40, 0.2, 0, -15); // Back
  makeWall(0.2, 30, -20, 0); // Left
  makeWall(0.2, 30, 20, 0);  // Right
  // South wall split — نضيّق الفتحة لـ2م للباب
  makeWall(19, 0.2, -10.5, 15);  // x -20..-1
  makeWall(19, 0.2, 10.5, 15);   // x  1..20
  const exitDoor = buildDoor(scene, -1, 15, 'x', 2, -1);  // باب الخروج للمدينة

  // ── سقف المكتب (BackSide عشان الكاميرا الفوقانية تفضل تشوف جوّه) ──
  const ceilMat = new THREE.MeshStandardMaterial({ color: 0xdfe6ee, roughness: 1, side: THREE.BackSide });
  const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(40, 30), ceilMat);
  ceiling.rotation.x = -Math.PI / 2; ceiling.position.y = wallH;
  ceiling.receiveShadow = true; scene.add(ceiling);
  const panelMat = new THREE.MeshStandardMaterial({ color: 0xffffff, emissive: 0xdfe9ff, emissiveIntensity: 0.8, roughness: 0.6 });
  for (let gx = -14; gx <= 14; gx += 7) {
    for (let gz = -10; gz <= 10; gz += 10) {
      const pnl = new THREE.Mesh(new THREE.BoxGeometry(2.4, 0.06, 1.0), panelMat);
      pnl.position.set(gx, wallH - 0.05, gz); scene.add(pnl);
    }
  }

  // Fluorescent lights
  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  const sun = new THREE.DirectionalLight(0xfff6e0, 0.85);
  sun.position.set(15, 20, 10);
  sun.castShadow = true;
  scene.add(sun);

  // Ceiling Fan
  const fanGltf = await loadGLB('furniture/ceilingFan.glb').catch(() => null);
  let fanMesh = null;
  if (fanGltf) {
    fanMesh = fanGltf.scene.clone(true);
    fanMesh.scale.setScalar(3);
    fanMesh.position.set(0, 3.4, 0);
    scene.add(fanMesh);
  }

  // Load furniture GLBs
  const [desk, monitor, keyboard, chair, bookcase] = await Promise.all([
    loadGLB('furniture/desk.glb').catch(() => null),
    loadGLB('furniture/computerScreen.glb').catch(() => null),
    loadGLB('furniture/computerKeyboard.glb').catch(() => null),
    loadGLB('furniture/chairDesk.glb').catch(() => null),
    loadGLB('furniture/bookcaseClosed.glb').catch(() => null),
  ]);

  // Determine active desks based on team size
  let deskCount = 20;
  try {
    const lb = await fetch('/api/leaderboard?limit=100', {
      headers: { 'Authorization': 'Bearer ' + accessToken, 'X-Requested-With': 'XMLHttpRequest' }
    }).then(r => r.json());
    const arr = lb.leaderboard || lb.data || lb || [];
    if (arr.length > 0) deskCount = Math.max(1, Math.min(48, arr.length));
  } catch (e) {
    // keep 20
  }

  // Desk grids setup dynamically based on deskCount
  const deskPositions = [];
  const desksPerCol = 4;
  const numCols = Math.ceil(deskCount / desksPerCol);
  const cols = [];
  if (numCols <= 1) {
    cols.push(0);
  } else {
    const minX = -16;
    const maxX = 16;
    const step = (maxX - minX) / (numCols - 1);
    for (let i = 0; i < numCols; i++) {
      cols.push(minX + i * step);
    }
  }

  for (const x of cols) {
    deskPositions.push({ x, z: -9, rot: 0 });
    deskPositions.push({ x, z: -4, rot: 0 });
    deskPositions.push({ x, z: 4, rot: Math.PI });
    deskPositions.push({ x, z: 9, rot: Math.PI });
  }

  // نقيس سطح المكتب مرة واحدة عشان نركّب الشاشة والكيبورد عليه (مش طايرين)
  const DESK_SCALE = 2.4;
  let deskTop = 1.15;
  if (desk) {
    const d0 = desk.scene.clone(true); d0.scale.setScalar(DESK_SCALE);
    d0.updateWorldMatrix(true, true);
    deskTop = new THREE.Box3().setFromObject(d0).max.y || deskTop;
  }

  for (const pos of deskPositions.slice(0, deskCount)) {
    const facing = pos.rot === 0 ? -1 : 1;
    if (desk) {
      const d = desk.scene.clone(true);
      d.scale.setScalar(DESK_SCALE);
      d.position.set(pos.x, 0, pos.z);
      d.rotation.y = pos.rot;
      d.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
      scene.add(d);
      colliders.push(new THREE.Box3().setFromObject(d));
    }
    if (keyboard) {
      const k = keyboard.scene.clone(true);
      k.scale.setScalar(DESK_SCALE);
      k.position.set(pos.x, deskTop, pos.z + facing * 0.35);
      k.rotation.y = pos.rot;
      scene.add(k);
    }
    if (monitor) {
      const m = monitor.scene.clone(true);
      m.scale.setScalar(DESK_SCALE);
      m.position.set(pos.x, deskTop, pos.z + facing * 0.9);
      m.rotation.y = pos.rot;
      scene.add(m);
    }
    if (chair) {
      const c = chair.scene.clone(true);
      c.scale.setScalar(DESK_SCALE);
      c.position.set(pos.x, 0, pos.z - facing * 1.1);
      c.rotation.y = pos.rot + Math.PI;
      scene.add(c);
      colliders.push(new THREE.Box3().setFromObject(c));
    }
  }

  // Bookcases along the wall
  if (bookcase) {
    for (let i = -3; i <= 3; i++) {
      const b = bookcase.scene.clone(true);
      b.scale.setScalar(2.4);
      b.position.set(i * 5, 0, -14.4);
      scene.add(b);
      colliders.push(new THREE.Box3().setFromObject(b));
    }
  }

  // ── Decor: plants, water cooler, wall clock, whiteboard, coffee ──
  // Potted plant (clay pot + layered foliage) — placed in the corners.
  const makePlant = (x, z) => {
    const g = new THREE.Group();
    const pot = new THREE.Mesh(
      new THREE.CylinderGeometry(0.32, 0.24, 0.5, 12),
      new THREE.MeshStandardMaterial({ color: 0xb45309, roughness: 0.9 }));
    pot.position.y = 0.25; pot.castShadow = true; g.add(pot);
    const foliageMat = new THREE.MeshStandardMaterial({ color: 0x2f9e44, roughness: 0.8 });
    for (const [ry, sc] of [[0.95, 0.55], [1.35, 0.42], [1.7, 0.28]]) {
      const leaf = new THREE.Mesh(new THREE.ConeGeometry(sc, 0.7, 8), foliageMat);
      leaf.position.y = ry; leaf.castShadow = true; g.add(leaf);
    }
    g.position.set(x, 0, z);
    scene.add(g);
    colliders.push(new THREE.Box3(
      new THREE.Vector3(x - 0.4, 0, z - 0.4), new THREE.Vector3(x + 0.4, 2, z + 0.4)));
  };
  makePlant(-18.5, -13.5); makePlant(18.5, -13.5);
  makePlant(-18.5, 13.5); makePlant(18.5, 13.5);

  // Water cooler (tank + bottle) by the break corner.
  {
    const g = new THREE.Group();
    const base = new THREE.Mesh(new THREE.BoxGeometry(0.7, 1.1, 0.6),
      new THREE.MeshStandardMaterial({ color: 0xe2e8f0, roughness: 0.5 }));
    base.position.y = 0.55; base.castShadow = true; g.add(base);
    const bottle = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 0.7, 16),
      new THREE.MeshStandardMaterial({ color: 0x60a5fa, transparent: true, opacity: 0.55, roughness: 0.1 }));
    bottle.position.y = 1.45; g.add(bottle);
    g.position.set(13, 0, 13.6);
    scene.add(g);
    colliders.push(new THREE.Box3(new THREE.Vector3(12.6, 0, 13.2), new THREE.Vector3(13.4, 1.9, 14)));
  }

  // Coffee machine on a small counter near the break zone.
  {
    const counter = new THREE.Mesh(new THREE.BoxGeometry(2.2, 0.9, 0.8),
      new THREE.MeshStandardMaterial({ color: 0x475569, roughness: 0.7 }));
    counter.position.set(17.5, 0.45, 13.6); counter.castShadow = true; scene.add(counter);
    const machine = new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.8, 0.6),
      new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.4, metalness: 0.3 }));
    machine.position.set(17.5, 1.3, 13.6); machine.castShadow = true; scene.add(machine);
    colliders.push(new THREE.Box3(new THREE.Vector3(16.4, 0, 13.2), new THREE.Vector3(18.6, 1.7, 14)));
  }

  // Wall clock on the back wall (rim + hour/minute hands).
  {
    const g = new THREE.Group();
    const face = new THREE.Mesh(new THREE.CylinderGeometry(0.7, 0.7, 0.08, 28),
      new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.6 }));
    face.rotation.x = Math.PI / 2; g.add(face);
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.7, 0.06, 8, 28),
      new THREE.MeshStandardMaterial({ color: 0x0f172a, roughness: 0.5 }));
    g.add(rim);
    const hMat = new THREE.MeshBasicMaterial({ color: 0x0f172a });
    const hour = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.35, 0.02), hMat);
    hour.position.set(0, 0.17, 0.06); g.add(hour);
    const min = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.5, 0.02), hMat);
    min.position.set(0.12, 0.2, 0.06); min.rotation.z = -0.6; g.add(min);
    g.position.set(0, 2.9, -14.7);
    scene.add(g);
  }

  // Whiteboard on the left wall (frame + surface + scribbles).
  {
    const frame = new THREE.Mesh(new THREE.BoxGeometry(0.1, 2, 3.4),
      new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.6 }));
    frame.position.set(-19.85, 2, 4); scene.add(frame);
    const board = new THREE.Mesh(new THREE.BoxGeometry(0.06, 1.7, 3.1),
      new THREE.MeshStandardMaterial({ color: 0xf8fafc, roughness: 0.35 }));
    board.position.set(-19.8, 2, 4); scene.add(board);
    for (const [zz, col, yy] of [[3.1, 0x2563eb, 2.4], [4.0, 0x16a34a, 1.9], [4.7, 0xdc2626, 2.2]]) {
      const line = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.08, 0.8),
        new THREE.MeshBasicMaterial({ color: col }));
      line.position.set(-19.76, yy, zz); scene.add(line);
    }
  }

  // ── Interact Zones ──
  const rCRM = buildZoneMarker(scene, -10, 0, 0, 0x3b82f6, '💼 افتح CRM');
  zones.push({ name: 'my_desk', position: new THREE.Vector3(-10, 0, 0), radius: 2, label: 'افتح CRM', action: () => window.openCRM('leads'), ring: rCRM });

  const rLB = buildZoneMarker(scene, 0, 0, -12, 0xf59e0b, '🏆 المتصدرون');
  zones.push({ name: 'leaderboard', position: new THREE.Vector3(0, 0, -12), radius: 2.5, label: 'لوحة المتصدرين', action: window.openLeaderboard, ring: rLB });

  const rBreak = buildZoneMarker(scene, 16, 0, 12, 0x22c55e, '☕ استراحة');
  zones.push({ name: 'break_room', position: new THREE.Vector3(16, 0, 12), radius: 2.5, label: 'استراحة', action: window.openBreakRoom, ring: rBreak });

  const rQuests = buildZoneMarker(scene, 10, 0, 0, 0x8b5cf6, '🎯 المهمات');
  zones.push({ name: 'quests', position: new THREE.Vector3(10, 0, 0), radius: 2, label: 'المهام', action: () => window.openCRM('quests'), ring: rQuests });

  const rSkills = buildZoneMarker(scene, -12, 0, -12, 0x16a34a, '🌳 المهارات');
  zones.push({ name: 'skills', position: new THREE.Vector3(-12, 0, -12), radius: 2.2, label: 'المهارات', action: () => window.openCRM('skills'), ring: rSkills });

  const rSeasons = buildZoneMarker(scene, 12, 0, -12, 0xec4899, '📅 المواسم');
  zones.push({ name: 'season', position: new THREE.Vector3(12, 0, -12), radius: 2.2, label: 'المواسم', action: () => window.openCRM('seasons'), ring: rSeasons });

  const rTrades = buildZoneMarker(scene, -16, 0, 12, 0x06b6d4, '🔁 المقايضات');
  zones.push({ name: 'trades', position: new THREE.Vector3(-16, 0, 12), radius: 2.2, label: 'المقايضات', action: () => window.openCRM('trades'), ring: rTrades });

  // 3. Exit to City
  const rHome = buildZoneMarker(scene, 0, 0, 15, 0xef4444, '🏠 العودة للمدينة');
  zones.push({ name: 'go_home', position: new THREE.Vector3(0, 0, 15), radius: 2.5, label: 'العودة للمدينة', action: () => window.__goHome(), ring: rHome });

  // ── Spawn NPCs ──
  const npcs = [];
  const spawnNpc = (name, role, x, z, emoji) => {
    const g = new THREE.Group();
    const body = new THREE.Mesh(
      new THREE.CapsuleGeometry(0.3, 0.9, 6, 12),
      new THREE.MeshStandardMaterial({ color: 0x94a3b8, roughness: 0.5 })
    );
    body.position.y = 0.9; body.castShadow = true; g.add(body);
    const head = new THREE.Mesh(
      new THREE.SphereGeometry(0.24, 16, 16),
      new THREE.MeshStandardMaterial({ color: 0xffe0b2, roughness: 0.6 })
    );
    head.position.y = 1.65; head.castShadow = true; g.add(head);
    
    // Label
    const canvas = document.createElement('canvas');
    canvas.width = 256; canvas.height = 64;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = 'rgba(15,18,30,0.85)';
    if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(0, 0, 256, 64, 12); ctx.fill(); }
    else ctx.fillRect(0, 0, 256, 64);
    ctx.fillStyle = '#fff'; ctx.font = 'bold 20px system-ui'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(`${emoji} ${name}`, 128, 32);
    const labelSprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthTest: false }));
    labelSprite.position.y = 2.3; labelSprite.scale.set(1.8, 0.45, 1); g.add(labelSprite);

    g.position.set(x, 0, z);
    scene.add(g);

    // Interactive zone for conversations
    const ring = buildZoneMarker(scene, x, 0, z + 1.8, 0xe2e8f0, `🤖 كلم ${name}`);
    zones.push({
      name: `chat_${name.toLowerCase()}`,
      position: new THREE.Vector3(x, 0, z + 1.8),
      radius: 2.2,
      label: `تحدث مع ${name}`,
      ring,
      action: () => window.__openNpcChatWith(name, role)
    });

    g.scale.setScalar(1.2); // أطول شوية يتماشى مع اللاعب (~2.3م)
    npcs.push({ mesh: g, name, role, baseRot: 0, phase: Math.random() * Math.PI * 2 });
  };

  // Place corporate bot personalities at desks
  spawnNpc('يوسف', 'sales_agent', -7, -4, '👨‍💼');
  spawnNpc('سارة', 'recruitment_agent', 7, -4, '👩‍💼');
  spawnNpc('خالد', 'router_agent', 0, -9, '👨‍💻');

  // Minigame 1: Basketball Court Hoop
  const makeHoop = (x, z) => {
    const group = new THREE.Group();
    // Backboard & Stand
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.1, 4.5, 8), new THREE.MeshStandardMaterial({ color: 0x334155 }));
    pole.position.y = 2.25; group.add(pole);
    const board = new THREE.Mesh(new THREE.BoxGeometry(2, 1.2, 0.1), new THREE.MeshStandardMaterial({ color: 0xf8fafc }));
    board.position.set(0, 4.2, 0.1); group.add(board);
    // Rim
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.38, 0.04, 8, 24), new THREE.MeshBasicMaterial({ color: 0xea580c }));
    rim.rotation.x = Math.PI / 2;
    rim.position.set(0, 3.7, 0.5); group.add(rim);
    group.position.set(x, 0, z);
    scene.add(group);
    
    // Interact zone for Basketball shots
    const ring = buildZoneMarker(scene, x, 0, z + 2.5, 0xea580c, '🏀 العب كرة السلة');
    zones.push({
      name: 'basketball',
      position: new THREE.Vector3(x, 0, z + 2.5),
      radius: 2.0,
      label: 'العب كرة السلة',
      ring,
      action: () => window.__playMinigame('basketball')
    });
  };
  makeHoop(-18, -10);

  // Minigame 2: Darts Board
  const makeDarts = (x, z) => {
    const group = new THREE.Group();
    // Board
    const board = new THREE.Mesh(new THREE.CylinderGeometry(0.5, 0.5, 0.1, 32), new THREE.MeshStandardMaterial({ color: 0x1e293b }));
    board.rotation.x = Math.PI / 2;
    board.position.y = 2.0; group.add(board);
    // Bullseye red dot
    const bull = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 0.12, 16), new THREE.MeshBasicMaterial({ color: 0xef4444 }));
    bull.rotation.x = Math.PI / 2;
    bull.position.set(0, 2.0, 0.02); group.add(bull);
    group.position.set(x, 0, z);
    scene.add(group);

    // Interact zone for Darts
    const ring = buildZoneMarker(scene, x, 0, z + 2.0, 0x10b981, '🎯 العب دارتس');
    zones.push({
      name: 'darts',
      position: new THREE.Vector3(x, 0, z + 2.0),
      radius: 1.8,
      label: 'العب دارتس',
      ring,
      action: () => window.__playMinigame('darts')
    });
  };
  makeDarts(18, -10);

  onStatus('done');
  let tHero = 0;
  return {
    npcs,
    fanMesh,
    playerStart: { x: 0, y: 0, z: 13, ry: Math.PI },
    cameraDistance: 10,
    onFrame: (dt, p) => {
      tHero += dt;
      const nearDoor = (p.x) ** 2 + (p.z - 15) ** 2 < 16;
      exitDoor.open += ((nearDoor ? exitDoor.openMax : 0) - exitDoor.open) * Math.min(1, dt * 6);
      exitDoor.hinge.rotation.y = exitDoor.open;
      for (const n of npcs) {
        const m = n.mesh;
        m.position.y = Math.sin(tHero * 1.6 + n.phase) * 0.04;
        const dx = p.x - m.position.x, dz = p.z - m.position.z;
        const goal = (dx * dx + dz * dz) < 36 ? Math.atan2(dx, dz) : n.baseRot;
        let diff = goal - m.rotation.y;
        while (diff > Math.PI) diff -= Math.PI * 2;
        while (diff < -Math.PI) diff += Math.PI * 2;
        m.rotation.y += diff * Math.min(1, dt * 4);
      }
    },
  };
}

// ── باب خشبي على مفصلة (نسخة محلية للمكتب) ──
function buildDoor(scene, cx, cz, along, len, swing = 1) {
  const H = 2.6;
  const woodMat = new THREE.MeshStandardMaterial({ color: 0x7a4a25, roughness: 0.7, metalness: 0.05 });
  const frameMat = new THREE.MeshStandardMaterial({ color: 0x4a3520, roughness: 0.8 });
  const hinge = new THREE.Group();
  hinge.position.set(cx, 0, cz);
  const panel = new THREE.Mesh(
    new THREE.BoxGeometry(along === 'x' ? len * 0.96 : 0.08, H, along === 'x' ? 0.08 : len * 0.96),
    woodMat);
  if (along === 'x') panel.position.set(len / 2, H / 2, 0);
  else panel.position.set(0, H / 2, len / 2);
  panel.castShadow = true; panel.receiveShadow = true;
  hinge.add(panel);
  const handle = new THREE.Mesh(new THREE.SphereGeometry(0.08, 12, 12),
    new THREE.MeshStandardMaterial({ color: 0xd4af37, metalness: 0.9, roughness: 0.2 }));
  if (along === 'x') handle.position.set(len - 0.25, 1.05, 0.12);
  else handle.position.set(0.12, 1.05, len - 0.25);
  hinge.add(handle);
  scene.add(hinge);
  const ends = along === 'x' ? [[cx, cz], [cx + len, cz]] : [[cx, cz], [cx, cz + len]];
  ends.forEach(([px, pz]) => {
    const post = new THREE.Mesh(new THREE.BoxGeometry(0.22, H + 0.2, 0.22), frameMat);
    post.position.set(px, (H + 0.2) / 2, pz); post.castShadow = true; scene.add(post);
  });
  const lintel = new THREE.Mesh(
    new THREE.BoxGeometry(along === 'x' ? len + 0.3 : 0.3, 0.25, along === 'x' ? 0.3 : len + 0.3), frameMat);
  lintel.position.set(along === 'x' ? cx + len / 2 : cx, H + 0.1, along === 'x' ? cz : cz + len / 2);
  scene.add(lintel);
  return { hinge, open: 0, openMax: (Math.PI / 2.3) * swing };
}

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

  // Canvas label
  const canvas = document.createElement('canvas');
  canvas.width = 256; canvas.height = 64;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'rgba(15,18,30,0.85)';
  if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(0, 0, 256, 64, 12); ctx.fill(); }
  else ctx.fillRect(0, 0, 256, 64);
  ctx.fillStyle = '#D4A847'; ctx.font = 'bold 22px Cairo, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(label, 128, 32);

  const tex = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
  sprite.position.set(x, y + 3.2, z);
  sprite.scale.set(2.2, 0.55, 1);
  scene.add(sprite);

  return ring;
}
