// ═══════════════════════════════════════════════════════════════
//  CONTROLS — input (keyboard + touch), walking character (rigged Mixamo animations)
//  and car driving controller with physics and obstacle bouncing.
// ═══════════════════════════════════════════════════════════════
import * as THREE from 'three';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { loadGLB } from '../engine/assets.js?v=3.0.0';

// ── Input: keyboard + touch ──
export class Input {
  constructor(domEl) {
    this.keys = {};
    this.move = { x: 0, y: 0 };       // -1..1 normalised stick
    this.look = { dx: 0, dy: 0 };     // per-frame look delta
    this.run = false;
    this._moveTouchId = null;
    this._lookTouchId = null;
    this._moveOrigin = { x: 0, y: 0 };

    addEventListener('keydown', e => {
      this.keys[e.code] = true;
      this.keys[e.key.toLowerCase()] = true;
      if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') this.run = true;
    });
    addEventListener('keyup', e => {
      this.keys[e.code] = false;
      this.keys[e.key.toLowerCase()] = false;
      if (e.code === 'ShiftLeft' || e.code === 'ShiftRight') this.run = false;
    });

    // Mouse drag anywhere on canvas to look around
    let mouseDown = false, lastX = 0, lastY = 0;
    domEl.addEventListener('mousedown', e => {
      mouseDown = true; lastX = e.clientX; lastY = e.clientY;
    });
    addEventListener('mouseup', () => { mouseDown = false; });
    addEventListener('mousemove', e => {
      if (!mouseDown) return;
      this.look.dx += (e.clientX - lastX);
      this.look.dy += (e.clientY - lastY);
      lastX = e.clientX; lastY = e.clientY;
    });

    // Touch: left half = movement, right half = looking
    domEl.addEventListener('touchstart', e => {
      for (const t of e.changedTouches) {
        if (t.clientX < innerWidth / 2 && this._moveTouchId === null) {
          this._moveTouchId = t.identifier;
          this._moveOrigin = { x: t.clientX, y: t.clientY };
        } else if (this._lookTouchId === null) {
          this._lookTouchId = t.identifier;
          this._lookLast = { x: t.clientX, y: t.clientY };
        }
      }
    }, { passive: true });

    domEl.addEventListener('touchmove', e => {
      for (const t of e.changedTouches) {
        if (t.identifier === this._moveTouchId) {
          const dx = t.clientX - this._moveOrigin.x, dy = t.clientY - this._moveOrigin.y;
          const R = 60;
          this.move.x = Math.max(-1, Math.min(1, dx / R));
          this.move.y = Math.max(-1, Math.min(1, dy / R));
          this.run = Math.hypot(dx, dy) > R * 0.85;
        } else if (t.identifier === this._lookTouchId) {
          this.look.dx += (t.clientX - this._lookLast.x);
          this.look.dy += (t.clientY - this._lookLast.y);
          this._lookLast = { x: t.clientX, y: t.clientY };
        }
      }
    }, { passive: true });

    const endTouch = e => {
      for (const t of e.changedTouches) {
        if (t.identifier === this._moveTouchId) {
          this._moveTouchId = null; this.move.x = 0; this.move.y = 0; this.run = false;
        }
        if (t.identifier === this._lookTouchId) {
          this._lookTouchId = null;
        }
      }
    };
    domEl.addEventListener('touchend', endTouch, { passive: true });
    domEl.addEventListener('touchcancel', endTouch, { passive: true });
  }

  // Combined axis movement vector (-1 to 1)
  axis() {
    let x = this.move.x, y = -this.move.y;
    if (this.keys['KeyW'] || this.keys['ArrowUp'] || this.keys['w']) y += 1;
    if (this.keys['KeyS'] || this.keys['ArrowDown'] || this.keys['s']) y -= 1;
    if (this.keys['KeyD'] || this.keys['ArrowRight'] || this.keys['d']) x += 1;
    if (this.keys['KeyA'] || this.keys['ArrowLeft'] || this.keys['a']) x -= 1;
    
    const len = Math.hypot(x, y);
    if (len > 1) { x /= len; y /= len; }
    return { x, y };
  }

