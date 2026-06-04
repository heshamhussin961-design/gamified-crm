export class SoundSynth {
  constructor() {
    this.ctx = null;
    this.muted = localStorage.getItem('alsaeb_muted_3d') === '1';
    this.engineOsc = null;
    this.engineGain = null;
    this.ambOsc = null;
    this.ambGain = null;
    this.cityNoise = null;
    this.cityGain = null;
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
      this.startCityAmbience();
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
    this.stopCityAmbience();
  }

  // ── City wash: looping filtered noise = distant traffic/crowd ──
  startCityAmbience() {
    if (this.muted || !this.ctx || this.cityNoise) return;
    this.unlock();
    const ctx = this.ctx;
    // 2s of brown-ish noise, looped
    const len = ctx.sampleRate * 2;
    const buf = ctx.createBuffer(1, len, ctx.sampleRate);
    const data = buf.getChannelData(0);
    let last = 0;
    for (let i = 0; i < len; i++) {
      const white = Math.random() * 2 - 1;
      last = (last + 0.02 * white) / 1.02;   // brown noise integrator
      data[i] = last * 3.5;
    }
    const src = ctx.createBufferSource();
    src.buffer = buf; src.loop = true;

    const filter = ctx.createBiquadFilter();
    filter.type = 'bandpass';
    filter.frequency.setValueAtTime(420, ctx.currentTime);
    filter.Q.setValueAtTime(0.6, ctx.currentTime);

    const gain = ctx.createGain();
    gain.gain.setValueAtTime(0.0, ctx.currentTime);
    gain.gain.linearRampToValueAtTime(0.05, ctx.currentTime + 2.5); // gentle fade-in

    // slow LFO so the wash breathes like real traffic
    const lfo = ctx.createOscillator();
    const lfoGain = ctx.createGain();
    lfo.frequency.setValueAtTime(0.08, ctx.currentTime);
    lfoGain.gain.setValueAtTime(0.02, ctx.currentTime);
    lfo.connect(lfoGain); lfoGain.connect(gain.gain);
    lfo.start();

    src.connect(filter); filter.connect(gain); gain.connect(ctx.destination);
    src.start();
    this.cityNoise = src; this.cityGain = gain; this.cityLfo = lfo;
  }

  stopCityAmbience() {
    if (this.cityNoise) { try { this.cityNoise.stop(); } catch (e) {} this.cityNoise = null; }
    if (this.cityLfo) { try { this.cityLfo.stop(); } catch (e) {} this.cityLfo = null; }
    this.cityGain = null;
  }

  // ── Two-tone car horn for ambient traffic ──
  playHonk(volume = 0.06) {
    if (this.muted || !this.ctx) return;
    this.unlock();
    const ctx = this.ctx;
    const dur = 0.18 + Math.random() * 0.12;
    [330, 415].forEach((freq, i) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'square';
      osc.frequency.setValueAtTime(freq * (0.98 + Math.random() * 0.04), ctx.currentTime);
      gain.gain.setValueAtTime(0.0001, ctx.currentTime);
      gain.gain.linearRampToValueAtTime(volume * (i ? 0.7 : 1), ctx.currentTime + 0.02);
      gain.gain.setValueAtTime(volume * (i ? 0.7 : 1), ctx.currentTime + dur - 0.04);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + dur);
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start(); osc.stop(ctx.currentTime + dur);
    });
  }
}
