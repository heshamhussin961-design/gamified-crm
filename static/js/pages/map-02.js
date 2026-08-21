/* ══════════════════════════════════════════════════════════
 *  اتستخرج من templates/map.html — بلوك 2 من 2
 * ══════════════════════════════════════════════════════════
 *  الكود **مانتقلش فيه حرف**. الاستخراج عشان الـCSP الصارم
 *  يمنع السكربت الـinline، مش عشان إعادة تنظيم — فمتعيدش
 *  ترتيبه من غير داعي، والترتيب في الصفحة مهم زي ما هو.
 *  الأداة: tools/extract_inline_scripts.js
 * ══════════════════════════════════════════════════════════ */
// ═══════════════════════════════════════════════════════════════
//  MILESTONES — Dubai districts (mirrored on backend MAP_MILESTONES)
// ═══════════════════════════════════════════════════════════════
const MILESTONES = [
  { lv:1, key:'deira', idx:0, name:'Deira', name_ar:'ديرة', name_en:'Deira', title:'مبتدئ', title_en:'Rookie', icon:'🌅',
    desc:'بداية الرحلة من قلب دبي القديمة', desc_en:'Where the journey begins, in old Dubai',
    xpReq:0, rewardXp:0, rewardCoins:0,
    streets:['Al Maktoum Road','Al Rigga Road','Naif Street'],
    cafes:[{n:'Arabian Tea House',i:'☕'},{n:'Bayt Al Wakeel',i:'🍽️'},{n:'Al Ustad Special Kabab',i:'🥙'}] },
  { lv:2, key:'bur_dubai', idx:1, name:'Bur Dubai', name_ar:'بر دبي', name_en:'Bur Dubai', title:'متدرب', title_en:'Trainee', icon:'🕌',
    desc:'تعلم أساسيات المبيعات في السوق التراثي', desc_en:'Learn sales basics in the historic souk',
    xpReq:200, rewardXp:50, rewardCoins:25,
    streets:['Khalid Bin Al Waleed Road','Bank Street','Al Fahidi Street'],
    cafes:[{n:'Ravi Restaurant',i:'🍛'},{n:'XVA Cafe',i:'☕'},{n:'Local House',i:'🫖'}],
    branch:{ icon:'📞', name:'فرع المكالمات', name_en:'Calls Branch', desc:'اعمل 10 مكالمات', desc_en:'Make 10 calls' } },
  { lv:3, key:'karama', idx:2, name:'Karama', name_ar:'الكرامة', name_en:'Karama', title:'باحث', title_en:'Seeker', icon:'🏘️',
    desc:'تواصل مع أول عملائك', desc_en:'Reach out to your first clients',
    xpReq:500, rewardXp:100, rewardCoins:50,
    streets:['Trade Centre Road','14th Street','Zabeel Road'],
    cafes:[{n:'Calicut Paragon',i:'🐟'},{n:'Aroos Damascus',i:'🥙'},{n:'Saravanaa Bhavan',i:'🍛'}] },
  { lv:4, key:'al_quoz', idx:3, name:'Al Quoz', name_ar:'القوز', name_en:'Al Quoz', title:'صياد ليدز', title_en:'Lead Hunter', icon:'🎯',
    desc:'بدأت تصطاد ليدز بشكل احترافي', desc_en:'You hunt leads like a pro',
    xpReq:1000, rewardXp:150, rewardCoins:75,
    streets:['Sheikh Zayed Road','Al Asayel Street','Alserkal Avenue'],
    cafes:[{n:'Tom & Serg',i:'☕'},{n:'Common Grounds',i:'🥐'},{n:'Wild & The Moon',i:'🌿'}],
    branch:{ icon:'💬', name:'فرع واتساب', name_en:'WhatsApp Branch', desc:'ابعت 50 رسالة', desc_en:'Send 50 messages' } },
  { lv:5, key:'business_bay', idx:4, name:'Business Bay', name_ar:'الخليج التجاري', name_en:'Business Bay', title:'محترف', title_en:'Pro', icon:'🏢',
    desc:'دخلت قلب الأعمال في دبي', desc_en:"You're in Dubai's business core",
    xpReq:2000, rewardXp:250, rewardCoins:150,
    streets:['Marasi Drive','Al Abraj Street','Bay Avenue'],
    cafes:[{n:'% Arabica',i:'☕'},{n:"Tania's Teahouse",i:'🫖'},{n:'The Sum of Us',i:'🥗'}] },
  { lv:6, key:'dubai_marina', idx:5, name:'Dubai Marina', name_ar:'دبي مارينا', name_en:'Dubai Marina', title:'خبير', title_en:'Expert', icon:'🛥️',
    desc:'تتعامل مع عملاء فاخرين على البحر', desc_en:'You handle luxury clients by the waterfront',
    xpReq:3500, rewardXp:400, rewardCoins:250,
    streets:['Marina Walk','The Walk JBR','King Salman Street'],
    cafes:[{n:'Brew & Co',i:'☕'},{n:'Stay Caffeinated',i:'☕'},{n:'PINZA!',i:'🍕'}],
    branch:{ icon:'🤝', name:'فرع الاجتماعات', name_en:'Meetings Branch', desc:'احجز 20 اجتماع', desc_en:'Book 20 meetings' } },
  { lv:7, key:'downtown_dubai', idx:6, name:'Downtown Dubai', name_ar:'وسط مدينة دبي', name_en:'Downtown Dubai', title:'بائع نجم', title_en:'Star Seller', icon:'✨',
    desc:'تبيع في أرقى المناطق', desc_en:'You sell in the most prestigious zones',
    xpReq:5500, rewardXp:600, rewardCoins:400,
    streets:['Mohammed Bin Rashid Blvd','Burj Khalifa Blvd','Emaar Boulevard'],
    cafes:[{n:'% Arabica Downtown',i:'☕'},{n:'Karak House',i:'🫖'},{n:'Boston Lane',i:'☕'}] },
  { lv:8, key:'jbr', idx:7, name:'JBR', name_ar:'شاطئ جميرا', name_en:'JBR Beachfront', title:'نخبة', title_en:'Elite', icon:'🏖️',
    desc:'فاخر على فاخر — عملاؤك من النخبة', desc_en:'Premium on premium — your clients are elite',
    xpReq:8000, rewardXp:800, rewardCoins:600,
    streets:['The Walk','The Beach','JBR Beachfront'],
    cafes:[{n:'PappaRoti',i:'🥐'},{n:"Bert's Cafe",i:'🍰'},{n:'Brew Cafe JBR',i:'☕'}],
    branch:{ icon:'💎', name:'فرع الصفقات الكبيرة', name_en:'Big Deals Branch', desc:'اقفل صفقة 1M+', desc_en:'Close a 1M+ deal' } },
  { lv:9, key:'palm_jumeirah', idx:8, name:'Palm Jumeirah', name_ar:'نخلة جميرا', name_en:'Palm Jumeirah', title:'ملك المبيعات', title_en:'Sales King', icon:'🌴',
    desc:'الجزيرة الأشهر في العالم تحت قدميك', desc_en:"The world's most famous island is yours",
    xpReq:11000, rewardXp:1000, rewardCoins:1000,
    streets:['Atlantis Boulevard','Crescent Road','East Crescent'],
    cafes:[{n:'Cafe Isan',i:'🍜'},{n:'Espresso Lab',i:'☕'},{n:'101 Lounge',i:'🍽️'}] },
  { lv:10, key:'burj_khalifa', idx:9, name:'Burj Khalifa', name_ar:'برج خليفة', name_en:'Burj Khalifa', title:'الأسطورة', title_en:'The Legend', icon:'👑',
    desc:'القمة! أعلى منصب في AL SAEB', desc_en:'The summit! Highest rank at AL SAEB',
    xpReq:15000, rewardXp:2000, rewardCoins:2500,
    streets:['At The Top — Lvl 124','Sky Lounge — Lvl 148','The Lounge — Lvl 152'],
    cafes:[{n:'At.mosphere Lounge',i:'🥂'},{n:'The Lounge',i:'🍾'},{n:'Armani/Caffé',i:'☕'}] },
];