  consumeLook() {
    const l = { ...this.look };
    this.look.dx = 0; this.look.dy = 0;
    return l;
  }
}

// ── Remap Mixamo skeletal tracks ──
export function remapClipToSkeleton(clip, skeletonBoneNames) {
  // خريطة تطبيع: نشيل بادئة mixamorig + أي رقم (mixamorig / mixamorig7 / mixamorig8 ...)
  // عشان نطابق العظام مهما كان الرقم مختلف بين الموديل والأنيميشن.
  const norm = (n) => n.replace(/^mixamorig[0-9]*[:_]?/i, '').toLowerCase();
  const normMap = new Map();
  skeletonBoneNames.forEach(b => { if (!normMap.has(norm(b))) normMap.set(norm(b), b); });

  const newTracks = [];
  for (const track of clip.tracks) {
    const dot = track.name.lastIndexOf('.');
    if (dot < 0) continue;
    const boneName = track.name.substring(0, dot);
    const propName = track.name.substring(dot);

    let matched = null;
    if (skeletonBoneNames.has(boneName)) {
      matched = boneName;
    } else if (normMap.has(norm(boneName))) {
      // تطابق بالاسم الأساسي (Hips, Spine, LeftArm ...) مهما اختلف رقم mixamorig
      matched = normMap.get(norm(boneName));
    } else {
      const stripped = boneName.replace(/^mixamorig[0-9]?:?/i, '');
      const candidates = [
        stripped,
        'mixamorig:' + stripped,
        'mixamorig_' + stripped,
        'mixamorig' + stripped,
        'mixamorig2:' + stripped,
        'mixamorig2_' + stripped,
        'mixamorig2' + stripped,
        'Armature_' + stripped,
        stripped.replace('Left', 'L_').replace('Right', 'R_'),
        stripped.toLowerCase(),
      ];
      for (const c of candidates) {
        if (skeletonBoneNames.has(c)) { matched = c; break; }
      }
    }

    if (!matched) continue;
    if (propName === '.scale' || propName === '.position') continue;
    // امنع دوران عظمة الجذر (Hips) — مع بعض الموديلات بيقلب الجسم ويخليه نايم.
    // باقي العظام بتتحرك عادي والـ controller هو اللي بيلف الشخصية.
    if (norm(boneName) === 'hips' && propName === '.quaternion') continue;

    const newTrack = track.clone();
    newTrack.name = matched + propName;
    newTracks.push(newTrack);
  }
  if (newTracks.length === 0) return null;
  return new THREE.AnimationClip(clip.name, clip.duration, newTracks);
}

