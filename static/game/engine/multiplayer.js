import * as THREE from 'three';

export class MultiplayerManager {
  constructor(supabase, me, sceneManager) {
    this.supabase = supabase;
    this.me = me;
    this.sceneManager = sceneManager;
    this.channel = null;
    this.otherPlayers = new Map(); // id -> { group, targetPos, targetRotY, scene, lastUpdate }
    this.lastBroadcast = 0;

    // WebRTC Voice Chat V4
    this.isMuted = true;
    this.localStream = null;
    this.peerConnections = new Map(); // id -> RTCPeerConnection
    this.audioListener = null;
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
        this.initiateVoiceConnectionIfNeeded(payload.id);
      })
      .on('broadcast', { event: 'voice_signal' }, ({ payload }) => {
        if (!payload || payload.to !== this.me.id) return;
        this.handleVoiceSignal(payload);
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

  broadcast(player, currentSceneName, mode, isMoving, vcolor) {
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
        vcolor: vcolor != null ? vcolor : null, // paint of the player's car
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

    // Show the player as a car when driving, as an avatar when walking.
    if (entry.carMesh) {
      const driving = p.mode === 'drive';
      entry.carMesh.visible = driving;
      if (entry.body) entry.body.visible = !driving;
      if (entry.head) entry.head.visible = !driving;
      if (driving && p.vcolor != null && entry.carBody) {
        const hex = typeof p.vcolor === 'string' ? parseInt(p.vcolor) : p.vcolor;
        if (!Number.isNaN(hex)) entry.carBody.material.color.setHex(hex);
      }
    }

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

        // Emissive glow based on volume level V4
        if (entry.analyser && entry.body && entry.body.material) {
          const dataArray = new Uint8Array(entry.analyser.frequencyBinCount);
          entry.analyser.getByteFrequencyData(dataArray);
          let sum = 0;
          for (let i = 0; i < dataArray.length; i++) sum += dataArray[i];
          const average = sum / dataArray.length;
          const isSpeaking = average > 10; // threshold
          entry.body.material.emissiveIntensity = isSpeaking ? 1.0 : 0.2;
        }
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

    // Hidden car body shown only while this player is driving.
    const carMesh = new THREE.Group();
    const carBody = new THREE.Mesh(
      new THREE.BoxGeometry(2, 0.9, 4.2),
      new THREE.MeshStandardMaterial({ color, metalness: 0.6, roughness: 0.3 }));
    carBody.position.y = 0.6; carMesh.add(carBody);
    const carCab = new THREE.Mesh(
      new THREE.BoxGeometry(1.6, 0.7, 2.0),
      new THREE.MeshStandardMaterial({ color: 0x222831, metalness: 0.4 }));
    carCab.position.set(0, 1.3, -0.3); carMesh.add(carCab);
    carMesh.visible = false;
    group.add(carMesh);

    return { group, body, head, sprite, carMesh, carBody };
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

    // Stop local mic stream V4
    if (this.localStream) {
      this.localStream.getTracks().forEach(t => t.stop());
      this.localStream = null;
    }

    // Close peer connections V4
    this.peerConnections.forEach(pc => pc.close());
    this.peerConnections.clear();

    for (const entry of this.otherPlayers.values()) {
      if (entry.group.parent) entry.group.parent.remove(entry.group);
      if (entry.audioEl) entry.audioEl.remove();
      if (entry.spatialAudioNode) entry.spatialAudioNode.disconnect();
    }
    this.otherPlayers.clear();
  }

  // ═══════════════════════════════════════════════════════════
  // WebRTC Spatial Voice Chat Helpers
  // ═══════════════════════════════════════════════════════════

  async toggleMute() {
    this.isMuted = !this.isMuted;

    // Update DOM mic button status
    const micBtn = document.getElementById('hud-mic-btn');
    const micIcon = document.getElementById('hud-mic-icon');
    if (micBtn && micIcon) {
      if (this.isMuted) {
        micBtn.classList.remove('active');
        micBtn.classList.add('muted');
        micIcon.textContent = '🔇';
        micBtn.setAttribute('title', window.t ? window.t('voice_unmute') : 'Unmute Mic');
      } else {
        micBtn.classList.add('active');
        micBtn.classList.remove('muted');
        micIcon.textContent = '🎤';
        micBtn.setAttribute('title', window.t ? window.t('voice_mute') : 'Mute Mic');
      }
    }

    if (this.isMuted) {
      if (this.localStream) {
        this.localStream.getAudioTracks().forEach(t => t.enabled = false);
      }
      console.log('[voice] mic muted');
      if (window.notify) window.notify('🔇 تم كتم الميكروفون', 'info');
    } else {
      // Resume context if suspended
      if (this.audioListener && this.audioListener.context && this.audioListener.context.state === 'suspended') {
        this.audioListener.context.resume();
      }

      if (!this.localStream) {
        try {
          this.localStream = await navigator.mediaDevices.getUserMedia({ audio: true });
          console.log('[voice] mic captured successfully');
        } catch (err) {
          console.error('[voice] mic access denied:', err);
          this.isMuted = true;
          if (micBtn && micIcon) {
            micBtn.classList.remove('active');
            micBtn.classList.add('muted');
            micIcon.textContent = '🔇';
          }
          if (window.toast) {
            window.toast(window.t ? window.t('voice_permission_denied') : 'Microphone permission denied', 'error');
          }
          return;
        }
      }

      this.localStream.getAudioTracks().forEach(t => t.enabled = true);
      if (window.notify) window.notify('🎤 تم تفعيل الميكروفون', 'success');

      // Add track to existing connections
      const audioTrack = this.localStream.getAudioTracks()[0];
      this.peerConnections.forEach((pc, peerId) => {
        const senders = pc.getSenders();
        const hasTrack = senders.some(s => s.track && s.track.kind === 'audio');
        if (!hasTrack) {
          pc.addTrack(audioTrack, this.localStream);
          pc.createOffer()
            .then(offer => pc.setLocalDescription(offer))
            .then(() => {
              this.sendVoiceSignal(peerId, {
                type: 'offer',
                offer: pc.localDescription
              });
            })
            .catch(err => console.error('[voice] Error renegotiating offer:', err));
        } else {
          senders.forEach(s => {
            if (s.track && s.track.kind === 'audio') s.track.enabled = true;
          });
        }
      });

      // Initiate to active players
      this.otherPlayers.forEach((entry, peerId) => {
        this.initiateVoiceConnectionIfNeeded(peerId);
      });
    }
  }

  initiateVoiceConnectionIfNeeded(peerId) {
    if (this.isMuted) return;
    if (this.peerConnections.has(peerId)) return;

    // Lexicographically smaller ID initiates
    if (this.me.id < peerId) {
      console.log(`[voice] Initiating WebRTC to ${peerId}`);
      this.getOrCreatePeerConnection(peerId, true);
    }
  }

  getOrCreatePeerConnection(peerId, isInitiator = false) {
    if (this.peerConnections.has(peerId)) {
      return this.peerConnections.get(peerId);
    }

    const pc = new RTCPeerConnection({
      iceServers: [
        { urls: 'stun:stun.l.google.com:19302' },
        { urls: 'stun:stun1.l.google.com:19302' }
      ]
    });

    this.peerConnections.set(peerId, pc);

    if (this.localStream) {
      this.localStream.getAudioTracks().forEach(track => {
        pc.addTrack(track, this.localStream);
      });
    }

    pc.onicecandidate = (event) => {
      if (event.candidate) {
        this.sendVoiceSignal(peerId, {
          type: 'candidate',
          candidate: event.candidate
        });
      }
    };

    pc.ontrack = (event) => {
      console.log(`[voice] Track received from ${peerId}`);
      this.handleRemoteTrack(peerId, event);
    };

    if (isInitiator) {
      pc.createOffer()
        .then(offer => pc.setLocalDescription(offer))
        .then(() => {
          this.sendVoiceSignal(peerId, {
            type: 'offer',
            offer: pc.localDescription
          });
        })
        .catch(err => console.error('[voice] Error creating offer:', err));
    }

    return pc;
  }

  sendVoiceSignal(to, payload) {
    if (!this.channel) return;
    this.channel.send({
      type: 'broadcast',
      event: 'voice_signal',
      payload: {
        from: this.me.id,
        to: to,
        ...payload
      }
    });
  }

  async handleVoiceSignal(payload) {
    const { from, type, offer, answer, candidate } = payload;
    const pc = this.getOrCreatePeerConnection(from, false);

    try {
      if (type === 'offer') {
        await pc.setRemoteDescription(new RTCSessionDescription(offer));
        const ans = await pc.createAnswer();
        await pc.setLocalDescription(ans);
        this.sendVoiceSignal(from, {
          type: 'answer',
          answer: pc.localDescription
        });
      } else if (type === 'answer') {
        await pc.setRemoteDescription(new RTCSessionDescription(answer));
      } else if (type === 'candidate') {
        if (candidate) {
          await pc.addIceCandidate(new RTCIceCandidate(candidate));
        }
      }
    } catch (err) {
      console.error('[voice] Error handling voice signal:', err);
    }
  }

  handleRemoteTrack(peerId, event) {
    const entry = this.otherPlayers.get(peerId);
    if (!entry) {
      console.warn(`[voice] Track from untracked player ${peerId}`);
      return;
    }

    if (entry.audioEl) entry.audioEl.remove();
    if (entry.spatialAudioNode) {
      entry.group.remove(entry.spatialAudioNode);
      entry.spatialAudioNode.disconnect();
    }

    const mediaStream = new MediaStream([event.track]);

    // Create background element to keep track active
    const audioEl = document.createElement('audio');
    audioEl.autoplay = true;
    audioEl.srcObject = mediaStream;
    audioEl.style.display = 'none';
    document.body.appendChild(audioEl);
    entry.audioEl = audioEl;

    try {
      if (!this.audioListener) {
        this.audioListener = new THREE.AudioListener();
        if (this.sceneManager && this.sceneManager.camera) {
          this.sceneManager.camera.add(this.audioListener);
        }
      }

      const spatialAudio = new THREE.PositionalAudio(this.audioListener);
      spatialAudio.setMediaStreamSource(mediaStream);
      spatialAudio.setRefDistance(3.0);
      spatialAudio.setMaxDistance(25.0);
      spatialAudio.setRolloffFactor(1.5);

      entry.group.add(spatialAudio);
      entry.spatialAudioNode = spatialAudio;

      // Audio Analyser node to detect voice levels for 3D body glow V4
      const audioCtx = this.audioListener.context;
      const source = audioCtx.createMediaStreamSource(mediaStream);
      const analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      source.connect(analyser);
      entry.analyser = analyser;

      audioEl.muted = true; // Mute DOM element to play through spatial node only
      console.log(`[voice] Positional audio set up for ${peerId}`);
    } catch (err) {
      console.warn('[voice] Spatial audio setup failed, falling back to stereo:', err);
      audioEl.muted = false; // Regular stereo
    }
  }
}
