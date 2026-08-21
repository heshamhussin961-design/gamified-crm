// ═══════════════════════════════════════════════════════════════
//  MAIN — AL SAEB Open-World City Engine
//  Controls player movement, scene transitions, driving, time, weather,
//  multiplayer sync, audio sound synthesis, and CRM widgets.
// ═══════════════════════════════════════════════════════════════
import * as THREE from 'three';
import { Quality } from './engine/quality.js?v=3.2.6';
import { onLoadProgress, loadGLB } from './engine/assets.js?v=3.2.6';
import { tintVehicle, prepVehicle } from './engine/agents.js?v=3.2.6';
import { buildCity } from './world/city.js?v=3.2.6';
import { buildHome } from './world/home.js?v=3.2.6';
import { buildOffice } from './world/office.js?v=3.2.6';
import { Input, WalkController, CarController, loadRiggedPlayer } from './player/controls.js?v=3.2.6';
import { FollowCamera } from './player/camera.js?v=3.2.6';
import { TimeCycle } from './engine/time.js?v=3.2.6';
import { WeatherSystem } from './engine/weather.js?v=3.2.6';
import { SoundSynth } from './engine/audio.js?v=3.2.6';
import { MultiplayerManager } from './engine/multiplayer.js?v=3.2.6';

// ── Global State ──
const State = {
  renderer: null, camera: null, clock: null,
  scenes: {}, currentScene: null, currentSceneName: '',
  player: null,
  cameraYaw: Math.PI, cameraPitch: -0.15,
  keys: {},
  joystick: { x: 0, y: 0, active: false },
  supabase: null, accessToken: null, me: null,
  activeZone: null,
  paused: false,
  inputEnabled: true,
  // Car / driving
  mode: 'walk', // 'walk' | 'drive'
  car: null,
  carController: null,
  trafficLights: [],
  gpsWaypoints: [],
  gpsCurrentIdx: 0,
  // Engine Helpers
  timeCycle: new TimeCycle(1200), // 20 minutes per full day cycle (slower, calmer)
  weather: new WeatherSystem(),
  audio: new SoundSynth(),
  multiplayer: null,
  particles: [],
  emote: null,
  customColor: parseInt(localStorage.getItem('alsaeb_color_3d') || '0x60a5fa'),
  // Selected vehicle (garage): model path + paint colour, shared to multiplayer.
  currentVehicleModel: 'vehicles/car1.glb',
  currentVehicleColor: 0xe63946,
};

const elStatus = document.getElementById('boot-status');
const elBar = document.getElementById('boot-bar');
const elLoading = document.getElementById('loading');

// ── Load Auth and Configurations ──
async function initAuth() {
  try {
    const cfg = await fetch('/api/config').then(r => r.json());
    State.supabase = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key, {
      auth: { persistSession: true, autoRefreshToken: true, storageKey: 'alsaeb-auth', storage: window.localStorage }
    });
    const { data: { session } } = await State.supabase.auth.getSession();
    if (!session) { location.href = '/agent'; return false; }
    State.accessToken = session.access_token;
    await refreshMe();
    setInterval(refreshMe, 30000);
    return true;
  } catch (e) {
    console.error('Auth initialization failed:', e);
    return false;
  }
}

async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: {
      'Authorization': 'Bearer ' + State.accessToken,
      'X-Requested-With': 'XMLHttpRequest',
      'Content-Type': 'application/json',
      ...(opts.headers || {})
    },
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.message || 'API error');
  return data.data || data;
}

async function refreshMe() {
  try {
    const r = await api('/api/me');
    // ⚠️ `first` مش تفصيلة. أول نداء `State.me` بيبقى فاضي، يعني
    // `prev.level || 1` = ١ — فأي موظف مستواه أعلى من ١ كان بيتحسب
    // «اتـرقّى» **في كل مرة يفتح اللعبة**: إشعار ترقية كاذب، وصوت،
    // ونداء `spawnConfetti(State.player.position)` والـplayer لسه
    // `null` وقت التحميل ⇒ TypeError بيوقّف باقي الدالة.
    // نفس الكلام على `xpDelta`: أول نداء كان بيحسب كل الـXP زيادة.
    const first = !State.me;
    const prev = State.me || {};
    const next = r.employee || r;
    const xpDelta = first ? 0 : (next.total_xp || 0) - (prev.total_xp || 0);
    const lvlUp = !first && (next.level || 1) > (prev.level || 1);

    State.me = next;
    renderHUD();

    if (xpDelta > 0 && State.player && State.currentScene) {
      spawnFloatingText('+' + xpDelta + ' XP', State.player.position, 0x3b82f6);
    }
    if (lvlUp) {
      window.notify('🎊 ترقيت للمستوى ' + next.level + '!', 'success');
      State.audio.playLevelUp();
      // اللاعب ممكن يكون لسه مش متحمّل (تبديل مشهد مثلاً)
      if (State.player && State.currentScene) {
        spawnConfetti(State.player.position, 0xfbbf24, 30);
      }
    }
  } catch (e) {
    console.error('Failed refreshing stats:', e);
  }
}

function renderHUD() {
  if (!State.me) return;
  const me = State.me;
  document.getElementById('hud-name').textContent = me.full_name || 'مجهول';
  document.getElementById('hud-title').textContent = me.title || '';
  document.getElementById('hud-level').textContent = 'مستوى ' + (me.level || 1);
  document.getElementById('hud-avatar').textContent = (me.full_name || '?').charAt(0).toUpperCase();
  document.getElementById('hud-coins').textContent = (me.syb_coins || 0).toLocaleString();
  
  const cur = me.current_xp || 0, need = me.xp_for_next || 1000;
  document.getElementById('xp-fill').style.width = Math.min(100, (cur / need) * 100) + '%';
  document.getElementById('xp-val').textContent = `${cur}/${need}`;
  
  const stam = me.stamina ?? 100;
  document.getElementById('stam-fill').style.width = stam + '%';
  document.getElementById('stam-val').textContent = stam;
}

// ── Floating Text & Particles ──
function spawnFloatingText(text, position, color = 0xfbbf24) {
  if (!State.currentScene) return;
  const canvas = document.createElement('canvas');
  canvas.width = 256; canvas.height = 64;
  const ctx = canvas.getContext('2d');
  ctx.font = 'bold 32px Cairo, sans-serif';
  ctx.fillStyle = '#' + color.toString(16).padStart(6, '0');
  ctx.strokeStyle = '#000';
  ctx.lineWidth = 4;
  ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  ctx.strokeText(text, 128, 32);
  ctx.fillText(text, 128, 32);
  
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthTest: false, transparent: true }));
  sprite.scale.set(2, 0.5, 1);
  sprite.position.copy(position);
  sprite.position.y += 2.0;
  State.currentScene.threeScene.add(sprite);
  State.particles.push({ mesh: sprite, vy: 1.5, ttl: 1.5, life: 0, type: 'float' });
}

function spawnConfetti(position, color = 0xfbbf24, count = 25) {
  if (!State.currentScene) return;
  const scene = State.currentScene.threeScene;
  for (let i = 0; i < count; i++) {
    const c = new THREE.Mesh(
      new THREE.PlaneGeometry(0.12, 0.22),
      new THREE.MeshBasicMaterial({
        color: i % 3 === 0 ? color : (i % 3 === 1 ? 0xef4444 : 0x22c55e),
        transparent: true,
        side: THREE.DoubleSide
      })
    );
    c.position.copy(position);
    c.position.y += 1.5;
    const angle = Math.random() * Math.PI * 2;
    const speed = 2 + Math.random() * 3;
    scene.add(c);
    State.particles.push({
      mesh: c,
      vx: Math.cos(angle) * speed * 0.5,
      vy: 3 + Math.random() * 2,
      vz: Math.sin(angle) * speed * 0.5,
      vrx: (Math.random() - 0.5) * 8,
      vry: (Math.random() - 0.5) * 8,
      ttl: 2.2, life: 0, type: 'confetti'
    });
  }
}

function updateParticles(dt) {
  for (let i = State.particles.length - 1; i >= 0; i--) {
    const p = State.particles[i];
    p.life += dt;
    if (p.life >= p.ttl) {
      if (p.mesh.parent) p.mesh.parent.remove(p.mesh);
      State.particles.splice(i, 1);
      continue;
    }
    if (p.type === 'float') {
      p.mesh.position.y += p.vy * dt;
      p.mesh.material.opacity = 1 - (p.life / p.ttl);
    } else if (p.type === 'confetti') {
      p.mesh.position.x += p.vx * dt;
      p.mesh.position.y += p.vy * dt;
      p.mesh.position.z += p.vz * dt;
      p.vy -= 9.8 * dt; // Gravity
      p.mesh.rotation.x += p.vrx * dt;
      p.mesh.rotation.y += p.vry * dt;
      if (p.mesh.material) p.mesh.material.opacity = Math.max(0, 1 - (p.life / p.ttl));
    }
  }
}