const BRANCH_META = {
  calls:     { icon:'📞', name_ar:'سيد المكالمات',      name_en:'Master Caller',   desc_ar:'اعمل 10 مكالمات',          desc_en:'Make 10 calls' },
  whatsapp:  { icon:'💬', name_ar:'ساحر الواتساب',       name_en:'WhatsApp Wizard', desc_ar:'ابعت 50 رسالة',            desc_en:'Send 50 messages' },
  meetings:  { icon:'🤝', name_ar:'محترف الاجتماعات',     name_en:'Meeting Pro',     desc_ar:'احجز 20 اجتماع',           desc_en:'Book 20 meetings' },
  big_deals: { icon:'💎', name_ar:'صائد الصفقات الكبيرة', name_en:'Big Deal Closer', desc_ar:'اقفل صفقة 1 مليون+',       desc_en:'Close a 1M+ deal' },
};

// District positions on the 1400x2600 plane (bottom = start, top = summit)
const NODE_POS = [
  {x:300,y:2400},{x:760,y:2210},{x:1120,y:2010},{x:880,y:1730},{x:470,y:1540},
  {x:300,y:1230},{x:780,y:1040},{x:1140,y:830},{x:760,y:540},{x:430,y:250},
];

// ═══════════════════════════════════════════════════════════════
//  STATE
// ═══════════════════════════════════════════════════════════════
let supabaseClient=null, accessToken=null;
let playerXP=0, playerLevel=1, playerName='', playerCoins=0, playerDeals=0;
let currentMilestoneIdx=0;
let milestoneClaims={}, branchStates=[];
let peers=[];                 // [{name, initials, idx}]
let carIdx=0;                 // district the car is currently parked at
let modalIdx=0;
let myUserId=null;

const _L = () => (window.getLang ? window.getLang() : 'ar');
const _pick = (o,b) => (o?.[b+'_'+_L()] || o?.[b+'_ar'] || o?.[b] || '');
function districtForXP(xp){ let u=0; for(let i=0;i<MILESTONES.length;i++){ if(xp>=MILESTONES[i].xpReq) u=i; else break; } return u; }

// ═══════════════════════════════════════════════════════════════
//  CAMERA (pan / zoom)
// ═══════════════════════════════════════════════════════════════
const WORLD_W=1400, WORLD_H=2600;
let cam={x:0,y:0,scale:1};
function applyCam(){
  const g=document.getElementById('camera');
  if(g) g.setAttribute('transform',`translate(${cam.x} ${cam.y}) scale(${cam.scale})`);
}
function clampCam(){
  cam.scale=Math.max(0.45,Math.min(2.6,cam.scale));
}
function cityZoom(f){
  const stage=document.getElementById('city-stage');
  const r=stage.getBoundingClientRect();
  centerZoomAt(r.width/2, r.height/2, f);
}
function centerZoomAt(px,py,f){
  // zoom keeping the world point under (px,py) fixed
  const svg=document.getElementById('city-svg');
  const vb=svg.viewBox.baseVal;
  const r=svg.getBoundingClientRect();
  // slice scaling factor (preserveAspectRatio slice => max)
  const s=Math.max(r.width/vb.width, r.height/vb.height);
  const offX=(r.width - vb.width*s)/2, offY=(r.height - vb.height*s)/2;
  const wx=((px-offX)/s - cam.x)/cam.scale;
  const wy=((py-offY)/s - cam.y)/cam.scale;
  cam.scale*=f; clampCam();
  cam.x=(px-offX)/s - wx*cam.scale;
  cam.y=(py-offY)/s - wy*cam.scale;
  applyCam();
}
function centerWorld(wx,wy,scale){
  const svg=document.getElementById('city-svg');
  const vb=svg.viewBox.baseVal;
  const r=svg.getBoundingClientRect();
  const s=Math.max(r.width/vb.width, r.height/vb.height);
  const offX=(r.width - vb.width*s)/2, offY=(r.height - vb.height*s)/2;
  if(scale){ cam.scale=scale; clampCam(); }
  cam.x=(r.width/2-offX)/s - wx*cam.scale;
  cam.y=(r.height/2-offY)/s - wy*cam.scale;
  applyCam();
}
function centerOnPlayer(){ const p=NODE_POS[currentMilestoneIdx]||NODE_POS[0]; centerWorld(p.x,p.y, Math.max(cam.scale,1.0)); }

