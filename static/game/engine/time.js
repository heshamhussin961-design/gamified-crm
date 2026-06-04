import * as THREE from 'three';

export class TimeCycle {
  constructor(duration = 300) {
    this.phase = 0.35; // 0=midnight, 0.25=sunrise, 0.5=noon, 0.75=sunset
    this.duration = duration;
    this.sun = null;
    this.ambient = null;
    this.hemi = null;
    this.scene = null;
    this.windowMaterials = [];
  }

  setup(scene, sun, ambient, hemi) {
    this.scene = scene;
    this.sun = sun;
    this.ambient = ambient;
    this.hemi = hemi;
    this.windowMaterials = [];
    
    // Find all window materials in the scene for night-time neon glow
    scene.traverse(o => {
      if (o.isMesh && o.material) {
        const mats = Array.isArray(o.material) ? o.material : [o.material];
        for (const m of mats) {
          if (m.name && m.name.toLowerCase().includes('window') && !this.windowMaterials.includes(m)) {
            this.windowMaterials.push(m);
            // Ensure material has emissive support
            if (m.emissive) m.emissive.setHex(0x000000);
          }
        }
      }
    });
  }

  update(dt) {
    this.phase = (this.phase + (dt / this.duration)) % 1.0;
    
    if (!this.sun || !this.scene) return;

    // Sun moves in circular arc
    const angle = this.phase * Math.PI * 2;
    this.sun.position.set(Math.cos(angle) * 120, Math.sin(angle) * 120, 60);

    const isNight = this.phase < 0.22 || this.phase > 0.78;
    const isSunset = this.phase >= 0.65 && this.phase <= 0.78;
    const isSunrise = this.phase >= 0.22 && this.phase <= 0.35;

    let intensity = 0;
    let bgColor = new THREE.Color(0x0c0f1a);
    let fogColor = new THREE.Color(0x0c0f1a);
    let ambIntensity = 0.15;
    let hemiIntensity = 0.15;

    if (isNight) {
      intensity = 0.05;
      bgColor.setHex(0x070913);
      fogColor.setHex(0x070913);
      this.windowMaterials.forEach(m => {
        if (m.emissive) {
          m.emissive.setHex(0xD4A847); // Warm company gold window lights
          m.emissiveIntensity = 1.6;
        }
      });
    } else if (isSunset) {
      const t = (this.phase - 0.65) / 0.13; // 0..1 transition
      intensity = THREE.MathUtils.lerp(1.0, 0.1, t);
      bgColor.lerpColors(new THREE.Color(0xf59e0b), new THREE.Color(0x070913), t);
      fogColor.copy(bgColor);
      ambIntensity = THREE.MathUtils.lerp(0.62, 0.2, t);
      hemiIntensity = THREE.MathUtils.lerp(0.45, 0.2, t);
      this.windowMaterials.forEach(m => {
        if (m.emissive) {
          m.emissive.setHex(0xD4A847);
          m.emissiveIntensity = t * 1.6;
        }
      });
    } else if (isSunrise) {
      const t = (this.phase - 0.22) / 0.13; // 0..1 transition
      intensity = THREE.MathUtils.lerp(0.1, 1.0, t);
      bgColor.lerpColors(new THREE.Color(0x070913), new THREE.Color(0x9ec9e8), t);
      fogColor.copy(bgColor);
      ambIntensity = THREE.MathUtils.lerp(0.2, 0.62, t);
      hemiIntensity = THREE.MathUtils.lerp(0.2, 0.45, t);
      this.windowMaterials.forEach(m => {
        if (m.emissive) {
          m.emissive.setHex(0xD4A847);
          m.emissiveIntensity = (1 - t) * 1.6;
        }
      });
    } else {
      // Day
      intensity = 1.05;
      bgColor.setHex(0x9ec9e8);
      fogColor.setHex(0x9ec9e8);
      ambIntensity = 0.62;
      hemiIntensity = 0.45;
      this.windowMaterials.forEach(m => {
        if (m.emissive) {
          m.emissiveIntensity = 0.0;
        }
      });
    }

    this.sun.intensity = intensity;
    this.scene.background = bgColor;
    if (this.scene.fog) {
      this.scene.fog.color.copy(fogColor);
    }
    if (this.ambient) this.ambient.intensity = ambIntensity;
    if (this.hemi) this.hemi.intensity = hemiIntensity;
  }
}