// ── Scene Switcher Manager ──
async function transitionTo(name, opts = {}) {
  const fade = document.getElementById('fade-overlay');
  const title = document.getElementById('scene-title');
  const titleT = document.getElementById('scene-title-text');
  const subT = document.getElementById('scene-sub-text');
  const badge = document.getElementById('scene-badge');

  fade.classList.add('show');
  State.audio.playBeep(260, 0.4, 0.03, 'triangle');
  await new Promise(r => setTimeout(r, 700));

  if (opts.title) {
    titleT.textContent = opts.title;
    subT.textContent = opts.subtitle || '';
    title.classList.add('show');
  }

  const nextScene = State.scenes[name];
  if (!nextScene) { console.error('Unknown scene:', name); return; }

  // Detach player from current scene and attach to new
  if (State.player) {
    if (State.player.parent) State.player.parent.remove(State.player);
    nextScene.threeScene.add(State.player);
    const start = nextScene.playerStart || { x: 0, y: 0, z: 0, ry: 0 };
    State.player.position.set(start.x, start.y, start.z);
    State.player.rotation.set(0, start.ry || 0, 0);
    State.cameraYaw = start.cameraYaw ?? Math.PI;
    State.cameraPitch = start.cameraPitch ?? -0.15;
  }

  // Update Colliders
  State.walkController.setColliders(nextScene.colliders);
  State.followCamera.setColliders(nextScene.colliders);
  if (State.carController) State.carController.setColliders(nextScene.colliders);

  // زوم الكاميرا يتظبط تلقائي حسب المكان (الشقة أقرب، المكتب والمدينة أوسع)
  if (State.followCamera && nextScene.cameraDistance) {
    State.followCamera.distance = nextScene.cameraDistance;
  }

  State.currentScene = nextScene;
  State.currentSceneName = name;
  if (badge) badge.textContent = nextScene.badge || '';

  // Setup time cycle environment references
  if (nextScene.sun && nextScene.ambient && nextScene.hemi) {
    State.timeCycle.setup(nextScene.threeScene, nextScene.sun, nextScene.ambient, nextScene.hemi);
  }

  // Set weather particles
  State.weather.setup(nextScene.threeScene);

  await new Promise(r => setTimeout(r, 400));
  fade.classList.remove('show');
  if (opts.title) {
    setTimeout(() => title.classList.remove('show'), 1200);
  }

  if (nextScene.onEnter) await nextScene.onEnter();
}

// ── Car Driving Controls ──
function enterCar(car) {
  if (!car || State.mode === 'drive') return;
  State.mode = 'drive';
  State.car = car;
  // العربية تيجي عند مكان اللاعب بالظبط عشان تبان دايماً تحته (مش بعيدة).
  if (State.player) {
    car.position.set(State.player.position.x, 0.16, State.player.position.z);
    car.rotation.y = State.player.rotation.y;
  }
  if (State.player) State.player.visible = false;
  // احسب منتصف العربية الحقيقي — نقطة ارتكاز الموديل ساعات تكون مزحلقة فالكاميرا تبان مايلة
  try {
    const box = new THREE.Box3().setFromObject(car);
    const center = box.getCenter(new THREE.Vector3());
    State.carCenterOffset = car.worldToLocal(center.clone());
    State.carCenterOffset.y = 0; // يهمنا الإزاحة الأفقية بس
  } catch (e) { State.carCenterOffset = null; }
  document.getElementById('gps-banner').style.display = 'block';
  document.getElementById('speedometer').style.display = 'block';
  document.getElementById('prompt').classList.remove('show');
  
  const ib = document.getElementById('interact-btn');
  ib.classList.remove('hidden');
  ib.querySelector('span:last-child').textContent = 'انزل';
  ib.querySelector('span:first-child').textContent = '🚪';
  
  State.activeZone = null;
  window.notify(document.body.classList.contains('is-mobile')
    ? '🚗 ركبت العربية — الجويستيك للقيادة وزرار 🚪 للنزول'
    : '🚗 ركبت العربية — WASD للقيادة، Space للنزول', 'success');
  State.audio.playCarZoom();
  State.audio.startEngine();
  State.cameraYaw = car.rotation.y;
}

function exitCar() {
  if (!State.car || State.mode !== 'drive') return;
  if (State.player) {
    const car = State.car;
    const sideOffset = new THREE.Vector3(2.5, 0, 0).applyEuler(car.rotation);
    State.player.position.copy(car.position).add(sideOffset);
    State.player.position.y = 0.16;
    State.player.rotation.set(0, car.rotation.y, 0);
    State.player.visible = true;
  }
  // خلّي منطقة الركوب تتحرك مع العربية المركونة عشان تقدر تركبها تاني في نفس المكان
  try {
    const cz = State.scenes.city.zones.find(z => z.name === 'enter_car');
    if (cz && State.car) {
      cz.position.copy(State.car.position);
      if (cz.ring) cz.ring.position.set(State.car.position.x, 0.02, State.car.position.z);
    }
  } catch (e) { /* ignore */ }
  State.mode = 'walk';
  State.audio.stopEngine();
  document.getElementById('gps-banner').style.display = 'none';
  document.getElementById('speedometer').style.display = 'none';
  
  const ib = document.getElementById('interact-btn');
  ib.classList.add('hidden');
  ib.querySelector('span:last-child').textContent = 'تفاعل';
  ib.querySelector('span:first-child').textContent = '✨';
  
  window.notify('🚶 نزلت من العربية', 'info');
}

function updateGPS() {
  if (State.mode !== 'drive' || !State.car || !State.gpsWaypoints.length) return;
  let idx = State.gpsCurrentIdx;
  if (idx >= State.gpsWaypoints.length) return;

  const car = State.car;
  const wp = State.gpsWaypoints[idx];
  const dx = wp.position.x - car.position.x;
  const dz = wp.position.z - car.position.z;
  const dist = Math.hypot(dx, dz);

  // Next waypoint threshold
  if (dist < 6.0 && idx < State.gpsWaypoints.length - 1) {
    State.gpsCurrentIdx++;
    return;
  }

  // Arrow calculations relative to car rotation
  const carHeading = car.rotation.y;
  const angleToWp = Math.atan2(dx, dz);
  let rel = angleToWp - carHeading;
  while (rel > Math.PI) rel -= Math.PI * 2;
  while (rel < -Math.PI) rel += Math.PI * 2;

  let arrow = '⬆️', text = wp.instruction;
  if (wp.turn === 'arrive') {
    arrow = '🅿️';
  } else if (Math.abs(rel) >= 0.4) {
    arrow = rel > 0 ? '➡️' : '⬅️';
  }

  document.getElementById('gps-arrow').textContent = arrow;
  document.getElementById('gps-text').textContent = text;
  document.getElementById('gps-distance').textContent = `المسافة: ${Math.round(dist)} م`;
}

// ── Interaction zone checker ──
function checkZoneProximity() {
  if (!State.player || !State.currentScene || State.paused) return;
  // وانت سايق مفيش تفاعل مع المناطق — يمنع ظهور "اضغط للركوب" وانت راكب أصلاً
  if (State.mode === 'drive') {
    if (State.activeZone) {
      State.activeZone = null;
      document.getElementById('prompt').classList.remove('show');
    }
    return;
  }
  let closest = null, closestDist = Infinity;
  const px = State.player.position.x, pz = State.player.position.z;
  const zones = State.currentScene.zones || [];

  for (const z of zones) {
    const d = Math.hypot(px - z.position.x, pz - z.position.z);
    if (d < z.radius && d < closestDist) {
      closest = z; closestDist = d;
    }
  }

  if (closest !== State.activeZone) {
    State.activeZone = closest;
    const prompt = document.getElementById('prompt');
    const interactBtn = document.getElementById('interact-btn');
    if (closest) {
      document.getElementById('prompt-action').textContent = closest.label;
      prompt.classList.add('show');
      interactBtn.classList.remove('hidden');
    } else {
      prompt.classList.remove('show');
      if (State.mode !== 'drive') interactBtn.classList.add('hidden');
    }
  }
}