// pointer pan + pinch
(function initCamControls(){
  const stage=document.getElementById('city-stage');
  let dragging=false, lx=0, ly=0, moved=0;
  const pointers=new Map();
  let pinchDist=0;
  function svgScale(){ const svg=document.getElementById('city-svg'),vb=svg.viewBox.baseVal,r=svg.getBoundingClientRect(); return Math.max(r.width/vb.width,r.height/vb.height); }
  stage.addEventListener('pointerdown',e=>{
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(pointers.size===1){ dragging=true; moved=0; lx=e.clientX; ly=e.clientY; stage.classList.add('grabbing'); stage.setPointerCapture(e.pointerId); }
  });
  stage.addEventListener('pointermove',e=>{
    if(!pointers.has(e.pointerId)) return;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(pointers.size===2){
      const pts=[...pointers.values()];
      const d=Math.hypot(pts[0].x-pts[1].x, pts[0].y-pts[1].y);
      if(pinchDist){ const mid={x:(pts[0].x+pts[1].x)/2-stage.getBoundingClientRect().left,y:(pts[0].y+pts[1].y)/2-stage.getBoundingClientRect().top}; centerZoomAt(mid.x,mid.y, d/pinchDist); }
      pinchDist=d; dragging=false; return;
    }
    if(dragging){
      const s=svgScale();
      const dx=(e.clientX-lx)/s, dy=(e.clientY-ly)/s;
      moved+=Math.abs(e.clientX-lx)+Math.abs(e.clientY-ly);
      cam.x+=dx; cam.y+=dy; lx=e.clientX; ly=e.clientY; applyCam();
    }
  });
  function up(e){ pointers.delete(e.pointerId); if(pointers.size<2) pinchDist=0; if(pointers.size===0){ dragging=false; stage.classList.remove('grabbing'); } stage._moved=moved; }
  stage.addEventListener('pointerup',up);
  stage.addEventListener('pointercancel',up);
  stage.addEventListener('wheel',e=>{ e.preventDefault(); const r=stage.getBoundingClientRect(); centerZoomAt(e.clientX-r.left, e.clientY-r.top, e.deltaY<0?1.12:0.9); },{passive:false});
})();

// ═══════════════════════════════════════════════════════════════
//  CITY BUILD (static layers: bg, road, district shells)
// ═══════════════════════════════════════════════════════════════
function mulberry(seed){ return function(){ let t=seed+=0x6D2B79F5; t=Math.imul(t^t>>>15,t|1); t^=t+Math.imul(t^t>>>7,t|61); return ((t^t>>>14)>>>0)/4294967296; }; }

