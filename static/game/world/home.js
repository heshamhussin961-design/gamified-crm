import * as THREE from 'three';
import { loadGLB } from '../engine/assets.js?v=3.2.5';

export async function buildHome(scene, { colliders = [], zones = [], onStatus = () => {} } = {}) {
  onStatus('تأثيث البيت...');
  
  // Floor (wood)
  const floorMat = new THREE.MeshStandardMaterial({ color: 0x6e5235, roughness: 0.85 });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(16, 12), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  scene.add(floor);

  // Outer walls (colliders)
  const wallMat = new THREE.MeshStandardMaterial({ color: 0xc4b59f, roughness: 0.95 });
  const wallH = 3.2;
  const makeWall = (w, d, x, z) => {
    const wall = new THREE.Mesh(new THREE.BoxGeometry(w, wallH, d), wallMat);
    wall.position.set(x, wallH / 2, z);
    wall.receiveShadow = true; wall.castShadow = true;
    scene.add(wall);
    colliders.push(new THREE.Box3().setFromObject(wall));
  };
  
  makeWall(16, 0.15, 0, -6);
  makeWall(16, 0.15, 0, 6);
  makeWall(0.15, 12, -8, 0);
  makeWall(0.15, 4, 8, -4);
  makeWall(0.15, 4, 8, 4);
  makeWall(0.15, 8, 0, -2); // Apartment divider wall

  // Warm cozy ceiling lights (increased intensity for physical correctness)
  const lamp1 = new THREE.PointLight(0xffd09a, 15, 12, 1.5);
  lamp1.position.set(-4, 2.5, -3);
  scene.add(lamp1);
  const lamp2 = new THREE.PointLight(0xffd09a, 10, 12, 1.5);
  lamp2.position.set(2, 2.5, 3);
  scene.add(lamp2);

  // Soft ambient & hemisphere light to fix darkness inside the apartment
  const ambient = new THREE.AmbientLight(0xffffff, 0.85);
  scene.add(ambient);
  const hemi = new THREE.HemisphereLight(0xffeeb1, 0x2c1f10, 0.5);
  scene.add(hemi);

  // A soft directional light (overhead window/ceiling glow) to give nice shape definition
  const dirLight = new THREE.DirectionalLight(0xffeed1, 0.75);
  dirLight.position.set(-3, 6, 2);
  scene.add(dirLight);

  // Furniture load
  const [bedG, nsG, lampG, bookcaseG, fridgeG, cabG, sofaG, tvG] = await Promise.all([
    loadGLB('furniture/bedDouble.glb').catch(() => null),
    loadGLB('furniture/cabinetBedDrawerTable.glb').catch(() => null),
    loadGLB('furniture/lampSquareTable.glb').catch(() => null),
    loadGLB('furniture/bookcaseClosed.glb').catch(() => null),
    loadGLB('furniture/kitchenFridge.glb').catch(() => null),
    loadGLB('furniture/kitchenCabinet.glb').catch(() => null),
    loadGLB('furniture/loungeSofa.glb').catch(() => null),
    loadGLB('furniture/cabinetTelevision.glb').catch(() => null),
  ]);

  const placeItem = (gltf, scale, pos, rotY) => {
    if (!gltf) return;
    const mesh = gltf.scene.clone(true);
    mesh.scale.setScalar(scale);
    mesh.position.copy(pos);
    mesh.rotation.y = rotY;
    mesh.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
    scene.add(mesh);
    colliders.push(new THREE.Box3().setFromObject(mesh));
  };

  placeItem(bedG, 2.5, new THREE.Vector3(-5, 0, -4), Math.PI / 2);
  placeItem(nsG, 2.5, new THREE.Vector3(-7, 0, -3.2), 0);
  if (lampG) {
    const lamp = lampG.scene.clone(true);
    lamp.scale.setScalar(2.5);
    lamp.position.set(-7, 1.0, -3.2);
    scene.add(lamp);
  }
  placeItem(bookcaseG, 2.5, new THREE.Vector3(-7.5, 0, 0.5), Math.PI / 2);
  placeItem(fridgeG, 2.5, new THREE.Vector3(7, 0, -4), -Math.PI / 2);
  placeItem(cabG, 2.5, new THREE.Vector3(4.5, 0, -5.5), 0);
  placeItem(sofaG, 2.5, new THREE.Vector3(0, 0, 3.8), Math.PI);
  placeItem(tvG, 2.5, new THREE.Vector3(0, 0, 5.7), 0);

  // ═══════════ تشطيب الشقة: سقف + ديكور ═══════════
  // السقف: بيتعمل بـ BackSide عشان يبان من جوّه (تحت) بس،
  // فالكاميرا الفوقانية تفضل تشوف الأوضة من غير ما يحجبها السقف.
  const ceilMat = new THREE.MeshStandardMaterial({ color: 0xefe7d8, roughness: 1, side: THREE.BackSide });
  const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(16, 12), ceilMat);
  ceiling.rotation.x = -Math.PI / 2;
  ceiling.position.y = wallH;
  ceiling.castShadow = false; ceiling.receiveShadow = true;
  scene.add(ceiling);

  // وحدات إضاءة في السقف (تبان من تحت) فوق نقاط النور الموجودة
  const fixtureMat = new THREE.MeshStandardMaterial({ color: 0xfff4d6, emissive: 0xffd9a0, emissiveIntensity: 0.9, roughness: 0.5 });
  [[-4, -3], [2, 3]].forEach(([fx, fz]) => {
    const fixture = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 0.08, 24), fixtureMat);
    fixture.position.set(fx, wallH - 0.06, fz);
    scene.add(fixture);
  });

  // سجادة تحت الكنبة
  const rug = new THREE.Mesh(
    new THREE.BoxGeometry(4.6, 0.04, 3.2),
    new THREE.MeshStandardMaterial({ color: 0x8a4b3a, roughness: 0.95 })
  );
  rug.position.set(0, 0.02, 3.6); rug.receiveShadow = true;
  scene.add(rug);

  // نباتات الزينة (أصيص + ورق)
  const addPlant = (x, z) => {
    const pot = new THREE.Mesh(
      new THREE.CylinderGeometry(0.26, 0.18, 0.45, 16),
      new THREE.MeshStandardMaterial({ color: 0xb5651d, roughness: 0.85 })
    );
    pot.position.set(x, 0.22, z); pot.castShadow = true;
    const leaves = new THREE.Mesh(
      new THREE.SphereGeometry(0.5, 16, 16),
      new THREE.MeshStandardMaterial({ color: 0x2e8b57, roughness: 0.9 })
    );
    leaves.position.set(x, 0.65, z); leaves.castShadow = true;
    scene.add(pot);
    scene.add(leaves);
  };
  addPlant(-7.2, 5.2);
  addPlant(7.2, 5.2);

  // ═══════════ باب الشقة ═══════════
  // الفتحة الأصلية 4م واسعة؛ نضيّقها بقطعتين حيطة ونسيب فتحة 2م في النص
  // (من z=-1 لـ z=1) للباب اللي بيتفتح لوحده لما اللاعب يقرّب.
  makeWall(0.15, 1, 8, -1.5);   // filler z -2..-1
  makeWall(0.15, 1, 8, 1.5);    // filler z  1..2
  const aptDoor = buildDoor(scene, 8, -1, 'z', 2, 1);

  // Doorway exit to work — ماركر المنطقة جوّه الباب بالظبط
  const doorRing = buildZoneMarker(scene, 8, 0, 0, 0xf59e0b, '🚪 الذهاب للعمل');
  zones.push({
    name: 'go_to_work',
    position: new THREE.Vector3(8, 0, 0),
    radius: 2,
    label: 'الذهاب للعمل',
    ring: doorRing,
  });

  onStatus('done');
  return {
    playerStart: { x: -4, y: 0, z: -3, ry: Math.PI / 2 },
    cameraDistance: 6,        // كاميرا أقرب جوّه الشقة الصغيرة
    // يتفتح الباب أوتوماتيك لما اللاعب يقرّب من الفتحة
    onFrame: (dt, p) => {
      const near = (p.x - 8) ** 2 + p.z ** 2 < 16;   // ~4م
      const goal = near ? aptDoor.openMax : 0;
      aptDoor.open += (goal - aptDoor.open) * Math.min(1, dt * 6);
      aptDoor.hinge.rotation.y = aptDoor.open;
    },
  };
}

// ── باب خشبي على مفصلة (يستخدمه البيت والمكتب) ──
// cx,cz = موضع المفصلة · along = 'x'|'z' محور امتداد الباب · len = عرض الفتحة
// swing = اتجاه الفتح (±1). بيرجّع { hinge, open, openMax }.
export function buildDoor(scene, cx, cz, along, len, swing = 1) {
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

  const canvas = document.createElement('canvas');
  canvas.width = 256; canvas.height = 64;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = 'rgba(15,18,30,0.85)';
  if (ctx.roundRect) { ctx.beginPath(); ctx.roundRect(0, 0, 256, 64, 12); ctx.fill(); }
  else ctx.fillRect(0, 0, 256, 64);
  ctx.fillStyle = '#D4A847';
  ctx.font = 'bold 22px Cairo, sans-serif';
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.fillText(label, 128, 32);

  const tex = new THREE.CanvasTexture(canvas);
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false }));
  sprite.position.set(x, y + 3.2, z);
  sprite.scale.set(2.2, 0.55, 1);
  scene.add(sprite);

  return ring;
}