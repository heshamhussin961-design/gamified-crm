import * as THREE from 'three';

export class MultiplayerManager {
  constructor(supabase, me, sceneManager) {
    this.supabase = supabase;
    this.me = me;
    this.sceneManager = sceneManager;
    this.channel = null;
    this.otherPlayers = new Map(); // id -> { group, targetPos, targetRotY, scene, lastUpdate }
    this.lastBroadcast = 0;
  }

  connect() {
    if (!this.supabase || !this.me) return;

    this.channel = this.supabase.channel('game3d_world', {
      config: { broadcast: { self: false } },
    });

    this.channel
      .on('broadcast', { event: 'pos' }, ({ payload }) => {
        if (!payload || payload.id === this.me.id) return;
        this.updateOtherPlayer(payload);
      })
      .on('broadcast', { event: 'highfive' }, ({ payload }) => {
        if (payload && payload.to === this.me.id && window.notify) {
          window.notify('🤝 ' + (payload.fromName || 'زميل') + ' عمل لك Hi-5!', 'success');
          if (this.sceneManager && this.sceneManager.player) {
            this.sceneManager.spawnConfetti(this.sceneManager.player.position, 0xfbbf24, 25);
          }
        }
      })
      .on('presence', { event: 'leave' }, ({ leftPresences }) => {
        for (const p of leftPresences) {
          if (p.user_id) this.removeOtherPlayer(p.user_id);
        }
      })
      .subscribe(async (status) => {
        if (status === 'SUBSCRIBED') {
          await this.channel.track({ user_id: this.me.id, name: this.me.full_name });
          console.log('[multiplayer] connected presence');
        }
      });
  }

  broadcast(player, currentSceneName, mode, isMoving) {
    if (!this.channel || !player || !this.me) return;
    const now = performance.now();
    if (now - this.lastBroadcast < 100) return; // 10Hz limit
    this.lastBroadcast = now;

    this.channel.send({
      type: 'broadcast',
      event: 'pos',
      payload: {
        id: this.me.id,
        name: this.me.full_name || 'مجهول',
        scene: currentSceneName,
        x: player.position.x,
        y: player.position.y,
        z: player.position.z,
        ry: player.rotation.y,
        mode: mode, // walk/drive
        moving: isMoving,
      }
    });
  }

  updateOtherPlayer(p) {
    let entry = this.otherPlayers.get(p.id);
    if (!entry) {
      const ghost = this.createGhostMesh(p.name, this.colorFromId(p.id));
      entry = { ...ghost, targetPos: new THREE.Vector3(), targetRotY: 0, scene: p.scene, lastUpdate: 0 };
      this.otherPlayers.set(p.id, entry);
    }
    entry.targetPos.set(p.x, p.y, p.z);
    entry.targetRotY = p.ry;
    entry.scene = p.scene;
    entry.lastUpdate = performance.now();

    // Check if player is in our current scene
    const currentScene = this.sceneManager.currentScene;
    if (currentScene && p.scene === this.sceneManager.currentSceneName) {
      if (entry.group.parent !== currentScene.threeScene) {
        if (entry.group.parent) entry.group.parent.remove(entry.group);
        currentScene.threeScene.add(entry.group);
        entry.group.position.copy(entry.targetPos);
      }
    } else {
      // Remove if in a different scene
      if (entry.group.parent) entry.group.parent.remove(entry.group);
    }
  }

  removeOtherPlayer(id) {
    const entry = this.otherPlayers.get(id);
    if (!entry) return;
    if (entry.group.parent) entry.group.parent.remove(entry.group);
    this.otherPlayers.delete(id);
  }

  update(dt) {
    const now = performance.now();
    const currentScene = this.sceneManager.currentScene;

    for (const [id, entry] of this.otherPlayers.entries()) {
      // Remove stale players (no updates for 8 seconds)
      if (now - entry.lastUpdate > 8000) {
        this.removeOtherPlayer(id);
        continue;
      }

      // Add to scene if matching
      if (currentScene && entry.scene === this.sceneManager.currentSceneName && entry.group.parent !== currentScene.threeScene) {
        if (entry.group.parent) entry.group.parent.remove(entry.group);
        currentScene.threeScene.add(entry.group);
      }

      if (entry.group.parent) {
        // Interpolate position and rotation
        entry.group.position.lerp(entry.targetPos, 0.18);
        let diff = entry.targetRotY - entry.group.rotation.y;
        while (diff > Math.PI) diff -= Math.PI * 2;
        while (diff < -Math.PI) diff += Math.PI * 2;
        entry.group.rotation.y += diff * 0.18;
      }
    }
  }

  createGhostMesh(name, color) {
    const group = new THREE.Group();
    // Capsule body
    const body = new THREE.Mesh(
      new THREE.CapsuleGeometry(0.3, 0.9, 6, 12),
      new THREE.MeshStandardMaterial({
        color,
        transparent: true,
        opacity: 0.8,
        roughness: 0.5,
        emissive: color,
        emissiveIntensity: 0.2
      })
    );
    body.position.y = 0.9;
    group.add(body);

    // Sphere head
    const head = new THREE.Mesh(
      new THREE.SphereGeometry(0.24, 16, 16),
      new THREE.MeshStandardMaterial({ color: 0xffe0b2, roughness: 0.5 })
    );
    head.position.y = 1.65;
    group.add(head);

    // Sprite label
    const canvas = document.createElement('canvas');
    canvas.width = 256; canvas.height = 64;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = 'rgba(15,18,30,0.85)';
    if (ctx.roundRect) {
      ctx.beginPath(); ctx.roundRect(0, 0, 256, 64, 12); ctx.fill();
    } else {
      ctx.fillRect(0, 0, 256, 64);
    }
    ctx.fillStyle = '#fff';
    ctx.font = 'bold 22px system-ui';
    ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText(name, 128, 32);

    const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), depthTest: false }));
    sprite.scale.set(1.8, 0.45, 1);
    sprite.position.y = 2.3;
    group.add(sprite);

    return { group, body, sprite };
  }

  colorFromId(id) {
    let h = 0;
    for (let i = 0; i < (id || '').length; i++) h = (h * 31 + id.charCodeAt(i)) >>> 0;
    const hue = (h % 360) / 360;
    const c = new THREE.Color();
    c.setHSL(hue, 0.6, 0.55);
    return c.getHex();
  }

  tryHighFive() {
    if (!this.me || !this.channel || !this.sceneManager.player) return;
    let nearest = null, bestDist = 3.0;
    const playerPos = this.sceneManager.player.position;

    for (const [id, entry] of this.otherPlayers.entries()) {
      if (!entry.group.parent) continue;
      const d = playerPos.distanceTo(entry.group.position);
      if (d < bestDist) {
        bestDist = d; nearest = id;
      }
    }

    if (!nearest) {
      if (window.notify) window.notify('🤝 محدش قريب منك للـ Hi-5', 'info');
      return;
    }

    this.channel.send({
      type: 'broadcast',
      event: 'highfive',
      payload: { from: this.me.id, fromName: this.me.full_name, to: nearest }
    });

    if (window.notify) window.notify('🤝 عملت Hi-5 لزميلك!', 'success');
    if (this.sceneManager && this.sceneManager.spawnConfetti) {
      this.sceneManager.spawnConfetti(playerPos, 0xfbbf24, 15);
    }
  }

  cleanup() {
    if (this.channel) {
      this.channel.unsubscribe();
      this.channel = null;
    }
    for (const entry of this.otherPlayers.values()) {
      if (entry.group.parent) entry.group.parent.remove(entry.group);
    }
    this.otherPlayers.clear();
  }
}