function buildCity(){
  const cs=getComputedStyle(document.documentElement);
  const C={ ground:cs.getPropertyValue('--ground').trim(), road:cs.getPropertyValue('--road').trim(),
    bldg:cs.getPropertyValue('--bldg').trim(), bldg2:cs.getPropertyValue('--bldg2').trim(),
    win:cs.getPropertyValue('--win').trim(), border:'rgba(212,168,71,0.35)' };
  const dark=document.documentElement.getAttribute('data-theme')==='dark';

  // BACKGROUND: ground + scattered buildings + stars
  const bg=document.getElementById('layer-bg'); bg.innerHTML='';
  let s=`<rect x="0" y="0" width="${WORLD_W}" height="${WORLD_H}" fill="${C.ground}"/>`;
  // subtle vignette grid streets
  for(let gx=0; gx<=WORLD_W; gx+=140) s+=`<line x1="${gx}" y1="0" x2="${gx}" y2="${WORLD_H}" stroke="${C.road}" stroke-width="1" opacity="0.25"/>`;
  for(let gy=0; gy<=WORLD_H; gy+=140) s+=`<line x1="0" y1="${gy}" x2="${WORLD_W}" y2="${gy}" stroke="${C.road}" stroke-width="1" opacity="0.25"/>`;
  // stars (dark only)
  const rnd=mulberry(20260604);
  if(dark){ for(let i=0;i<140;i++){ const x=rnd()*WORLD_W, y=rnd()*WORLD_H, r=rnd()*1.6+0.4; s+=`<circle cx="${x.toFixed(0)}" cy="${y.toFixed(0)}" r="${r.toFixed(1)}" fill="#fff" opacity="${(0.2+rnd()*0.6).toFixed(2)}"/>`; } }
  // scattered background buildings
  for(let i=0;i<120;i++){
    const x=rnd()*WORLD_W, y=200+rnd()*(WORLD_H-300);
    // keep clear-ish of district centers
    let near=false; for(const p of NODE_POS){ if(Math.hypot(p.x-x,p.y-y)<150){ near=true; break; } }
    if(near) continue;
    const w=26+rnd()*60, h=40+rnd()*150;
    const col=rnd()>0.5?C.bldg:C.bldg2;
    s+=`<g opacity="0.9"><rect x="${x.toFixed(0)}" y="${(y-h).toFixed(0)}" width="${w.toFixed(0)}" height="${h.toFixed(0)}" rx="3" fill="${col}" stroke="${C.border}" stroke-width="0.6"/>`;
    // windows
    const cols=Math.max(2,Math.floor(w/16)), rows=Math.max(2,Math.floor(h/22));
    for(let cxn=0;cxn<cols;cxn++) for(let ryn=0;ryn<rows;ryn++){
      if(rnd()>0.55) continue;
      const wx=x+5+cxn*(w-8)/cols, wy=(y-h)+6+ryn*(h-8)/rows;
      s+=`<rect x="${wx.toFixed(0)}" y="${wy.toFixed(0)}" width="4" height="6" fill="${C.win}" opacity="${dark?0.8:0.5}"/>`;
    }
    s+=`</g>`;
  }
  bg.innerHTML=s;

  // ROAD: smooth boulevard through district centers
  const road=document.getElementById('layer-road');
  let d=`M ${NODE_POS[0].x} ${NODE_POS[0].y}`;
  for(let i=1;i<NODE_POS.length;i++){
    const a=NODE_POS[i-1], b=NODE_POS[i];
    const mx=(a.x+b.x)/2, my=(a.y+b.y)/2;
    d+=` Q ${a.x} ${my} ${mx} ${my} T ${b.x} ${b.y}`;
  }
  road.innerHTML=`
    <path d="${d}" fill="none" stroke="${dark?'#0c1424':'#b9b1a0'}" stroke-width="46" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="${d}" fill="none" stroke="${C.road}" stroke-width="38" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="${d}" fill="none" stroke="${dark?'#F4C962':'#e8c45a'}" stroke-width="2.5" stroke-dasharray="14 18" opacity="0.7" stroke-linecap="round"/>
  `;

  // DISTRICT SHELLS (buildings + plaque) — state classes added in renderCity()
  const dl=document.getElementById('layer-districts'); dl.innerHTML='';
  MILESTONES.forEach((m,i)=>{
    const p=NODE_POS[i];
    const g=document.createElementNS('http://www.w3.org/2000/svg','g');
    g.setAttribute('id','district-'+i);
    g.setAttribute('class','district');
    g.style.cursor='pointer';
    g.addEventListener('click',(e)=>{ e.stopPropagation(); if(document.getElementById('city-stage')._moved>8) return; onDistrictClick(i); });
    // small surrounding buildings
    const sr=mulberry(1000+i*37);
    let inner=`<circle cx="${p.x}" cy="${p.y}" r="120" fill="url(#glow-gold)" class="d-glow" opacity="0"/>`;
    for(let b=0;b<5;b++){
      const ang=(b/5)*Math.PI*2 + sr()*0.5;
      const rad=58+sr()*26;
      const bx=p.x+Math.cos(ang)*rad-12, by=p.y+Math.sin(ang)*rad;
      const bh=24+sr()*40, bw=18+sr()*12;
      inner+=`<rect x="${bx.toFixed(0)}" y="${(by-bh).toFixed(0)}" width="${bw.toFixed(0)}" height="${bh.toFixed(0)}" rx="2" fill="${sr()>0.5?C.bldg:C.bldg2}" stroke="${C.border}" stroke-width="0.8" class="d-bldg"/>`;
    }
    // landmark base
    inner+=`<circle cx="${p.x}" cy="${p.y}" r="40" fill="${dark?'#1a2238':'#fff'}" stroke="var(--gold)" stroke-width="3" class="d-base"/>`;
    inner+=`<text x="${p.x}" y="${p.y+14}" text-anchor="middle" font-size="40" class="d-icon">${m.icon}</text>`;
    // lock badge
    inner+=`<text x="${p.x+30}" y="${p.y-26}" text-anchor="middle" font-size="22" class="d-lock">🔒</text>`;
    // plaque
    inner+=`<g class="district-plaque" transform="translate(${p.x},${p.y+64})">
        <rect x="-92" y="-2" width="184" height="46" rx="10" fill="${dark?'rgba(20,28,48,.85)':'rgba(255,255,255,.9)'}" stroke="var(--gold)" stroke-width="1.2"/>
        <text x="0" y="16" text-anchor="middle" font-size="16" font-weight="800" fill="var(--gold-dark)" class="d-name">${_pick(m,'name')}</text>
        <text x="0" y="34" text-anchor="middle" font-size="11" fill="${dark?'#cbd5e1':'#666'}" class="d-sub">Lv ${m.lv} · ${m.xpReq.toLocaleString()} XP</text>
      </g>`;
    g.innerHTML=inner;
    dl.appendChild(g);
  });
}

// ═══════════════════════════════════════════════════════════════
//  CITY RENDER (dynamic state — locks, glow, car, peers, HUD)
// ═══════════════════════════════════════════════════════════════
function renderCity(){
  currentMilestoneIdx=districtForXP(playerXP);

  MILESTONES.forEach((m,i)=>{
    const g=document.getElementById('district-'+i); if(!g) return;
    const unlocked = i<=currentMilestoneIdx;
    const current = i===currentMilestoneIdx;
    g.querySelector('.d-glow').setAttribute('opacity', current?'0.9':(unlocked?'0.0':'0'));
    g.querySelector('.d-base').setAttribute('stroke', unlocked?'var(--gold)':'var(--locked)');
    g.querySelector('.d-icon').setAttribute('opacity', unlocked?'1':'0.35');
    g.querySelector('.d-lock').setAttribute('opacity', unlocked?'0':'1');
    g.querySelector('.d-name').setAttribute('fill', unlocked?'var(--gold-dark)':'var(--locked)');
    g.style.opacity = unlocked?'1':'0.6';
    // pulse current via class
    const base=g.querySelector('.d-base');
    base.style.filter = current ? 'drop-shadow(0 0 10px rgba(244,201,98,.9))' : 'none';
    // claimable indicator: small dot if unlocked & has reward & unclaimed
    let dot=g.querySelector('.d-claimdot');
    const claimable = unlocked && (m.rewardXp>0||m.rewardCoins>0) && !milestoneClaims[i];
    if(claimable && !dot){
      const p=NODE_POS[i];
      const ns='http://www.w3.org/2000/svg';
      dot=document.createElementNS(ns,'g'); dot.setAttribute('class','d-claimdot');
      dot.innerHTML=`<circle cx="${p.x-30}" cy="${p.y-26}" r="13" fill="#16a34a"/><text x="${p.x-30}" y="${p.y-21}" text-anchor="middle" font-size="15">🎁</text>`;
      g.appendChild(dot);
    } else if(!claimable && dot){ dot.remove(); }
  });

  drawCar();
  drawPeers();
  updateHUD();
  renderBranches();
  if(window.applyI18n) window.applyI18n();
}

