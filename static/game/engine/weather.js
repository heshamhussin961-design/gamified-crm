import * as THREE from 'three';

export class WeatherSystem {
  constructor() {
    this.type = 'clear'; // 'clear' | 'rain'
    this.nextChange = 420; // seconds of clear weather before first change (~7 min)
    this.particles = null;
    this.geom = null;
    this.count = 1000;
    this.speed = 22;
    this.scene = null;
  }

  setup(scene) {
    this.scene = scene;
    if (this.particles && this.particles.parent) {
      this.particles.parent.remove(this.particles);
    }

    // Build rain particle geometry
    this.geom = new THREE.BufferGeometry();
    const posArr = new Float32Array(this.count * 3);
    for (let i = 0; i < this.count; i++) {
      posArr[i * 3] = (Math.random() - 0.5) * 50;
      posArr[i * 3 + 1] = Math.random() * 25;
      posArr[i * 3 + 2] = (Math.random() - 0.5) * 50;
    }
    this.geom.setAttribute('position', new THREE.BufferAttribute(posArr, 3));

    // Simple rain material
    const mat = new THREE.PointsMaterial({
      color: 0xaaccff,
      size: 0.15,
      transparent: true,
      opacity: 0.45,
      depthWrite: false,
    });

    this.particles = new THREE.Points(this.geom, mat);
    this.particles.visible = false;
    scene.add(this.particles);
  }

  update(dt, playerPos) {
    this.nextChange -= dt;
    if (this.nextChange <= 0) {
      this.type = this.type === 'clear' ? 'rain' : 'clear';
      // Rain is a short event (1.5-3 min); clear skies last much longer (6-12 min)
      this.nextChange = this.type === 'rain'
        ? 90 + Math.random() * 90
        : 360 + Math.random() * 360;
      if (this.particles) {
        this.particles.visible = (this.type === 'rain');
      }
    }

    if (this.type !== 'rain' || !this.particles || !playerPos) return;

    // Follow the player's position to stay centered
    this.particles.position.set(playerPos.x, 0, playerPos.z);

    const pos = this.geom.attributes.position.array;
    for (let i = 0; i < this.count; i++) {
      pos[i * 3 + 1] -= this.speed * dt; // Fall Y
      // Wind drift X
      pos[i * 3] -= 3 * dt;

      // Wrap if falling below ground or drifting too far
      if (pos[i * 3 + 1] < 0 || Math.abs(pos[i * 3]) > 25) {
        pos[i * 3 + 1] = 20 + Math.random() * 5;
        pos[i * 3] = (Math.random() - 0.5) * 50;
        pos[i * 3 + 2] = (Math.random() - 0.5) * 50;
      }
    }
    this.geom.attributes.position.needsUpdate = true;
  }
}