// ── Interactive UI Bindings ──
window.closeModal = (id) => {
  document.getElementById(id).classList.remove('show');
  State.paused = false;
  if (id === 'crm-modal') document.getElementById('crm-iframe').src = 'about:blank';
  if (id === 'garage-modal' && typeof GaragePreview !== 'undefined') GaragePreview.hide();
  if (id === 'break-modal' && window.__breakInterval) {
    clearInterval(window.__breakInterval);
    window.__breakInterval = null;
  }
};

window.toggleMic = async () => {
  if (State.multiplayer) {
    await State.multiplayer.toggleMute();
  } else {
    window.notify('🔇 قنوات الاتصال بالشبكة غير جاهزة بعد', 'error');
  }
};

window.openCRM = (view = '') => {
  const iframe = document.getElementById('crm-iframe');
  iframe.src = '/agent' + (view ? '#' + view : '');
  document.getElementById('crm-modal-title').textContent = '💼 CRM';
  document.getElementById('crm-modal').classList.add('show');
  State.paused = true;
};

window.openLeaderboard = async () => {
  document.getElementById('lb-modal').classList.add('show');
  State.paused = true;
  const content = document.getElementById('lb-content');
  content.innerHTML = 'جاري التحميل...';
  try {
    const r = await api('/api/leaderboard?limit=10');
    const rows = r.leaderboard || r || [];
    if (!rows.length) {
      content.innerHTML = '<div style="text-align:center;color:#64748b;padding:30px">مفيش بيانات</div>';
      return;
    }
    content.innerHTML = rows.map((p, i) => {
      const medal = i === 0 ? '🥇' : i === 1 ? '🥈' : i === 2 ? '🥉' : `#${i + 1}`;
      const isMe = p.id === State.me?.id;
      return `<div style="display:flex;align-items:center;gap:12px;padding:10px 12px;border-radius:10px;margin-bottom:6px;background:${isMe ? 'rgba(212,168,71,0.15)' : 'rgba(15,23,42,0.4)'};border:1px solid ${isMe ? 'rgba(212,168,71,0.3)' : 'rgba(148,163,184,0.05)'}">
        <div style="font-size:18px;width:40px;text-align:center">${medal}</div>
        <div style="flex:1"><div style="font-weight:700;color:#f1f5f9">${p.full_name || p.name || 'مجهول'}</div><div style="font-size:11px;color:#94a3b8">Lv ${p.level || 1} — ${p.title || ''}</div></div>
        <div style="color:#D4A847;font-weight:800;font-variant-numeric:tabular-nums">${(p.total_xp || 0).toLocaleString()} XP</div>
      </div>`;
    }).join('');
  } catch (e) {
    content.innerHTML = '<div style="text-align:center;color:#ef4444;padding:30px">' + (e.message || 'فشل التحميل') + '</div>';
  }
};

window.openBreakRoom = () => {
  document.getElementById('break-modal').classList.add('show');
  State.paused = true;
  const status = document.getElementById('break-status');
  let secs = 0;
  status.textContent = 'جاري الشحن... +1 طاقة';
  window.__breakInterval = setInterval(async () => {
    secs++;
    status.textContent = `جاري الشحن (${secs}s) — اقترب من 100`;
    try {
      await api('/api/stamina/regen', { method: 'POST' });
      await refreshMe();
    } catch (e) {}
  }, 3000);
};

