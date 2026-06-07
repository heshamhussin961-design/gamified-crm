// ═══════════════════════════════════════════════════════════════
//  QUALITY — device detection + responsive quality tiers
//  One source of truth for all perf-sensitive knobs. Everything else
//  (renderer, city density, draw distance, shadows) reads from here.
// ═══════════════════════════════════════════════════════════════

const isMobile = /Android|iPhone|iPad|iPod|Opera Mini|IEMobile|Mobile/i.test(navigator.userAgent)
  || (navigator.maxTouchPoints > 1 && window.innerWidth < 1024);

const hwThreads = navigator.hardwareConcurrency || (isMobile ? 4 : 8);
const deviceMem = navigator.deviceMemory || (isMobile ? 4 : 8);

// Tier: 'low' | 'mid' | 'high'
function detectTier() {
  if (isMobile) {
    return (hwThreads >= 8 && deviceMem >= 6) ? 'mid' : 'low';
  }
  if (hwThreads >= 8 && deviceMem >= 8) return 'high';
  if (hwThreads >= 4) return 'mid';
  return 'low';
}

const TIER = detectTier();

// Per-tier knobs. Tuned conservatively so 'low' stays smooth on phones.
const PRESETS = {
  low: {
    pixelRatio: Math.min(window.devicePixelRatio || 1, 1.25),
    antialias: false,
    shadows: false,
    shadowMapSize: 1024,
    drawDistance: 135,    // fog far / chunk radius basis — reveals more skyline
    fogNear: 55,
    chunkRadius: 3,       // how many chunk-rings to keep loaded
    maxLights: 0,         // extra dynamic point lights beyond sun
    treeDensity: 0.5,
    propDensity: 0.5,
    npcCount: 14,         // keep the city alive even on phones (instanced, cheap)
    realPedCount: 2,      // rigged human models (heavier — kept low on phones)
    trafficCount: 18,
    parkedCount: 10,      // static cars dropped along the curbs (cheap)
    birdCount: 12,
    instancedOnly: true,  // skip non-instanced decorative clones
  },
  mid: {
    pixelRatio: Math.min(window.devicePixelRatio || 1, 1.5),
    antialias: true,
    shadows: true,
    shadowMapSize: 2048,
    drawDistance: 210,
    fogNear: 95,
    chunkRadius: 4,
    maxLights: 6,
    treeDensity: 0.85,
    propDensity: 0.85,
    npcCount: 30,
    realPedCount: 6,
    trafficCount: 34,
    parkedCount: 24,
    birdCount: 24,
    instancedOnly: false,
  },
  high: {
    pixelRatio: Math.min(window.devicePixelRatio || 1, 2),
    antialias: true,
    shadows: true,
    shadowMapSize: 4096,
    drawDistance: 300,
    fogNear: 130,
    chunkRadius: 5,
    maxLights: 16,
    treeDensity: 1.0,
    propDensity: 1.0,
    npcCount: 55,
    realPedCount: 10,
    trafficCount: 50,
    parkedCount: 40,
    birdCount: 40,
    instancedOnly: false,
  },
};

export const Quality = {
  tier: TIER,
  isMobile,
  ...PRESETS[TIER],
  // Allow runtime override (settings menu later)
  set(tier) {
    if (!PRESETS[tier]) return;
    Object.assign(this, { tier }, PRESETS[tier]);
  },
  describe() {
    return `tier=${this.tier} mobile=${this.isMobile} threads=${hwThreads} mem=${deviceMem}GB dpr=${this.pixelRatio}`;
  },
};