function drawCar(){
  const layer=document.getElementById('layer-player');
  const p=NODE_POS[carIdx]||NODE_POS[0];
  layer.innerHTML=`
    <g id="car-group" transform="translate(${p.x},${p.y-2})">
      <ellipse cx="0" cy="46" rx="26" ry="7" fill="rgba(0,0,0,0.25)"/>
      <circle cx="0" cy="0" r="120" fill="url(#glow-gold)" opacity="0.5"/>
      <g transform="translate(0,-6)">
        <rect x="-20" y="-10" width="40" height="22" rx="8" fill="#F4C962" stroke="#A88128" stroke-width="2"/>
        <rect x="-12" y="-20" width="24" height="14" rx="6" fill="#2a2a2a"/>
        <circle cx="-12" cy="14" r="6" fill="#1a1a1a"/>
        <circle cx="12" cy="14" r="6" fill="#1a1a1a"/>
        <text x="0" y="-24" text-anchor="middle" font-size="20">🧑‍💼</text>
      </g>
    </g>`;
}

function drawPeers(){
  const layer=document.getElementById('layer-peers'); layer.innerHTML='';
  // bucket peers per district, offset around node
  const byIdx={};
  peers.forEach(pr=>{ (byIdx[pr.idx]=byIdx[pr.idx]||[]).push(pr); });
  let s='';
  Object.keys(byIdx).forEach(idx=>{
    const p=NODE_POS[idx]; const arr=byIdx[idx];
    arr.slice(0,6).forEach((pr,k)=>{
      const ang=(k/Math.max(arr.length,3))*Math.PI*2;
      const ox=p.x+Math.cos(ang)*95, oy=p.y+Math.sin(ang)*95;
      s+=`<g transform="translate(${ox.toFixed(0)},${oy.toFixed(0)})">
        <circle r="14" fill="#5b9bd5" stroke="#fff" stroke-width="1.5"/>
        <text y="5" text-anchor="middle" font-size="12" font-weight="800" fill="#fff">${pr.initials}</text>
        <title>${esc(pr.name)}</title>
      </g>`;
    });
  });
  layer.innerHTML=s;
}

// animate car along road through intermediate district nodes
let carAnim=null;
function moveCarTo(target){
  if(carAnim) cancelAnimationFrame(carAnim);
  const step=target>carIdx?1:-1;
  function hop(){
    if(carIdx===target){ drawCar(); return; }
    const from=NODE_POS[carIdx], to=NODE_POS[carIdx+step];
    const t0=performance.now(), dur=420;
    (function frame(now){
      const t=Math.min(1,(now-t0)/dur);
      const e=t<0.5?2*t*t:1-Math.pow(-2*t+2,2)/2;
      const x=from.x+(to.x-from.x)*e, y=from.y+(to.y-from.y)*e;
      const cg=document.getElementById('car-group');
      if(cg) cg.setAttribute('transform',`translate(${x},${y-2})`);
      if(t<1){ carAnim=requestAnimationFrame(frame); }
      else { carIdx+=step; centerWorld(NODE_POS[carIdx].x,NODE_POS[carIdx].y); hop(); }
    })(performance.now());
  }
  hop();
}

function onDistrictClick(i){
  // drive there, then open the district modal
  moveCarTo(i);
  showMilestoneModal(i);
}

function updateHUD(){
  const cur=MILESTONES[currentMilestoneIdx];
  const next=MILESTONES[Math.min(currentMilestoneIdx+1,MILESTONES.length-1)];
  const xpInLevel=playerXP-(cur?.xpReq||0);
  const xpNeeded=(next?.xpReq||1)-(cur?.xpReq||0);
  const pct=next===cur?100:Math.min(100,(xpInLevel/Math.max(xpNeeded,1))*100);
  document.getElementById('xp-bar').style.width=pct+'%';
  document.getElementById('hud-lv').textContent=playerLevel;
  document.getElementById('hud-xp').textContent=playerXP.toLocaleString();
  document.getElementById('hud-coins').textContent=playerCoins.toLocaleString();
  document.getElementById('hud-unlocked').textContent=(currentMilestoneIdx+1);
  document.getElementById('hud-total').textContent=MILESTONES.length;
  document.getElementById('hud-name').textContent=playerName||(window.t?window.t('welcome'):'اللاعب');
  document.getElementById('hud-title').textContent=cur?_pick(cur,'title'):'مبتدئ';
}