// ── Garage: choose / buy / live-swap the drivable city car ──
async function rebuildCityCar(model, colorHex) {
  const cityScene = State.scenes.city;
  if (!cityScene) return;
  const scene = cityScene.threeScene;
  const old = cityScene.car;
  let pos = null, rotY = -Math.PI / 2;
  if (old) { pos = old.position.clone(); rotY = old.rotation.y; scene.remove(old); }

  let car = null;
  if (model) {
    const gltf = await loadGLB(model).catch(() => null);
    if (gltf) {
      const m = gltf.scene.clone(true);
      // نفس مسار عربيات الشارع: تصحيح الاتجاه + حجم واقعي (~4.5م) + تأريض القاعدة.
      // قبل كده كان بيتعمل يدوي من غير تصحيح الاتجاه فعربية اللاعب كانت بتطلع مقلوبة.
      car = prepVehicle(m, 4.5);
    }
  }
  if (!car) {
    car = new THREE.Group();
    const body = new THREE.Mesh(new THREE.BoxGeometry(2, 0.9, 4.2),
      new THREE.MeshStandardMaterial({ color: 0xef4444, metalness: 0.8, roughness: 0.2 }));
    body.position.y = 0.7; body.castShadow = true; car.add(body);
    const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.7, 0.75, 2.2),
      new THREE.MeshStandardMaterial({ color: 0x222222, metalness: 0.5 }));
    cabin.position.set(0, 1.55, -0.3); cabin.castShadow = true; car.add(cabin);
  }
  if (colorHex != null) {
    const hex = typeof colorHex === 'string' ? parseInt(colorHex) : colorHex;
    if (!Number.isNaN(hex)) { tintVehicle(car, hex); State.currentVehicleColor = hex; }
  }
  if (model) State.currentVehicleModel = model;
  if (pos) {
    car.position.copy(pos);
  } else {
    // أول مرة: اركن العربية عند منطقة "ركوب السيارة" عشان تلاقيها قدامك مش عند نقطة الأصل
    const cz = cityScene.zones && cityScene.zones.find(z => z.name === 'enter_car');
    if (cz && cz.position) car.position.set(cz.position.x, 0, cz.position.z);
  }
  car.position.y = 0.16;
  car.rotation.y = rotY;
  car.visible = true;
  car.traverse(o => { o.visible = true; if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  scene.add(car);
  cityScene.car = car;
  if (State.mode === 'drive') State.car = car;
}

async function applySelectedVehicle() {
  try {
    const r = await api('/api/garage');
    const sel = (r.vehicles || []).find(v => v.selected) || (r.vehicles || []).find(v => v.owned);
    if (sel && sel.model) {
      const override = localStorage.getItem('alsaeb_vehicle_color');
      const color = override != null ? parseInt(override) : sel.color;
      await rebuildCityCar(sel.model, color);
    }
  } catch (e) { /* keep the default car */ }
}

// Small self-contained 3D preview that spins the focused car inside the modal.
const GaragePreview = {
  renderer: null, scene: null, camera: null, car: null, raf: 0,
  ensure() {
    const canvas = document.getElementById('garage-preview-canvas');
    if (!canvas) return false;
    // The modal re-renders (after buy/select), replacing the canvas node — drop
    // the stale renderer so we always draw into the live canvas.
    if (this.renderer && this.canvas !== canvas) {
      try { this.renderer.dispose(); } catch (e) { /* ignore */ }
      this.renderer = null; this.scene = null; this.car = null;
    }
    if (!this.renderer) {
      this.canvas = canvas;
      this.renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
      this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      this.scene = new THREE.Scene();
      this.camera = new THREE.PerspectiveCamera(40, 16 / 9, 0.1, 100);
      this.camera.position.set(5.5, 3.2, 6.5);
      this.camera.lookAt(0, 0.6, 0);
      this.scene.add(new THREE.AmbientLight(0xffffff, 0.85));
      const d = new THREE.DirectionalLight(0xffffff, 1.15); d.position.set(4, 8, 5);
      this.scene.add(d);
    }
    return true;
  },
  resize() {
    if (!this.renderer) return;
    const c = this.renderer.domElement;
    const w = c.clientWidth || 320, h = c.clientHeight || 180;
    this.renderer.setSize(w, h, false);
    this.camera.aspect = w / h; this.camera.updateProjectionMatrix();
  },
  async setCar(model, colorHex) {
    if (!this.ensure()) return;
    if (this.car) { this.scene.remove(this.car); this.car = null; }
    let car = null;
    if (model) { const g = await loadGLB(model).catch(() => null); if (g) car = prepVehicle(g.scene.clone(true), 4.2); }
    if (!car) {
      car = new THREE.Group();
      const b = new THREE.Mesh(new THREE.BoxGeometry(2, 0.9, 4.2), new THREE.MeshStandardMaterial({ color: 0xef4444 }));
      b.position.y = 0.6; car.add(b);
    }
    const hex = typeof colorHex === 'string' ? parseInt(colorHex) : colorHex;
    if (hex != null && !Number.isNaN(hex)) tintVehicle(car, hex);
    this.scene.add(car); this.car = car;
  },
  async show(model, colorHex) {
    if (!this.ensure()) return;
    this.resize();
    await this.setCar(model, colorHex);
    if (!this.raf) this.loop();
  },
  loop() {
    this.raf = requestAnimationFrame(() => this.loop());
    if (this.car) this.car.rotation.y += 0.012;
    if (this.renderer && this.scene && this.camera) this.renderer.render(this.scene, this.camera);
  },
  hide() { if (this.raf) { cancelAnimationFrame(this.raf); this.raf = 0; } },
};

const VEHICLE_PALETTE = [0xe63946, 0x457b9d, 0x2a9d8f, 0xf4a261, 0xe9c46a, 0x222831, 0xf1faee, 0x9b5de5, 0xd4a847];

window.__previewVehicle = (model) => {
  GaragePreview.setCar(model || State.currentVehicleModel, State.currentVehicleColor);
};

window.__setVehicleColor = async (hex) => {
  localStorage.setItem('alsaeb_vehicle_color', String(hex));
  State.currentVehicleColor = hex;
  await rebuildCityCar(State.currentVehicleModel, hex);
  GaragePreview.setCar(State.currentVehicleModel, hex);
  window.notify('🎨 تم تغيير لون العربية', 'success');
};

function renderGarage(r) {
  const content = document.getElementById('garage-content');
  if (!content) return;
  const coins = r.my_coins || 0;
  const swatches = VEHICLE_PALETTE.map(c =>
    `<button class="garage-color" style="background:#${c.toString(16).padStart(6, '0')}" onclick="window.__setVehicleColor(${c})"></button>`
  ).join('');
  const cards = (r.vehicles || []).map(v => {
    const swatch = v.color ? '#' + String(v.color).replace(/^0x/, '') : '#94a3b8';
    let btn;
    if (v.selected) {
      btn = `<button disabled style="background:rgba(34,197,94,.18);color:#22c55e;border:1px solid rgba(34,197,94,.4)">✓ مُختارة</button>`;
    } else if (v.owned) {
      btn = `<button onclick="window.__selectVehicle('${v.id}')" style="background:linear-gradient(135deg,#9b5de5,#06b6d4);color:#fff">اختيار</button>`;
    } else if (v.can_buy) {
      btn = `<button onclick="window.__buyVehicle('${v.id}')" style="background:linear-gradient(135deg,#D4A847,#A88128);color:#0c0f1a">شراء · 🪙${v.coin_price}</button>`;
    } else {
      const reason = !v.level_met ? `🔒 مستوى ${v.level_required}` : `🪙${v.coin_price}`;
      btn = `<button disabled style="background:rgba(100,116,139,.15);color:#64748b;border:1px solid rgba(100,116,139,.3)">${reason}</button>`;
    }
    return `<div class="garage-card">
      <div class="garage-icon" title="معاينة" onclick="window.__previewVehicle('${v.model || ''}')">${v.icon || '🚗'}</div>
      <div class="garage-swatch" style="background:${swatch}"></div>
      <div class="garage-name">${v.name || ''}</div>
      <div class="garage-desc">${v.description || ''}</div>
      ${btn}
    </div>`;
  }).join('');
  const sel = (r.vehicles || []).find(v => v.selected) || (r.vehicles || []).find(v => v.owned);
  content.innerHTML = `
    <canvas id="garage-preview-canvas" class="garage-preview"></canvas>
    <div class="garage-colors-label">🎨 لون العربية</div>
    <div class="garage-colors">${swatches}</div>
    <div class="garage-coins">رصيدك: 🪙 <b>${coins.toLocaleString()}</b></div>
    <div class="garage-grid">${cards}</div>`;
  GaragePreview.show((sel && sel.model) || State.currentVehicleModel, State.currentVehicleColor);
}

window.openGarage = async () => {
  const modal = document.getElementById('garage-modal');
  if (!modal) return;
  modal.classList.add('show');
  State.paused = true;
  const content = document.getElementById('garage-content');
  content.innerHTML = '<div style="text-align:center;color:#94a3b8;padding:30px">جاري التحميل...</div>';
  try {
    renderGarage(await api('/api/garage'));
  } catch (e) {
    content.innerHTML = '<div style="text-align:center;color:#ef4444;padding:30px">تعذّر تحميل الجراج</div>';
  }
};

window.__buyVehicle = async (id) => {
  try {
    await api('/api/store/buy', { method: 'POST', body: JSON.stringify({ item_id: id }) });
    window.notify('✅ تم شراء العربية!', 'success');
    await refreshMe();
    renderGarage(await api('/api/garage'));
  } catch (e) { window.notify('❌ ' + (e.message || 'فشل الشراء'), 'error'); }
};

window.__selectVehicle = async (id) => {
  try {
    const res = await api('/api/garage/select', { method: 'POST', body: JSON.stringify({ item_id: id }) });
    window.notify('🚗 تم اختيار العربية', 'success');
    if (res && res.model) await rebuildCityCar(res.model, res.color);
    renderGarage(await api('/api/garage'));
  } catch (e) { window.notify('❌ ' + (e.message || 'فشل الاختيار'), 'error'); }
};

window.__goHome = async () => {
  await transitionTo('city', { title: 'المدينة', subtitle: '🚗 العودة للمنطقة السكنية' });
};

window.__openNpcChatWith = (name, role) => {
  const dialog = document.getElementById('npc-chat');
  document.getElementById('npc-name').textContent = name;
  const msgs = document.getElementById('npc-messages');
  msgs.innerHTML = `<div style="margin-bottom:8px"><b>${name}:</b> أهلاً بك يا بطل! كيف يمكنني مساعدتك في المبيعات اليوم؟</div>`;
  dialog.style.display = 'block';
  State.nearNpc = { name, role };
  State.paused = true;
};

window.__sendNpcMessage = async () => {
  const inp = document.getElementById('npc-input');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.value = '';
  const msgs = document.getElementById('npc-messages');
  const name = (State.nearNpc && State.nearNpc.name) || 'يوسف';
  msgs.innerHTML += `<div style="margin-bottom:8px;text-align:left"><b>أنت:</b> ${escapeHtml(txt)}</div>`;
  // typing indicator
  const typingId = 'npc-typing-' + Date.now();
  msgs.innerHTML += `<div id="${typingId}" style="margin-bottom:8px;color:#94a3b8"><b>${name}:</b> <i>بيكتب...</i></div>`;
  msgs.scrollTop = msgs.scrollHeight;

  let reply = 'تمام، استمر كده يا بطل!';
  try {
    const r = await api('/api/game/npc-chat', { method: 'POST', body: JSON.stringify({ npc: name, message: txt }) });
    if (r && r.reply) reply = r.reply;
  } catch (e) { /* keep fallback */ }

  const t = document.getElementById(typingId);
  if (t) t.remove();
  msgs.innerHTML += `<div style="margin-bottom:8px"><b>${name}:</b> ${escapeHtml(reply)}</div>`;
  msgs.scrollTop = msgs.scrollHeight;
};

function escapeHtml(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
  ));
}

window.__closeNpcChat = () => {
  document.getElementById('npc-chat').style.display = 'none';
  State.paused = false;
  State.nearNpc = null;
};

window.__playMinigame = (type) => {
  const scoreDiv = document.getElementById('game-score');
  const valSpan = document.getElementById('game-score-val');
  const labelSpan = document.getElementById('game-score-label');
  
  labelSpan.textContent = type === 'basketball' ? '🏀 كرة السلة' : '🎯 دارتس';
  scoreDiv.style.display = 'block';
  State.paused = true;

  State.audio.playBeep(400, 0.15, 0.05, 'triangle');

  let score = 0;
  let secs = 10;
  valSpan.textContent = score;

  const timer = setInterval(() => {
    secs--;
    document.getElementById('game-score-time').textContent = `الوقت: ${secs}ث`;
    
    if (Math.random() < 0.6) {
      score += Math.random() < 0.3 ? 3 : 2;
      valSpan.textContent = score;
      State.audio.playBeep(520, 0.1, 0.04, 'sine');
    }

    if (secs <= 0) {
      clearInterval(timer);
      scoreDiv.style.display = 'none';
      State.paused = false;
      State.audio.playLevelUp();

      // Award real XP server-side (capped + persisted via award_xp_and_coins)
      api('/api/game/minigame', { method: 'POST', body: JSON.stringify({ game: type, score }) })
        .then((r) => {
          const xp = (r && r.xp) || 0;
          window.notify(`🏆 انتهت اللعبة! ${score} نقطة و +${xp} XP حقيقي!`, 'success');
          refreshMe();
        })
        .catch(() => {
          window.notify(`🏆 انتهت اللعبة! ${score} نقطة (تعذّر حفظ الـ XP)`, 'info');
        });
    }
  }, 1000);
};

