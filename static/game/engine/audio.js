export class SoundSynth {
  constructor() {
    this.ctx = null;
    this.muted = localStorage.getItem('alsaeb_muted_3d') === '1';
    this.engineOsc = null;
    this.engineGain = null;
    this.ambOsc = null;
    this.ambGain = null;
  }

  init() {
    try {
      this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    } catch (e) {
      console.warn('Web Audio API not supported', e);
    }
  }

  unlock() {
    if (this.ctx && this.ctx.state === 'suspended') {
      this.ctx.resume();
    }
  }

  toggleMute() {
    this.muted = !this.muted;
    localStorage.setItem('alsaeb_muted_3d', this.muted ? '1' : '0');
    if (this.muted) {
      this.stopEngine();
      this.stopAmbient();
    } else {
      this.startAmbient();
    }
    return this.muted;
  }

  playBeep(freq = 440, duration = 0.1, volume = 0.05, type = 'sine') {
    if (this.muted || !this.ctx) return;
    this.unlock();
    const ctx = this.ctx;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = type;
    osc.frequency.setValueAtTime(freq, ctx.currentTime);
    gain.gain.setValueAtTime(volume, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + duration);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start();
    osc.stop(ctx.currentTime + duration);
  }

  playLevelUp() {
    if (this.muted || !this.ctx) return;
    this.unlock();
    const notes = [261.63, 329.63, 392.00, 523.25, 659.25, 783.99, 1046.50]; // Arpeggio C Major
    notes.forEach((freq, idx) => {
      setTimeout(() => {
        this.playBeep(freq, 0.4, 0.08, 'triangle');
      }, idx * 90);
    });
  }

  playCarZoom() {
    if (this.muted || !this.ctx) return;
    this.unlock();
    const ctx = this.ctx;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();

    osc.type = 'sawtooth';
    osc.frequency.setValueAtTime(80, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(320, ctx.currentTime + 0.6);

    gain.gain.setValueAtTime(0.06, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.6);

    osc.connect(gain);
    gain.connect(ctx.destination);

    osc.start();
    osc.stop(ctx.currentTime + 0.6);
  }

  startEngine() {
    if (this.muted || !this.ctx || this.engineOsc) return;
    this.unlock();
    const ctx = this.ctx;
    this.engineOsc = ctx.createOscillator();
    this.engineGain = ctx.createGain();

    this.engineOsc.type = 'sawtooth';
    this.engineOsc.frequency.setValueAtTime(45, ctx.currentTime); // Low engine idle rumble
    this.engineGain.gain.setValueAtTime(0.02, ctx.currentTime);

    const filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(130, ctx.currentTime);

    this.engineOsc.connect(filter);
    filter.connect(this.engineGain);
    this.engineGain.connect(ctx.destination);

    this.engineOsc.start();
  }

  updateEnginePitch(speedRatio) {
    if (!this.engineOsc || this.muted || !this.ctx) return;
    const pitch = 45 + speedRatio * 160; // Idle (45Hz) to top speed (205Hz)
    this.engineOsc.frequency.setValueAtTime(pitch, this.ctx.currentTime);
  }

  stopEngine() {
    if (this.engineOsc) {
      try { this.engineOsc.stop(); } catch(e) {}
      this.engineOsc = null;
    }
    this.engineGain = null;
  }

  startAmbient() {
    if (this.muted || !this.ctx || this.ambOsc) return;
    this.unlock();
    const ctx = this.ctx;
    this.ambOsc = ctx.createOscillator();
    this.ambGain = ctx.createGain();

    this.ambOsc.type = 'sine';
    this.ambOsc.frequency.setValueAtTime(65, ctx.currentTime); // low hum
    this.ambGain.gain.setValueAtTime(0.015, ctx.currentTime);

    const filter = ctx.createBiquadFilter();
    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(90, ctx.currentTime);

    this.ambOsc.connect(filter);
    filter.connect(this.ambGain);
    this.ambGain.connect(ctx.destination);

    this.ambOsc.start();
  }

  stopAmbient() {
    if (this.ambOsc) {
      try { this.ambOsc.stop(); } catch(e) {}
      this.ambOsc = null;
    }
    this.ambGain = null;
  }
}