// ═══════════════════════════════════════════════════════════════
//  BRANCHES RENDER
// ═══════════════════════════════════════════════════════════════
function renderBranches(){
  const wrap=document.getElementById('branches-list'); if(!wrap) return;
  const lang=_L();
  if(!branchStates.length){ wrap.innerHTML=`<div style="font-size:13px;color:var(--muted);padding:8px 0">—</div>`; return; }
  wrap.innerHTML=branchStates.map(b=>{
    const meta=BRANCH_META[b.branch_key]||{};
    const name=meta['name_'+lang]||meta.name_ar||b.branch_key;
    const desc=meta['desc_'+lang]||meta.desc_ar||'';
    const icon=meta.icon||'✨';
    const pct=Math.min(100,(b.current/Math.max(b.target,1))*100);
    const rewardLabel=`+${b.xp_reward} XP · +${b.coin_reward}`;
    let action;
    if(b.claimed_at) action=`<span class="claimed-badge" data-i18n="map_claimed">✅ تم الاستلام</span>`;
    else if(b.claimable) action=`<button class="claim-btn" ${__on('click', function (e) { claimBranch(b.branch_key, e.currentTarget); })} data-i18n="map_claim_reward">🎁 احصل على الكافأة</button>`;
    else action='';
    return `<div class="branch-row">
      <div class="branch-row-icon">${icon}</div>
      <div class="branch-row-body">
        <div class="branch-row-name">${esc(name)}</div>
        <div class="branch-row-desc">${esc(desc)}</div>
        <div class="branch-bar"><div class="branch-bar-fill" style="width:${pct}%"></div></div>
        <div class="branch-row-meta"><span>${b.current} / ${b.target}</span><span class="branch-row-reward">${rewardLabel}</span></div>
      </div>
      <div class="branch-row-action">${action}</div>
    </div>`;
  }).join('');
}

// ═══════════════════════════════════════════════════════════════
//  MODAL
// ═══════════════════════════════════════════════════════════════
function showMilestoneModal(idx){
  const m=MILESTONES[idx]; if(!m) return;
  modalIdx=idx;
  document.getElementById('ms-icon').textContent=m.icon;
  document.getElementById('ms-name').textContent=`${_pick(m,'name')} — ${_pick(m,'title')}`;
  const statusKey=idx<currentMilestoneIdx?'map_status_unlocked':idx===currentMilestoneIdx?'map_status_current':'map_status_locked';
  document.getElementById('ms-status').textContent=window.t?window.t(statusKey):(idx<=currentMilestoneIdx?'مفتوح':'مقفول');
  document.getElementById('ms-district').textContent=m.name;
  document.getElementById('ms-level-req').textContent=`مستوى ${m.lv}`;
  document.getElementById('ms-xp-req').textContent=m.xpReq.toLocaleString();
  document.getElementById('ms-reward-xp').textContent='+'+m.rewardXp;
  document.getElementById('ms-reward-coins').textContent='+'+m.rewardCoins;

  const streetsList=document.getElementById('ms-streets-list');
  const streets=m.streets||[];
  if(streets.length){
    streetsList.innerHTML=streets.map(s=>`<div style="background:rgba(168,129,40,0.08);border:1px solid var(--border);padding:8px 12px;border-radius:8px;font-size:13px;color:var(--text);display:flex;align-items:center;gap:8px"><span style="font-size:16px">🛣️</span><span>${s}</span></div>`).join('');
    document.getElementById('ms-streets-wrap').style.display='block';
  } else document.getElementById('ms-streets-wrap').style.display='none';

  const cafesList=document.getElementById('ms-cafes-list');
  const cafes=m.cafes||[];
  if(cafes.length){
    cafesList.innerHTML=cafes.map(c=>`<div style="background:rgba(244,201,98,0.1);border:1px solid var(--border);padding:8px 12px;border-radius:8px;font-size:13px;color:var(--text);display:flex;align-items:center;gap:8px"><span style="font-size:16px">${c.i}</span><span>${c.n}</span></div>`).join('');
    document.getElementById('ms-cafes-wrap').style.display='block';
  } else document.getElementById('ms-cafes-wrap').style.display='none';

  // claim button inside modal
  const cw=document.getElementById('ms-claim-wrap');
  const hasReward=(m.rewardXp>0||m.rewardCoins>0);
  if(milestoneClaims[idx]) cw.innerHTML=`<div style="text-align:center"><span class="claimed-badge">✅ تم الاستلام</span></div>`;
  else if(idx<=currentMilestoneIdx && hasReward) cw.innerHTML=`<button class="ms-claim" ${__on('click', (function (i) { return function (e) { claimMilestone(i, e.currentTarget); }; })(idx))}>🎁 احصل على المكافأة</button>`;
  else cw.innerHTML='';

  document.getElementById('ms-modal').classList.add('show');
}
function closeMsModal(){ document.getElementById('ms-modal').classList.remove('show'); }
function driveToOpenModal(){ moveCarTo(modalIdx); closeMsModal(); }

// ═══════════════════════════════════════════════════════════════
//  CLAIM ACTIONS
// ═══════════════════════════════════════════════════════════════
async function _post(url){
  if(!accessToken){ showMiniToast(window.t?window.t('login'):'login', true); return null; }
  const r=await fetch(url,{method:'POST',headers:{'Authorization':'Bearer '+accessToken,'X-Requested-With':'XMLHttpRequest','Content-Type':'application/json'},body:'{}'});
  return r.json().then(j=>({status:r.status,body:j}));
}
async function claimMilestone(idx,btn){
  const m=MILESTONES[idx]; if(!m) return;
  if(btn) btn.disabled=true;
  const res=await _post('/api/map/claim/'+idx);
  if(btn) btn.disabled=false;
  if(!res) return;
  if(res.status>=400){ showMiniToast(_claimErrorText((res.body&&res.body.message)||'error'), true); return; }
  const data=res.body?.data||{};
  closeMsModal();
  showCinematicReward({ icon:m.icon, title:`${_pick(m,'name')} — ${_pick(m,'title')}`, xp:data.xp_awarded??m.rewardXp, coins:data.coins_awarded??m.rewardCoins });
  await reloadMapState();
}
async function claimBranch(key,btn){
  const meta=BRANCH_META[key];
  if(btn) btn.disabled=true;
  const res=await _post('/api/map/branches/'+key+'/claim');
  if(btn) btn.disabled=false;
  if(!res) return;
  if(res.status>=400){ showMiniToast(_claimErrorText((res.body&&res.body.message)||'error'), true); return; }
  const data=res.body?.data||{}; const lang=_L();
  showCinematicReward({ icon:(meta&&meta.icon)||'🎯', title:(meta&&(meta['name_'+lang]||meta.name_ar))||key, xp:data.xp_awarded??0, coins:data.coins_awarded??0 });
  await reloadMapState();
}
function _claimErrorText(code){
  const k=({'already_claimed':'map_already_claimed','not_eligible':'map_not_eligible','not_completed':'map_not_completed'})[code]||'map_claim_failed';
  return window.t?window.t(k):code;
}