// Photo Mode
window.__photoFilter = (filter) => {
  const canvas = document.getElementById('game-canvas');
  if (filter === 'warm') canvas.style.filter = 'sepia(0.2) saturate(1.4) hue-rotate(-10deg)';
  else if (filter === 'cool') canvas.style.filter = 'saturate(0.8) hue-rotate(15deg)';
  else if (filter === 'bw') canvas.style.filter = 'grayscale(1)';
  else if (filter === 'sepia') canvas.style.filter = 'sepia(0.8)';
  else canvas.style.filter = 'none';
};
window.__takePhoto = () => {
  try {
    const canvas = State.renderer.domElement;
    // render the current frame fresh so the buffer holds the scene
    State.renderer.render(State.currentScene.threeScene, State.camera);
    const w = canvas.width, h = canvas.height;
    const out = document.createElement('canvas');
    out.width = w; out.height = h;
    const ctx = out.getContext('2d');
    const filter = canvas.style.filter || 'none';
    if (filter && filter !== 'none') ctx.filter = filter;   // bake the photo filter
    ctx.drawImage(canvas, 0, 0, w, h);
    // gold watermark
    ctx.filter = 'none';
    ctx.fillStyle = 'rgba(244,201,98,0.92)';
    ctx.font = 'bold ' + Math.round(h * 0.032) + 'px Cairo, sans-serif';
    ctx.textAlign = 'left'; ctx.textBaseline = 'alphabetic';
    ctx.fillText('AL SAEB WORLD', 24, h - 24);
    const a = document.createElement('a');
    a.href = out.toDataURL('image/png');
    a.download = 'alsaeb-world-' + Date.now() + '.png';
    document.body.appendChild(a); a.click(); a.remove();
    window.notify('📸 تم حفظ الصورة في التنزيلات!', 'success');
    State.audio.playBeep(880, 0.25, 0.08);
  } catch (e) {
    console.error('photo capture failed', e);
    window.notify('📸 تعذّر حفظ الصورة', 'info');
  }
};
window.__closePhotoMode = () => {
  document.getElementById('photo-mode').style.display = 'none';
  window.__photoFilter('none');
  State.paused = false;
};

// ── Notification System ──
window.notify = (text, type = 'info') => {
  const host = document.getElementById('notif-host');
  const el = document.createElement('div');
  el.className = 'game-notif ' + type;
  el.textContent = text;
  host.appendChild(el);
  setTimeout(() => {
    el.classList.add('out');
    setTimeout(() => el.remove(), 300);
  }, 4000);
};