// ── Loaded player manager ──
export async function loadRiggedPlayer(group, gender = 'male') {
  // 1. Remove placeholder mesh from group
  while (group.children.length > 0) {
    group.remove(group.children[0]);
  }

  const charPath = gender === 'female'
    ? 'characters/player-F.glb'
    : 'characters/player-M.glb';

  const [playerGltf, idleGltf, walkGltf, runGltf] = await Promise.all([
    loadGLB(charPath),
    loadGLB('animations/idle.glb').catch(() => null),
    loadGLB('animations/Walking.glb').catch(() => null),
    loadGLB('animations/Running.glb').catch(() => null),
  ]);
  const riggedScene = SkeletonUtils.clone(playerGltf.scene);
  
  // Measure character dimensions robustly by updating world matrices
  playerGltf.scene.updateMatrixWorld(true);
  let box = new THREE.Box3().setFromObject(playerGltf.scene);
  let size = new THREE.Vector3();
  box.getSize(size);

  if (size.y === 0) {
    riggedScene.updateMatrixWorld(true);
    box = new THREE.Box3().setFromObject(riggedScene);
    box.getSize(size);
  }
  
  console.log('[controls] Rigged player model raw size:', size.x, size.y, size.z);

  let scaleFactor = 0.95; // Default scale for standard 1.8m models
  if (size.y > 10) {
    // Model is likely in centimeters (default Mixamo export, e.g. 170cm)
    scaleFactor = 1.7 / size.y;
    console.log('[controls] Model is in centimeters. Applying auto-scale factor:', scaleFactor);
  } else if (size.y > 0.01 && Math.abs(size.y - 1.8) > 0.3) {
    // Model is in meters but height is non-standard
    scaleFactor = 1.7 / size.y;
    console.log('[controls] Model height normalized. Applying auto-scale factor:', scaleFactor);
  }
  
  riggedScene.scale.setScalar(scaleFactor);
  riggedScene.traverse(o => {
    if (o.isMesh || o.isSkinnedMesh) {
      o.castShadow = true;
      o.receiveShadow = true;
    }
  });
  group.add(riggedScene);


  // Index player bone names
  const boneNames = new Set();
  riggedScene.traverse(o => {
    if (o.isBone || o.type === 'Bone') boneNames.add(o.name);
  });
  console.log('[controls] Skeleton bones:', Array.from(boneNames).slice(0, 30));

  const mixer = new THREE.AnimationMixer(riggedScene);
  const actions = {};


  const remap = (clip, name) => {
    if (!clip) return null;
    const remapped = remapClipToSkeleton(clip, boneNames);
    if (remapped) {
      const action = mixer.clipAction(remapped);
      action.setLoop(THREE.LoopRepeat);
      actions[name] = action;
    }
  };

  remap(idleGltf?.animations?.[0], 'idle');
  remap(walkGltf?.animations?.[0], 'walk');
  remap(runGltf?.animations?.[0], 'run');

  // Fallbacks if animations failed to load or map
  const builtIn = playerGltf.animations || [];
  if (!actions.idle) {
    const c = builtIn.find(a => /idle/i.test(a.name)) || builtIn[0];
    if (c) actions.idle = mixer.clipAction(c).play();
  }
  if (!actions.walk) actions.walk = actions.run || actions.idle;
  if (!actions.run) actions.run = actions.walk || actions.idle;

  if (actions.idle) actions.idle.play();

  group.userData.mixer = mixer;
  group.userData.actions = actions;
  group.userData.currentAction = 'idle';
  group.userData.crossfadeTo = (name, duration = 0.25) => {
    if (!actions[name] || group.userData.currentAction === name) return;
    const next = actions[name];
    const prev = actions[group.userData.currentAction];
    next.reset().setEffectiveWeight(1).setEffectiveTimeScale(1).play();
    if (prev) prev.crossFadeTo(next, duration, false);
    group.userData.currentAction = name;
  };
}

// ── Simple placeholder proxy (used while model is loading) ──
export function makePlayerProxy() {
  const g = new THREE.Group();
  
  // temporary capsule proxy
  const bodyMat = new THREE.MeshStandardMaterial({ color: 0xD4A847, roughness: 0.5, metalness: 0.1 });
  const body = new THREE.Mesh(new THREE.CapsuleGeometry(0.35, 0.8, 6, 12), bodyMat);
  body.position.y = 0.75; body.castShadow = true;
  g.add(body);
  
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.28, 16, 16), new THREE.MeshStandardMaterial({ color: 0xf0c98a, roughness: 0.6 }));
  head.position.y = 1.45; head.castShadow = true;
  g.add(head);

  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.1, 0.25, 8), new THREE.MeshStandardMaterial({ color: 0x111 }));
  nose.rotation.x = Math.PI / 2; nose.position.set(0, 1.45, 0.28);
  g.add(nose);

  return g;
}

// ── Walking character controller ──
export class WalkController {
  constructor(player, colliders, { speed = 5.2, runMul = 2.0 } = {}) {
    this.player = player;
    this.colliders = colliders;
    this.speed = speed;
    this.runMul = runMul;
    this.radius = 0.45;
  }

  setColliders(arr) {
    this.colliders = arr || [];
  }