// ═══════════════════════════════════════════════════════════════
//  REWARD TOAST + CONFETTI + MINI TOAST
// ═══════════════════════════════════════════════════════════════
function showCinematicReward({icon,title,xp,coins}){
  document.getElementById('claim-toast-icon').textContent=icon||'🏆';
  document.getElementById('claim-toast-title').textContent=window.t?window.t('map_claim_success'):'🏆 تم!';
  document.getElementById('claim-toast-sub').textContent=title||'';
  document.getElementById('claim-toast-xp').textContent=(xp||0).toLocaleString();
  document.getElementById('claim-toast-coins').textContent=(coins||0).toLocaleString();
  document.getElementById('claim-toast').classList.add('show');
  if(window.applyI18n) window.applyI18n();
  fireConfetti();
}
function closeClaimToast(){ document.getElementById('claim-toast').classList.remove('show'); }
function showMiniToast(text,isError){
  const el=document.getElementById('mini-toast'); if(!el) return;
  el.textContent=text; el.classList.toggle('error',!!isError); el.classList.add('show');
  clearTimeout(showMiniToast._t); showMiniToast._t=setTimeout(()=>el.classList.remove('show'),2500);
}
function fireConfetti(){
  const canvas=document.getElementById('confetti-canvas'); if(!canvas) return;
  const dpr=window.devicePixelRatio||1;
  canvas.width=window.innerWidth*dpr; canvas.height=window.innerHeight*dpr;
  canvas.style.width=window.innerWidth+'px'; canvas.style.height=window.innerHeight+'px';
  const ctx=canvas.getContext('2d'); ctx.scale(dpr,dpr);
  const colors=['#F4C962','#D4A847','#A88128','#FFFFFF','#16a34a']; const N=120; const parts=[];
  for(let i=0;i<N;i++) parts.push({x:innerWidth/2,y:innerHeight/2-40,vx:(Math.random()-.5)*14,vy:-Math.random()*12-4,g:.35+Math.random()*.15,size:4+Math.random()*5,rot:Math.random()*6.28,vr:(Math.random()-.5)*.3,color:colors[Math.floor(Math.random()*colors.length)]});
  const t0=performance.now();
  (function frame(t){ const el=t-t0; ctx.clearRect(0,0,canvas.width,canvas.height);
    parts.forEach(p=>{ p.vy+=p.g; p.x+=p.vx; p.y+=p.vy; p.rot+=p.vr; ctx.save(); ctx.translate(p.x,p.y); ctx.rotate(p.rot); ctx.globalAlpha=Math.max(0,1-el/2200); ctx.fillStyle=p.color; ctx.fillRect(-p.size/2,-p.size/2,p.size,p.size*.6); ctx.restore(); });
    if(el<2400) requestAnimationFrame(frame); else ctx.clearRect(0,0,canvas.width,canvas.height);
  })(performance.now());
}

// ═══════════════════════════════════════════════════════════════
//  DATA SYNC
// ═══════════════════════════════════════════════════════════════
const SKILL_BRANCH_LABEL={closer:'💼 الإغلاق',hunter:'🎯 الصيد',social:'🙌 الاجتماعي',core:'✨ أساسي'};

async function loadSeason(){
  if(!accessToken) return;
  try{
    const res=await fetch('/api/seasons/active',{headers:{'Authorization':'Bearer '+accessToken,'X-Requested-With':'XMLHttpRequest'}}).then(r=>r.json());
    const d=res?.data||{}; const season=d.season||{active:false};
    const sec=document.getElementById('season-section');
    if(!season.active){ if(sec) sec.style.display='none'; return; }
    if(sec) sec.style.display='';
    const nm=document.getElementById('season-name'); if(nm) nm.textContent=season.name||'';
    const my=d.my_score; const info=document.getElementById('season-info');
    if(info) info.innerHTML=(my?`نقاطك: ⚡ ${my.season_xp||0} XP · 🪙 ${my.season_coins||0}`:'شارك بالشغل وابدأ تجمع نقاط الموسم!')+(season.ends_at?`<div style="font-size:11px;color:#888;margin-top:3px">ينتهي: ${String(season.ends_at).slice(0,10)}</div>`:'');
    const board=(d.leaderboard||[]).slice(0,5).map((r,i)=>{ const emp=r.employees||{}; return `<div style="display:flex;justify-content:space-between;padding:5px 8px;border-bottom:1px solid rgba(212,168,71,.12);font-size:12px"><span><b style="color:#D4A847">${i+1}</b> ${esc(emp.name||'—')}</span><span style="color:#cbd5e1">⚡ ${r.season_xp||0}</span></div>`; }).join('');
    const bx=document.getElementById('season-board'); if(bx) bx.innerHTML=board;
  }catch(e){ console.error('season load failed',e); }
}