// ── Minimap (top-down radar for the city scene) ──
const Minimap = {
  canvas: null, ctx: null, wrap: null, nodeMap: null,
  init() {
    this.canvas = document.getElementById('minimap');
    this.wrap = document.getElementById('minimap-wrap');
    if (this.canvas) this.ctx = this.canvas.getContext('2d');
  },
  draw(sceneName, scene, player) {
    if (!this.ctx) return;
    // Only the open city has a meaningful map; hide indoors.
    if (sceneName !== 'city' || !scene || !scene.graph || !scene.bounds) {
      if (this.wrap) this.wrap.style.display = 'none';
      return;
    }
    if (this.wrap) this.wrap.style.display = 'block';
    const ctx = this.ctx, W = this.canvas.width, H = this.canvas.height, pad = 10;
    const bx = scene.bounds.x || 180, bz = scene.bounds.z || 180;
    const sx = (W - pad * 2) / (bx * 2), sz = (H - pad * 2) / (bz * 2);
    const toX = wx => pad + (wx + bx) * sx;
    const toY = wz => pad + (wz + bz) * sz;

    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = 'rgba(20,28,22,0.9)';
    ctx.fillRect(0, 0, W, H);

    // Roads
    const g = scene.graph;
    if (!this.nodeMap && g.nodes) {
      this.nodeMap = {};
      g.nodes.forEach(n => { this.nodeMap[n.r + ',' + n.c] = n; });
    }
    if (g.edges && this.nodeMap) {
      ctx.strokeStyle = 'rgba(120,130,140,0.55)';
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      for (const e of g.edges) {
        const a = this.nodeMap[e.a.r + ',' + e.a.c], b = this.nodeMap[e.b.r + ',' + e.b.c];
        if (!a || !b) continue;
        ctx.moveTo(toX(a.x), toY(a.z));
        ctx.lineTo(toX(b.x), toY(b.z));
      }
      ctx.stroke();
    }

    // Important landmarks / zones
    const zoneColors = { enter_home: '#ef4444', enter_office: '#3b82f6', enter_shop: '#06b6d4', enter_car: '#fbbf24' };
    let office = null;
    for (const z of (scene.zones || [])) {
      if (z.name === 'enter_office') { office = z; continue; }   // نرسمه آخر حاجة وبارز
      const c = zoneColors[z.name] || '#a78bfa';
      ctx.fillStyle = c;
      ctx.beginPath();
      ctx.arc(toX(z.position.x), toY(z.position.z), 3.6, 0, Math.PI * 2);
      ctx.fill();
    }

    // ── اتجاهات للمكتب: خط متقطّع من اللاعب للمكتب + ماركر بارز ──
    if (office && player) {
      const ox = toX(office.position.x), oy = toY(office.position.z);
      ctx.save();
      ctx.strokeStyle = 'rgba(59,130,246,0.9)';
      ctx.lineWidth = 2.2; ctx.setLineDash([6, 5]);
      ctx.beginPath();
      ctx.moveTo(toX(player.position.x), toY(player.position.z));
      ctx.lineTo(ox, oy);
      ctx.stroke();
      ctx.restore();
      // ماركر المكتب: حلقة نابضة + نقطة
      const pulse = 5.5 + Math.sin(performance.now() * 0.005) * 2.2;
      ctx.strokeStyle = 'rgba(59,130,246,0.7)'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(ox, oy, pulse, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = '#3b82f6';
      ctx.beginPath(); ctx.arc(ox, oy, 4.2, 0, Math.PI * 2); ctx.fill();
      ctx.fillStyle = '#dbeafe'; ctx.font = 'bold 11px system-ui';
      ctx.textAlign = 'center'; ctx.textBaseline = 'bottom';
      ctx.fillText('🏢 المكتب', ox, oy - 7);
    }

    // Player arrow
    if (player) {
      const px = toX(player.position.x), py = toY(player.position.z);
      const ang = -player.rotation.y;
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(ang);
      ctx.fillStyle = '#f4c962';
      ctx.beginPath();
      ctx.moveTo(0, -6); ctx.lineTo(4, 5); ctx.lineTo(-4, 5);
      ctx.closePath();
      ctx.fill();
      ctx.restore();
    }
    // Frame
    ctx.strokeStyle = 'rgba(244,201,98,0.25)';
    ctx.lineWidth = 1;
    ctx.strokeRect(0.5, 0.5, W - 1, H - 1);
  },
};

// ── Gender picker: shown on entry, resolves to 'male' | 'female' ──
function pickGender() {
  return new Promise(resolve => {
    const last = (() => { try { return localStorage.getItem('lh_gender'); } catch { return null; } })();
    // فضل على آخر اختيار — ماتسألش كل مرة
    if (last === 'male' || last === 'female') { resolve(last); return; }

    const overlay = document.createElement('div');
    overlay.id = 'gender-picker';
    overlay.style.cssText = `
      position:fixed; inset:0; z-index:99999; display:flex; flex-direction:column;
      align-items:center; justify-content:center; gap:28px;
      background:radial-gradient(circle at 50% 35%, #1c2230 0%, #0b0e14 80%);
      font-family:system-ui,Segoe UI,Tahoma,sans-serif; color:#f4f0e4;`;

    const title = document.createElement('div');
    title.textContent = 'اختر شخصيتك';
    title.style.cssText = 'font-size:30px; font-weight:800; letter-spacing:1px; color:#f4c962;';
    overlay.appendChild(title);

    const sub = document.createElement('div');
    sub.textContent = 'هتلعب بمين النهاردة؟';
    sub.style.cssText = 'font-size:15px; opacity:.7; margin-top:-14px;';
    overlay.appendChild(sub);

    const row = document.createElement('div');
    row.style.cssText = 'display:flex; gap:24px; margin-top:10px;';
    overlay.appendChild(row);

    const makeCard = (value, label, emoji) => {
      const card = document.createElement('button');
      const isLast = value === last;
      card.style.cssText = `
        width:170px; height:200px; border-radius:18px; cursor:pointer;
        display:flex; flex-direction:column; align-items:center; justify-content:center; gap:14px;
        background:${isLast ? 'rgba(244,201,98,0.12)' : 'rgba(255,255,255,0.04)'};
        border:2px solid ${isLast ? '#f4c962' : 'rgba(255,255,255,0.12)'};
        color:#f4f0e4; transition:transform .12s, border-color .12s, background .12s;`;
      card.innerHTML = `<div style="font-size:74px; line-height:1">${emoji}</div>
                        <div style="font-size:20px; font-weight:700">${label}</div>`;
      card.onmouseenter = () => { card.style.transform = 'translateY(-6px)'; card.style.borderColor = '#f4c962'; };
      card.onmouseleave = () => { if (!isLast) card.style.borderColor = 'rgba(255,255,255,0.12)'; card.style.transform = 'none'; };
      card.onclick = () => {
        try { localStorage.setItem('lh_gender', value); } catch {}
        overlay.remove();
        resolve(value);
      };
      return card;
    };

    row.appendChild(makeCard('male', 'ولد', '👨'));
    row.appendChild(makeCard('female', 'بنت', '👩'));
    document.body.appendChild(overlay);
  });
}

// ── Engine Boot ──
async function boot() {
  setStatus('تحميل الهوية والمصادقة...');
  const authed = await initAuth();
  if (!authed) return;

  setStatus('بدء المحرك ثلاثي الأبعاد...');
  const canvas = document.getElementById('game-canvas');
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: Quality.antialias, powerPreference: 'high-performance', preserveDrawingBuffer: true });
  renderer.setPixelRatio(Quality.pixelRatio);
  renderer.setSize(innerWidth, innerHeight);
  if (Quality.shadows) {
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  }
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  State.renderer = renderer;

  const camera = new THREE.PerspectiveCamera(60, innerWidth / innerHeight, 0.1, Quality.drawDistance + 60);
  State.camera = camera;

  // Initial dummy scenes objects
  State.scenes.home = { threeScene: new THREE.Scene(), colliders: [], zones: [], badge: '🏠 البيت' };
  State.scenes.city = { threeScene: new THREE.Scene(), colliders: [], zones: [], badge: '🌆 المدينة' };
  State.scenes.office = { threeScene: new THREE.Scene(), colliders: [], zones: [], badge: '🏢 المكتب' };

  // Setup main layout components
  setStatus('بناء البيئات والشوارع...');
  const homeData = await buildHome(State.scenes.home.threeScene, State.scenes.home);
  State.scenes.home.playerStart = homeData.playerStart;
  State.scenes.home.onFrame = homeData.onFrame;
  State.scenes.home.cameraDistance = homeData.cameraDistance;

  const cityData = await buildCity(State.scenes.city.threeScene, { quality: Quality, onStatus: setStatus });
  State.scenes.city.colliders = cityData.colliders;
  State.scenes.city.zones = cityData.zones;
  State.scenes.city.gpsWaypoints = cityData.gpsWaypoints;
  State.scenes.city.spawn = cityData.spawn;
  State.scenes.city.playerStart = { x: cityData.spawn.x, y: 0.16, z: cityData.spawn.z, ry: -Math.PI / 2 };
  State.scenes.city.car = cityData.car;
  State.scenes.city.agents = cityData.agents;          // ambient life (peds + traffic + birds)
  State.scenes.city.graph = cityData.graph;             // road network (for minimap)
  State.scenes.city.bounds = cityData.bounds;           // world extents (for minimap)
  State.scenes.city.trafficLights = cityData.trafficLights || [];
  State.scenes.city.sun = cityData.sun;
  // setup dummy ambient/hemi for city
  State.scenes.city.ambient = new THREE.AmbientLight(0xffffff, 0.6);
  State.scenes.city.threeScene.add(State.scenes.city.ambient);
  State.scenes.city.hemi = new THREE.HemisphereLight(0xbfe3ff, 0x6e7a5e, 0.45);
  State.scenes.city.threeScene.add(State.scenes.city.hemi);

  const officeData = await buildOffice(State.scenes.office.threeScene, {
    colliders: State.scenes.office.colliders,
    zones: State.scenes.office.zones,
    onStatus: setStatus,
    accessToken: State.accessToken
  });
  State.scenes.office.playerStart = officeData.playerStart;
  State.scenes.office.npcs = officeData.npcs;
  State.scenes.office.fanMesh = officeData.fanMesh;
  State.scenes.office.onFrame = officeData.onFrame;
  State.scenes.office.cameraDistance = officeData.cameraDistance;
  State.scenes.city.cameraDistance = 9;
  State.scenes.office.sun = new THREE.DirectionalLight(0xfff8e7, 0.85);
  State.scenes.office.threeScene.add(State.scenes.office.sun);
  State.scenes.office.ambient = new THREE.AmbientLight(0xffffff, 0.45);
  State.scenes.office.threeScene.add(State.scenes.office.ambient);
  State.scenes.office.hemi = new THREE.HemisphereLight(0x88bbff, 0x44446a, 0.35);
  State.scenes.office.threeScene.add(State.scenes.office.hemi);

  // Setup trigger functions dynamically mapping scene triggers
  State.scenes.home.zones.find(z => z.name === 'go_to_work').action = async () => {
    await transitionTo('city', { title: 'المدينة', subtitle: '🌆 اتجه للمكتب' });
  };
  State.scenes.city.zones.find(z => z.name === 'enter_home').action = async () => {
    if (State.mode === 'drive') exitCar();
    await transitionTo('home', { title: 'البيت', subtitle: '🛌 الراحة بعد العمل' });
  };
  State.scenes.city.zones.find(z => z.name === 'enter_office').action = async () => {
    if (State.mode === 'drive') exitCar();
    await transitionTo('office', { title: 'المكتب', subtitle: '🏢 يوم عمل جديد' });
  };
  State.scenes.city.zones.find(z => z.name === 'enter_shop').action = () => {
    if (State.mode === 'drive') exitCar();
    window.openCRM('store');
  };
  State.scenes.city.zones.find(z => z.name === 'enter_car').action = () => {
    enterCar(State.scenes.city.car);
  };
  const garageZone = State.scenes.city.zones.find(z => z.name === 'open_garage');
  if (garageZone) garageZone.action = () => window.openGarage();

  // Apply the player's previously-selected vehicle to the city car (once).
  applySelectedVehicle();

  // Player Setup
  setStatus('تجهيز المندوب ثلاثي الأبعاد...');
  const player = new THREE.Group();
  // Place dummy sphere until GLB loads
  const bodyMat = new THREE.MeshStandardMaterial({ color: 0xD4A847, roughness: 0.5, metalness: 0.1 });
  const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.35, 0.8, 6, 12), bodyMat);
  body.position.y = 0.75; body.castShadow = true; player.add(body);
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.28, 16, 16), new THREE.MeshStandardMaterial({ color: 0xf0c98a, roughness: 0.6 }));
  head.position.y = 1.45; head.castShadow = true; player.add(head);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.1, 0.25, 8), new THREE.MeshStandardMaterial({ color: 0x111 }));
  nose.rotation.x = Math.PI / 2; nose.position.set(0, 1.45, 0.28); player.add(nose);

  State.player = player;

  // Ask the player which character to use, then load that rigged model.
  const chosenGender = await pickGender();
  if (!State.me) State.me = {};
  State.me.gender = chosenGender;
  loadRiggedPlayer(player, chosenGender).then(() => {
    console.log('[controls] Rigged Mixamo character loaded!');
    // Apply character custom colors
    player.traverse(o => {
      if (o.isMesh && o.material && o.material.name !== 'skin') {
        o.material.color.setHex(State.customColor);
      }
    });
  });

  // Sound Audio Synth
  setStatus('تشغيل المؤثرات الصوتية...');
  State.audio.init();
  State.audio.startAmbient();
  State.audio.startCityAmbience();

  // Controllers Setup
  const input = new Input(canvas);
  State.walkController = new WalkController(player, []);
  State.followCamera = new FollowCamera(camera, player);

  // Setup input key listeners
  initInputListeners();
  initMobileControls(input);

  // Multiplayer Connect
  setStatus('الاتصال بالشبكة للمندوبين...');
  State.multiplayer = new MultiplayerManager(State.supabase, State.me, State);
  State.multiplayer.connect();

  // Resize window
  addEventListener('resize', () => {
    camera.aspect = innerWidth / innerHeight;
    camera.updateProjectionMatrix();
    renderer.setSize(innerWidth, innerHeight);
  });

  // Minimap radar
  Minimap.init();
  let mapT = 0;

  // FPS & HUD updater
  let fps = 0, fpsAcc = 0, fpsFrames = 0, hudT = 0;
  const elFps = document.getElementById('fps');
  function updateHud(dt) {
    fpsAcc += dt; fpsFrames++;
    hudT += dt;
    if (hudT >= 0.5) {
      fps = Math.round(fpsFrames / fpsAcc);
      fpsAcc = 0; fpsFrames = 0; hudT = 0;
      if (elFps) elFps.textContent = `${fps} FPS`;
    }
  }

  // Load first scene (Home apartment)
  setStatus('دخول الغرفة...');
  await transitionTo('home', { title: 'البيت', subtitle: '☀️ صباح الخير يا بطل' });

  // Hide loader
  if (elLoading) {
    elLoading.style.opacity = '0';
    setTimeout(() => elLoading.style.display = 'none', 600);
  }

  // Main game loop
  State.clock = new THREE.Clock();
  function frame() {
    const dt = Math.min(State.clock.getDelta(), 0.05);

    if (!State.paused) {
      const look = input.consumeLook();
      
      // Update walk or car driving physics
      let isMoving = false;
      if (State.mode === 'walk') {
        State.followCamera.update(dt, look);
        isMoving = State.walkController.update(dt, input, State.followCamera.moveYaw);
      } else if (State.mode === 'drive' && State.car) {
        if (!State.carController) {
          State.carController = new CarController(State.car, State.currentScene.colliders);
        }
        State.carController.update(dt, input);

        // ── Collide with ambient traffic: bounce off moving cars ──
        const traffic = State.currentScene.agents && State.currentScene.agents.cars;
        if (traffic && traffic.length) {
          for (const tc of traffic) {
            if (!tc.obj) continue;
            const dx = tc.obj.position.x - State.car.position.x;
            const dz = tc.obj.position.z - State.car.position.z;
            if (dx * dx + dz * dz < 9) { // ~3m
              State.carController.speed *= -0.35;
              State.car.position.x -= dx * 0.06;
              State.car.position.z -= dz * 0.06;
              State.audio.playHonk(0.06);
              break;
            }
          }
        }

        // Update car engine audio pitch based on velocity
        const speedRatio = Math.abs(State.carController.speed) / State.carController.maxSpeed;
        State.audio.updateEnginePitch(speedRatio);

        // Update speedometer HUD
        const kmh = Math.abs(State.carController.speed) * 3.6 * 4; // exaggerated
        document.getElementById('speed-val').textContent = Math.round(kmh);

        // Update car camera — swings to the front of the car when reversing
        // so the player sees where they're backing into.
        const reversing = State.carController.speed < -0.5;
        const dirMul = reversing ? -1 : 1;
        // نقطة التمركز = منتصف العربية الحقيقي (مع تدوير الإزاحة مع اتجاه العربية)
        let lookX = State.car.position.x, lookZ = State.car.position.z;
        if (State.carCenterOffset) {
          const off = State.carCenterOffset.clone().applyEuler(State.car.rotation);
          lookX += off.x; lookZ += off.z;
        }
        const back = new THREE.Vector3(
          -Math.sin(State.car.rotation.y) * 8.5 * dirMul, 4.2,
          -Math.cos(State.car.rotation.y) * 8.5 * dirMul);
        const camTarget = new THREE.Vector3(lookX, 0, lookZ).add(back);
        camera.position.lerp(camTarget, reversing ? 0.08 : 0.12);
        camera.lookAt(lookX, State.car.position.y + 1.2, lookZ);

        isMoving = Math.abs(State.carController.speed) > 0.1;
        updateGPS();
      }

      // Fan rotation in office scene
      if (State.currentSceneName === 'office' && State.scenes.office.fanMesh) {
        State.scenes.office.fanMesh.rotation.y += 3.5 * dt;
      }

      // Update engine tick items
      State.timeCycle.update(dt);
      State.weather.update(dt, player.position);
      updateParticles(dt);
      updateEmote(dt);

      // ── Traffic-light phase (0 red, 1 green, 2 yellow) ──
      const scn = State.currentScene;
      let tlPhase = 1;
      if (scn && scn.trafficLights && scn.trafficLights.length) {
        State.tlT = (State.tlT || 0) + dt;
        tlPhase = Math.floor(State.tlT / 4) % 3;
        for (const tl of scn.trafficLights) tl.set(tlPhase);
      }

      // ── Ambient city life: move pedestrians, traffic & birds ──
      if (scn && scn.agents && scn.agents.update) {
        // cars hold at intersections while the light is red
        // العربيات تتحرك عادي، بس وقّفنا الزمامير التلقائية لأنها كانت مزعجة.
        scn.agents.update(dt, { stopCars: tlPhase === 0 });
      }

      // ── منطق المشهد الحالي (أبواب تتفتح، حركة NPC في المكتب...) ──
      if (scn && scn.onFrame) scn.onFrame(dt, player.position);

      // Check zone distances
      checkZoneProximity();

      // Multiplayer updates
      if (State.multiplayer) {
        State.multiplayer.broadcast(player, State.currentSceneName, State.mode, isMoving, State.currentVehicleColor);
        State.multiplayer.update(dt);
      }
    }

    updateHud(dt);
    // Minimap refresh (~10 fps is plenty for a radar)
    mapT += dt;
    if (mapT >= 0.1) { mapT = 0; Minimap.draw(State.currentSceneName, State.currentScene, player); }
    renderer.render(State.currentScene.threeScene, camera);
    requestAnimationFrame(frame);
  }
  
  frame();
  setStatus('جاهز');
}