  update(dt, input, cameraYaw) {
    const a = input.axis();
    const moving = (a.x !== 0 || a.y !== 0);
    
    if (moving) {
      const sin = Math.sin(cameraYaw), cos = Math.cos(cameraYaw);
      const dirX = -a.x * cos + a.y * sin;
      const dirZ = a.x * sin + a.y * cos;
      const sp = this.speed * (input.run ? this.runMul : 1.0) * dt;
      
      this._tryMove(dirX * sp, dirZ * sp);
      this.player.rotation.y = Math.atan2(dirX, dirZ);

      // Play walk/run animation
      if (this.player.userData.crossfadeTo) {
        this.player.userData.crossfadeTo(input.run ? 'run' : 'walk');
      }
    } else {
      // Play idle
      if (this.player.userData.crossfadeTo) {
        this.player.userData.crossfadeTo('idle');
      }
    }

    // Tick mixer
    if (this.player.userData.mixer) {
      this.player.userData.mixer.update(dt);
    }

    return moving;
  }

  _tryMove(dx, dz) {
    const p = this.player.position;
    if (!this._blocked(p.x + dx, p.z)) p.x += dx;
    if (!this._blocked(p.x, p.z + dz)) p.z += dz;
  }

  _blocked(x, z) {
    const r = this.radius;
    for (const b of this.colliders) {
      if (x + r > b.min.x && x - r < b.max.x && z + r > b.min.z && z - r < b.max.z) return true;
    }
    return false;
  }
}

// ── Car driving physics controller ──
export class CarController {
  constructor(car, colliders, { acceleration = 8.5, maxSpeed = 22.0, brake = 16.0, turnRate = 1.8 } = {}) {
    this.car = car;
    this.colliders = colliders;
    this.acceleration = acceleration;
    this.maxSpeed = maxSpeed;
    this.brake = brake;
    this.turnRate = turnRate;
    this.speed = 0;
    this.steering = 0;
  }

  setColliders(arr) {
    this.colliders = arr || [];
  }

  update(dt, input) {
    const a = input.axis();
    const forward = a.y; // -1..1
    const steer = a.x;   // -1..1

    // Acceleration & Braking
    if (forward > 0.1) {
      this.speed = Math.min(this.maxSpeed, this.speed + this.acceleration * dt * forward);
    } else if (forward < -0.1) {
      this.speed = Math.max(-this.maxSpeed * 0.4, this.speed + this.brake * dt * forward);
    } else {
      // Slow down naturally (engine braking/friction)
      const friction = 4.0 * dt;
      if (Math.abs(this.speed) < friction) this.speed = 0;
      else this.speed -= Math.sign(this.speed) * friction;
    }

    // Steering (dependent on speed, like a real car)
    const steerEffectiveness = Math.min(Math.abs(this.speed) / 3.0, 1.0);
    this.steering = steer;
    if (Math.abs(this.speed) > 0.1) {
      const turn = -this.steering * this.turnRate * steerEffectiveness * Math.sign(this.speed) * dt;
      this.car.rotation.y += turn;
    }

    // Position updates
    const dirX = Math.sin(this.car.rotation.y);
    const dirZ = Math.cos(this.car.rotation.y);
    const dx = dirX * this.speed * dt;
    const dz = dirZ * this.speed * dt;

    const newX = this.car.position.x + dx;
    const newZ = this.car.position.z + dz;

    // Boundary check for car box
    const carBox = new THREE.Box3(
      new THREE.Vector3(newX - 1.2, 0.1, newZ - 1.5),
      new THREE.Vector3(newX + 1.2, 1.8, newZ + 1.5)
    );

    let blocked = false;
    for (const c of this.colliders) {
      if (carBox.intersectsBox(c)) { blocked = true; break; }
    }

    if (!blocked) {
      this.car.position.x = newX;
      this.car.position.z = newZ;
    } else {
      this.speed *= -0.3; // Bounce off obstacles
    }
  }
}