async function loadSkillsTree(){
  if(!accessToken) return;
  try{
    const res=await fetch('/api/skills',{headers:{'Authorization':'Bearer '+accessToken,'X-Requested-With':'XMLHttpRequest'}}).then(r=>r.json());
    const skills=(res?.data?.skills)||[];
    const box=document.getElementById('skilltree-list'); if(!box) return;
    const groups={}; skills.forEach(s=>{ (groups[s.branch]=groups[s.branch]||[]).push(s); });
    box.innerHTML=Object.keys(groups).map(br=>{
      const nodes=groups[br].map(s=>{
        let cta;
        if(s.unlocked) cta='<span class="claimed-badge">مفتوحة ✓</span>';
        else if(s.can_unlock) cta=`<button class="claim-btn" ${__on('click', (function (k) { return function (e) { unlockMapSkill(k, e.currentTarget); }; })(s.key))}>فتح · 🪙${s.coin_cost}</button>`;
        else if(!s.prereq_ok) cta='<span style="font-size:11px;color:#888">يتطلب مهارة سابقة 🔒</span>';
        else cta=`<span style="font-size:11px;color:#888">🪙${s.coin_cost} · ${s.xp_required} XP</span>`;
        return `<div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border:1px solid rgba(212,168,71,.2);border-radius:10px;margin:6px 0"><div style="display:flex;align-items:center;gap:8px"><span style="font-size:20px">${s.icon||'✨'}</span><div><div style="font-weight:700;font-size:13px">${esc(s.name)}</div><div style="font-size:11px;color:#999">${esc(s.description||'')}</div></div></div><div>${cta}</div></div>`;
      }).join('');
      return `<div style="margin-bottom:10px"><div style="font-size:12px;font-weight:700;color:#D4A847;margin:6px 0">${SKILL_BRANCH_LABEL[br]||br}</div>${nodes}</div>`;
    }).join('')||'<div style="color:#888;font-size:13px;text-align:center;padding:12px">لا توجد مهارات بعد</div>';
  }catch(e){ console.error('skills load failed',e); }
}

async function unlockMapSkill(key,btn){
  if(btn) btn.disabled=true;
  try{
    const res=await fetch('/api/skills/unlock',{method:'POST',headers:{'Authorization':'Bearer '+accessToken,'Content-Type':'application/json','X-Requested-With':'XMLHttpRequest'},body:JSON.stringify({skill_key:key})}).then(r=>r.json());
    if(res?.status==='error'||res?.error){ showMiniToast(res.message||res.error||'فشل الفتح',true); if(btn) btn.disabled=false; return; }
    showMiniToast('✨ فتحت مهارة جديدة!'); fireConfetti();
    await reloadMapState(); loadSkillsTree(); loadSeason();
  }catch(e){ showMiniToast('خطأ',true); if(btn) btn.disabled=false; }
}

// peers (other agents) from leaderboard → placed by their XP district
function initials(name){ const p=(name||'؟').trim().split(/\s+/); return ((p[0]?.[0]||'')+(p[1]?.[0]||'')).toUpperCase()||'؟'; }
async function loadPeers(){
  if(!accessToken) return;
  try{
    const res=await fetch('/api/leaderboard',{headers:{'Authorization':'Bearer '+accessToken,'X-Requested-With':'XMLHttpRequest'}}).then(r=>r.json());
    const board=res?.leaderboard||[];
    peers=board.filter(r=> String(r.employee_id)!==String(myUserId)).map(r=>{
      const emp=r.employees||{};
      const xp=r.total_xp ?? r.score ?? 0;
      return { name: emp.full_name||'زميل', initials: initials(emp.full_name), idx: districtForXP(xp) };
    });
    drawPeers();
  }catch(e){ console.error('peers load failed',e); }
}

async function reloadMapState(){
  if(!accessToken) return;
  try{
    const res=await fetch('/api/map/milestones',{headers:{'Authorization':'Bearer '+accessToken,'X-Requested-With':'XMLHttpRequest'}}).then(r=>r.json());
    const data=res?.data||{}; const emp=data.employee||{};
    playerXP=emp.total_xp||0; playerLevel=emp.level||1; playerCoins=emp.syb_coins||0; playerDeals=emp.total_deals||0; playerName=emp.full_name||playerName;
    milestoneClaims={}; (data.milestones||[]).forEach(m=>{ if(m.claimed) milestoneClaims[m.idx]={claimed_at:m.claimed_at}; });
    branchStates=data.branches||[];
    carIdx=districtForXP(playerXP);
    renderCity();
  }catch(e){ console.error('Map state reload failed:',e); renderCity(); }
}

// ═══════════════════════════════════════════════════════════════
//  BOOT
// ═══════════════════════════════════════════════════════════════
window.buildCity=buildCity; window.renderCity=renderCity;

async function boot(){
  buildCity();
  renderCity();
  try{
    const cfg=await fetch('/api/config').then(r=>r.json());
    supabaseClient=window.supabase.createClient(cfg.supabase_url,cfg.supabase_anon_key,{auth:{persistSession:true,autoRefreshToken:true,storageKey:'alsaeb-auth',storage:window.localStorage}});
    const { data:{ session } }=await supabaseClient.auth.getSession();
    if(!session){ renderCity(); setTimeout(centerOnPlayer,300); return; }
    accessToken=session.access_token; myUserId=session.user?.id;
    await reloadMapState();
    loadSkillsTree(); loadSeason(); loadPeers();
    setTimeout(centerOnPlayer,400);
    setInterval(loadPeers, 25000);      // live-ish multiplayer refresh
  }catch(e){ console.error('Boot error:',e); renderCity(); setTimeout(centerOnPlayer,300); }
}

window.addEventListener('langchange',()=>{ buildCity(); renderCity(); });
window.addEventListener('resize',()=>{ applyCam(); });
boot();