// ── Mobile / Touch controls: joystick + action buttons + landscape lock ──
function initMobileControls(input) {
  const isTouch = matchMedia('(pointer: coarse)').matches || 'ontouchstart' in window;
  if (!isTouch) return;
  document.body.classList.add('is-mobile');

  // مفيش كيبورد على الموبايل — البرومبت يشاور على زرار التفاعل
  const pk = document.getElementById('prompt-key');
  if (pk) pk.textContent = '✨';

  // ── الجويستيك: موصّل مباشرة بمحرك الحركة ──
  const base = document.getElementById('joystick-base');
  const stick = document.getElementById('joystick-stick');
  let jid = null;
  const R = 48; // مدى حركة العصاية بالبكسل
  const setStick = (dx, dy) => {
    stick.style.transform = `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px))`;
  };
  const handle = (t) => {
    const r = base.getBoundingClientRect();
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    let dx = t.clientX - cx, dy = t.clientY - cy;
    const len = Math.hypot(dx, dy);
    if (len > R) { dx = dx / len * R; dy = dy / len * R; }
    setStick(dx, dy);
    input.move.x = dx / R;
    input.move.y = dy / R;
    input.run = !!input.runLock || len > R * 0.92;
  };
  base.addEventListener('touchstart', (e) => {
    e.preventDefault();
    if (jid !== null) return;
    const t = e.changedTouches[0];
    jid = t.identifier;
    handle(t);
  }, { passive: false });
  base.addEventListener('touchmove', (e) => {
    e.preventDefault();
    for (const t of e.changedTouches) if (t.identifier === jid) handle(t);
  }, { passive: false });
  const endJoy = (e) => {
    for (const t of e.changedTouches) {
      if (t.identifier === jid) {
        jid = null;
        input.move.x = 0; input.move.y = 0;
        input.run = !!input.runLock;
        setStick(0, 0);
      }
    }
  };
  base.addEventListener('touchend', endJoy);
  base.addEventListener('touchcancel', endJoy);

  // ── زرار الجري: تثبيت (toggle) ──
  const runBtn = document.getElementById('run-btn');
  if (runBtn) runBtn.addEventListener('click', () => {
    input.runLock = !input.runLock;
    input.run = input.runLock;
    runBtn.classList.toggle('active', input.runLock);
  });

  // ── زرار التفاعل: نفس منطق زرار Space (تفاعل / ركوب ونزول العربية) ──
  const ib = document.getElementById('interact-btn');
  if (ib) ib.addEventListener('click', () => {
    if (State.paused) return;
    if (State.mode === 'drive') exitCar();
    else if (State.activeZone) State.activeZone.action();
  });

  // ── الوضع الأفقي + ملء الشاشة (لازم تكون من لمسة المستخدم) ──
  const goLandscape = async () => {
    try { if (!document.fullscreenElement) await document.documentElement.requestFullscreen(); } catch (e) { /* ignore */ }
    try { await screen.orientation.lock('landscape'); } catch (e) { /* ignore */ }
  };
  const startBtn = document.getElementById('rotate-start-btn');
  if (startBtn) startBtn.addEventListener('click', goLandscape);
  document.addEventListener('touchend', function once() {
    goLandscape();
    document.removeEventListener('touchend', once);
  }, { once: true });
}

function initInputListeners() {
  document.addEventListener('keydown', (e) => {
    if (State.paused) {
      if (e.code === 'Escape') {
        ['crm-modal', 'lb-modal', 'break-modal', 'garage-modal'].forEach(id => {
          if (document.getElementById(id).classList.contains('show')) closeModal(id);
        });
      }
      return;
    }
    State.keys[e.code] = true;
    State.keys[e.key.toLowerCase()] = true;
    if (e.code === 'Space') {
      e.preventDefault();
      if (State.mode === 'drive') exitCar();
      else if (State.activeZone) State.activeZone.action();
    }
    if (e.code === 'KeyH') {
      if (State.mode === 'walk') {
        if (State.multiplayer && State.multiplayer.connected) {
          State.multiplayer.tryHighFive();
        } else {
          window.notify('🤝 قمت بتحية نفسك! (غير متصل بالشبكة)', 'info');
          State.audio.playBeep(480, 0.1, 0.05);
        }
      }
    }
    if (e.code === 'KeyT') {
      if (State.currentSceneName === 'office') {
        window.__openNpcChatWith('يوسف', 'sales_agent');
      } else {
        window.notify('🚪 يجب أن تكون في المكتب لتتحدث مع الزملاء', 'info');
      }
    }
    if (e.code === 'KeyM') {
      const el = document.getElementById('quick-travel');
      if (el) {
        el.style.display = 'flex';
        State.audio.playBeep(350, 0.1, 0.05);
      }
    }
    if (e.code === 'KeyC') {
      const el = document.getElementById('custom-panel');
      if (el) {
        el.style.display = 'block';
        State.audio.playBeep(400, 0.1, 0.05);
      }
    }
    if (e.code === 'KeyP') {
      const el = document.getElementById('photo-mode');
      if (el) {
        el.style.display = 'block';
        State.paused = true;
        State.audio.playBeep(500, 0.1, 0.05);
      }
    }
    // Emote shortcuts 1–5
    if (e.code === 'Digit1') playEmote('wave');
    if (e.code === 'Digit2') playEmote('dance');
    if (e.code === 'Digit3') playEmote('clap');
    if (e.code === 'Digit4') playEmote('point');
    if (e.code === 'Digit5') playEmote('sit');
  });

  document.addEventListener('keyup', (e) => {
    State.keys[e.code] = false;
    State.keys[e.key.toLowerCase()] = false;
  });

  // Setup Emote buttons
  document.querySelectorAll('.emote-btn').forEach(btn => {
    btn.onclick = () => {
      const emote = btn.getAttribute('data-emote');
      playEmote(emote);
    };
  });

  // Setup Quick Travel Buttons
  document.getElementById('qt-home-btn').onclick = () => {
    document.getElementById('quick-travel').style.display = 'none';
    if (State.mode === 'drive') exitCar();
    transitionTo('home', { title: 'البيت', subtitle: '🛌 الراحة بعد العمل' });
  };
  document.getElementById('qt-street-btn').onclick = () => {
    document.getElementById('quick-travel').style.display = 'none';
    if (State.mode === 'drive') exitCar();
    transitionTo('city', { title: 'المدينة', subtitle: '🌆 شارع المبيعات' });
  };
  document.getElementById('qt-office-btn').onclick = () => {
    document.getElementById('quick-travel').style.display = 'none';
    if (State.mode === 'drive') exitCar();
    transitionTo('office', { title: 'المكتب', subtitle: '🏢 برج النجاح' });
  };

  // Setup Custom Color panel
  const colors = [0x60a5fa, 0x3b82f6, 0xef4444, 0x10b981, 0xf59e0b, 0x8b5cf6, 0xec4899, 0xffffff];
  const colorContainer = document.getElementById('color-swatches');
  colorContainer.innerHTML = colors.map(c => {
    const hex = '#' + c.toString(16).padStart(6, '0');
    return `<div class="color-swatch" style="background:${hex};width:32px;height:32px;border-radius:50%;cursor:pointer;border:2px solid rgba(255,255,255,0.2)" data-color="${c}"></div>`;
  }).join('');

  colorContainer.querySelectorAll('.color-swatch').forEach(el => {
    el.onclick = () => {
      const col = parseInt(el.getAttribute('data-color'));
      State.customColor = col;
      localStorage.setItem('alsaeb_color_3d', col);
      if (State.player) {
        State.player.traverse(o => {
          if (o.isMesh && o.material && o.material.name !== 'skin') {
            o.material.color.setHex(col);
          }
        });
      }
      window.notify('🎨 تم تحديث لون شخصيتك!', 'success');
    };
  });

  // Mobile Controls menu expand
  const menuBtn = document.getElementById('mobile-menu-btn');
  const menu = document.getElementById('mobile-menu');
  menuBtn.onclick = () => {
    const expanded = menu.style.display === 'flex';
    menu.style.display = expanded ? 'none' : 'flex';
  };
  
  // Mobile button shortcuts
  document.getElementById('m-btn-hi5').onclick = () => {
    if (State.multiplayer) State.multiplayer.tryHighFive();
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-chat').onclick = () => {
    window.__openNpcChatWith('يوسف', 'sales_agent');
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-map').onclick = () => {
    document.getElementById('quick-travel').style.display = 'flex';
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-custom').onclick = () => {
    document.getElementById('custom-panel').style.display = 'block';
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-photo').onclick = () => {
    document.getElementById('photo-mode').style.display = 'block';
    State.paused = true;
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-camera').onclick = () => {
    window.notify('🎥 تم تغيير وضع الكاميرا', 'info');
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-skills').onclick = () => {
    window.openCRM('skills');
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-seasons').onclick = () => {
    window.openCRM('seasons');
    menu.style.display = 'none';
  };
  document.getElementById('m-btn-trades').onclick = () => {
    window.openCRM('trades');
    menu.style.display = 'none';
  };
}

// ── Emotes: real procedural body animation on the player ──
const EMOTE_LABELS = { wave: 'تحية 👋', dance: 'رقص 💃', clap: 'تصفيق 👏', point: 'إشارة 👉', sit: 'جلوس 🧘' };
const EMOTE_DUR = { wave: 1.6, dance: 2.4, clap: 1.4, point: 1.4, sit: 2.6 };

function playEmote(name) {
  if (!State.player || State.mode === 'drive') return;
  State.emote = { name, t: 0, dur: EMOTE_DUR[name] || 1.4, baseY: State.player.position.y };
  window.notify('🎭 ' + (EMOTE_LABELS[name] || name), 'info');
  State.audio.playBeep(480, 0.1, 0.05);
  if (name === 'clap') setTimeout(() => State.audio.playBeep(620, 0.05, 0.04), 120);
  // use the rigged wave clip too, if the model exposes one
  if (name === 'wave' && State.player.userData.crossfadeTo) {
    try { State.player.userData.crossfadeTo('wave'); } catch (e) {}
  }
}

function updateEmote(dt) {
  const e = State.emote;
  if (!e || !State.player) return;
  e.t += dt;
  const p = State.player, k = e.t;
  p.rotation.z = 0; p.rotation.x = 0;             // reset transient channels
  if (e.name === 'wave') {
    p.rotation.z = Math.sin(k * 11) * 0.26;
    p.position.y = e.baseY + Math.abs(Math.sin(k * 5)) * 0.04;
  } else if (e.name === 'dance') {
    p.rotation.z = Math.sin(k * 9) * 0.30;
    p.position.y = e.baseY + Math.abs(Math.sin(k * 8)) * 0.28;
  } else if (e.name === 'clap') {
    p.position.y = e.baseY + Math.abs(Math.sin(k * 13)) * 0.16;
  } else if (e.name === 'point') {
    p.rotation.x = -0.42 * Math.min(1, k * 4);
  } else if (e.name === 'sit') {
    const dip = Math.min(1, k * 3);
    p.position.y = e.baseY - 0.35 * dip;
    p.scale.y = 1 - 0.25 * dip;
  }
  if (e.t >= e.dur) {                              // restore baseline
    p.rotation.z = 0; p.rotation.x = 0;
    p.position.y = e.baseY; p.scale.y = 1;
    State.emote = null;
  }
}

const setStatus = (t) => { if (elStatus) elStatus.textContent = t; };

boot().catch(err => {
  console.error('World boot failed:', err);
  setStatus('فشل التحميل: ' + err.message);
});
