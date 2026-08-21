/* ══════════════════════════════════════════════════════════
 *  اتستخرج من templates/landing.html — بلوك 1 من 1
 * ══════════════════════════════════════════════════════════
 *  الكود **مانتقلش فيه حرف**. الاستخراج عشان الـCSP الصارم
 *  يمنع السكربت الـinline، مش عشان إعادة تنظيم — فمتعيدش
 *  ترتيبه من غير داعي، والترتيب في الصفحة مهم زي ما هو.
 *  الأداة: tools/extract_inline_scripts.js
 * ══════════════════════════════════════════════════════════ */
document.getElementById('yr').textContent = new Date().getFullYear();

/* HTML5 Particle Canvas Matrix System */
(function initCanvas() {
  const canvas = document.getElementById('bg-canvas');
  const ctx = canvas.getContext('2d');
  let width, height, particles = [];

  function resize() {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
  }
  window.addEventListener('resize', resize);
  resize();

  class Particle {
    constructor() {
      this.reset();
    }
    reset() {
      this.x = Math.random() * width;
      this.y = Math.random() * height;
      this.vx = (Math.random() - 0.5) * 0.4;
      this.vy = (Math.random() - 0.5) * 0.4;
      this.radius = Math.random() * 2 + 1;
      this.alpha = Math.random() * 0.5 + 0.2;
      this.color = Math.random() > 0.4 ? '#D4A847' : '#00F2FE';
    }
    update() {
      this.x += this.vx;
      this.y += this.vy;
      if (this.x < 0 || this.x > width) this.vx *= -1;
      if (this.y < 0 || this.y > height) this.vy *= -1;
    }
    draw() {
      ctx.beginPath();
      ctx.arc(this.x, this.y, this.radius, 0, Math.PI * 2);
      ctx.fillStyle = this.color;
      ctx.globalAlpha = this.alpha;
      ctx.shadowBlur = 10;
      ctx.shadowColor = this.color;
      ctx.fill();
    }
  }

  for (let i = 0; i < 55; i++) particles.push(new Particle());

  function render() {
    ctx.clearRect(0, 0, width, height);
    particles.forEach((p, i) => {
      p.update();
      p.draw();
      for (let j = i + 1; j < particles.length; j++) {
        const p2 = particles[j];
        const dx = p.x - p2.x, dy = p.y - p2.y;
        const dist = Math.sqrt(dx * dx + dy * dy);
        if (dist < 110) {
          ctx.beginPath();
          ctx.moveTo(p.x, p.y);
          ctx.lineTo(p2.x, p2.y);
          ctx.strokeStyle = p.color;
          ctx.globalAlpha = (1 - dist / 110) * 0.18;
          ctx.stroke();
        }
      }
    });
    requestAnimationFrame(render);
  }
  render();
})();

/* Mouse Spotlight Generator */
document.querySelectorAll('.spotlight-card').forEach(card => {
  card.addEventListener('mousemove', e => {
    const rect = card.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;
    card.style.setProperty('--mouse-x', `${x}px`);
    card.style.setProperty('--mouse-y', `${y}px`);
  });
});

/* 3D Mouse Tilt Effect */
document.querySelectorAll('.tilt-card').forEach(card => {
  card.addEventListener('mousemove', e => {
    const rect = card.getBoundingClientRect();
    const x = e.clientX - rect.left - rect.width / 2;
    const y = e.clientY - rect.top - rect.height / 2;
    const rotateX = (-y / rect.height) * 12;
    const rotateY = (x / rect.width) * 12;
    card.style.transform = `perspective(1000px) rotateX(${rotateX}deg) rotateY(${rotateY}deg) scale(1.02)`;
  });
  card.addEventListener('mouseleave', () => {
    card.style.transform = `perspective(1000px) rotateX(0deg) rotateY(0deg) scale(1)`;
  });
});

/* Button Click Ripple Effect */
document.querySelectorAll('.btn').forEach(btn => {
  btn.addEventListener('click', function(e) {
    const ripple = document.createElement('span');
    ripple.classList.add('ripple');
    const rect = this.getBoundingClientRect();
    const size = Math.max(rect.width, rect.height);
    ripple.style.width = ripple.style.height = `${size}px`;
    ripple.style.left = `${e.clientX - rect.left - size/2}px`;
    ripple.style.top = `${e.clientY - rect.top - size/2}px`;
    this.appendChild(ripple);
    setTimeout(() => ripple.remove(), 600);
  });
});

// Pricing Data Matrix: [Annual, Monthly] per currency
const PRICES = {
  AED: { Core: [1200, 1450], AISuite: [3800, 4550], Enterprise: [8900, 10500] },
  EGP: { Core: [4500, 5400], AISuite: [12500, 15000], Enterprise: [28000, 33500] },
  USD: { Core: [350, 420], AISuite: [1050, 1260], Enterprise: [2500, 3000] }
};

let currentCurr = 'AED';
let isAnnual = true;

function setCurr(curr) {
  currentCurr = curr;
  document.getElementById('curr-selector').value = curr;
  document.querySelectorAll('.curr-tab').forEach(t => {
    t.classList.toggle('active', t.textContent.includes(curr));
  });
  document.querySelectorAll('.curr-sym').forEach(el => el.textContent = curr);
  renderPrices();
  updateROI();
}

function changeCurrency(curr) { setCurr(curr); }

function togglePeriod() {
  isAnnual = !isAnnual;
  document.getElementById('sw').classList.toggle('on', isAnnual);
  renderPrices();
}

function renderPrices() {
  const p = PRICES[currentCurr];
  const idx = isAnnual ? 0 : 1;
  const periodText = isAnnual ? (lang === 'ar' ? 'شهرياً (عند الاشتراك السنوي)' : 'Monthly (Billed Annually)') : (lang === 'ar' ? 'شهرياً (دفع شهري)' : 'Monthly (Billed Monthly)');

  animatePrice('p1-amt', p.Core[idx]);
  document.getElementById('p1-cur').textContent = currentCurr;
  document.getElementById('p1-per').textContent = periodText;

  animatePrice('p2-amt', p.AISuite[idx]);
  document.getElementById('p2-cur').textContent = currentCurr;
  document.getElementById('p2-per').textContent = periodText;

  animatePrice('p3-amt', p.Enterprise[idx]);
  document.getElementById('p3-cur').textContent = currentCurr;
  document.getElementById('p3-per').textContent = periodText;
}

function animatePrice(id, newPrice) {
  const el = document.getElementById(id);
  el.style.transform = 'scale(1.2) translateY(-4px)';
  el.textContent = newPrice.toLocaleString();
  setTimeout(() => el.style.transform = 'scale(1) translateY(0)', 250);
}

// Interactive ROI Calculator & Fill Gauge
function updateROI() {
  const team = parseInt(document.getElementById('roi-team-slider').value);
  const dealVal = parseInt(document.getElementById('roi-deal-slider').value);

  document.getElementById('roi-team-val').textContent = team;
  document.getElementById('roi-deal-val').textContent = dealVal.toLocaleString();

  const hoursSaved = team * 16;
  const extraDeals = Math.max(1, Math.floor(team * 0.3));
  const addedRev = extraDeals * dealVal;

  document.getElementById('res-hours').textContent = hoursSaved;
  document.getElementById('res-deals').textContent = '+' + extraDeals;
  document.getElementById('res-revenue').textContent = '+' + addedRev.toLocaleString() + ' ' + currentCurr;

  // Gauge Fill %
  const pct = Math.min(100, Math.floor((team / 50) * 100));
  document.getElementById('roi-gauge').style.width = `${pct}%`;
}

// Modal Handlers
function openDemoModal(plan = 'AI Suite') {
  if (plan) document.getElementById('m-plan').value = plan;
  document.getElementById('demoModal').classList.add('active');
}
function closeDemoModal() {
  document.getElementById('demoModal').classList.remove('active');
}
function handleDemoSubmit(e) {
  e.preventDefault();
  const name = document.getElementById('m-name').value;
  const phone = document.getElementById('m-phone').value;
  const comp = document.getElementById('m-company').value;
  const plan = document.getElementById('m-plan').value;

  const msg = `مرحباً، أنا ${name} من شركة ${comp} (${phone}). أرغب في طلب ديمو وتجربة باقة ${plan} لـ AL SAEB CRM.`;
  const waUrl = `https://wa.me/971500000000?text=${encodeURIComponent(msg)}`;
  window.open(waUrl, '_blank');
  closeDemoModal();
}

// Scroll Observer for Reveal
const observerOptions = { threshold: 0.15, rootMargin: '0px 0px -40px 0px' };
const observer = new IntersectionObserver((entries) => {
  entries.forEach(entry => {
    if (entry.isIntersecting) {
      entry.target.classList.add('active');
    }
  });
}, observerOptions);

document.querySelectorAll('.reveal').forEach(el => observer.observe(el));

// Translation Setup
const EN = {
  "nav.features": "Features", "nav.bots": "Bots & AI", "nav.roi": "ROI Calculator", "nav.pricing": "Pricing", "nav.faq": "FAQ", "nav.cta": "Request Demo",
  "hero.pill": "First RPG Gamified Real-Estate CRM + 3 WhatsApp Bots",
  "hero.h1": "Your Sales Team <span class=\"gold\">Sleeps</span>.<br>Your Smart System Closes Deals 24/7.",
  "hero.lead": "AL SAEB is not just a traditional CRM. It responds to leads on WhatsApp instantly, qualifies budgets, suggests listings, and gamifies daily sales operations to boost productivity.",
  "hero.cta1": "View Plans & Pricing", "hero.cta2": "Calculate Your ROI", "hero.cta3": "Book Free Demo (20 min)",
  "hero.note": "14-Day Free Trial · No Credit Card · Full Setup in 5 Business Days",
  "stat.1": "24/7 Auto WhatsApp Qualification", "stat.2": "3x Faster Sales Response Time", "stat.3": "100% Arabic & English Auto Detect", "stat.4": "RPG XP, Levels, Store & 3D World",
  "prob.kicker": "Problem & Solution", "prob.h2": "The problem with traditional CRMs: Reps don't use them!",
  "prob.1h": "Leads die from delayed response", "prob.1p": "Leads wait hours on WhatsApp and end up buying from competitors who replied in 2 minutes.",
  "prob.2h": "Lost data & fragmentation", "prob.2p": "Sales talk on personal WhatsApp without logging data, leaving management with guesswork reports.",
  "prob.3h": "Unmotivated sales routine", "prob.3p": "Data entry is tedious, and without daily gamification and competition, sales drive drops.",
  "bots.kicker": "AI Bot Squad", "bots.h2": "3 WhatsApp Bots Working as a Full Team", "bots.sub": "Integrated AI ecosystem answering, qualifying, and showcasing properties around the clock.",
  "bots.khaled": "Inbound router detecting language and sentiment, directing conversations to the right agent.",
  "bots.yousef": "Real-estate sales agent qualifying budget & preferred area, sending brochures, and creating leads.",
  "bots.sara": "HR & recruitment bot reading PDF CVs & voice notes, scoring experience automatically.",
  "feat.kicker": "Features & RPG Power", "feat.h2": "Full Real Estate CRM + Built-in RPG Gamification", "feat.sub": "Turn daily grind into earning XP, levels, and healthy competition.",
  "f1h": "XP Points & Coins", "f1p": "Earn rewards for every call, message, meeting, and closed deal to spend in company store.",
  "f2h": "Skills Tree", "f2p": "Unlockable perks for Closer, Hunter, and Social paths boosting performance.",
  "f3h": "Interactive 3D Dubai World", "f3p": "Three.js 3D city environment where agents showcase achievements and leaderboards.",
  "f4h": "Escalation & Reminder Engine", "f4p": "WhatsApp escalation reminders every 15 mins until rep claims lead.",
  "f5h": "Mobile & Windows Desktop App", "f5p": "Native iOS/Android app and desktop build with GPS check-in.",
  "f6h": "Off-Plan & Property Listings", "f6p": "Developer & inventory database with instant shareable links for buyers.",
  "roi.kicker": "Productivity & ROI Calculator", "roi.h2": "Calculate How Much You Save & Extra Deals Won", "roi.sub": "Adjust the sliders below to estimate your return on investment with AL SAEB CRM.",
  "roi.team_label": "Sales Team Size:", "roi.deal_label": "Avg Commission / Deal:",
  "roi.res1": "Hours saved by AI per month", "roi.res2": "Estimated extra deals closed monthly", "roi.res3": "Estimated monthly revenue increase",
  "pr.kicker": "Pricing Plans", "pr.h2": "Flexible Subscriptions for Maximum ROI", "pr.sub": "Choose your preferred currency and billing term.",
  "pr.monthly": "Monthly Billing", "pr.annual": "Annual Billing", "pr.save": "Save 20%",
  "p1.name": "Core (Starter)", "p1.who": "For small brokerages up to 5 users.",
  "p1.f1": "Full CRM + RPG Points System", "p1.f2": "1 Connected WhatsApp Number", "p1.f3": "Listings & Lead Management", "p1.f4": "Mobile & Desktop Apps", "p1.f5": "GPS Geofenced Attendance",
  "p2.name": "AI Suite (Recommended)", "p2.who": "For growing teams up to 15 users wanting full AI automation.",
  "p2.f1": "Everything in Core Plan", "p2.f2": "3 AI WhatsApp Bots (Khaled, Yousef, Sara)", "p2.f3": "Multi-Number QR WhatsApp Linking", "p2.f4": "\"Saeb\" AI Executive Assistant", "p2.f5": "Escalation Engine & Lead Reminders", "p2.f6": "Free Setup & Data Migration",
  "p3.name": "Enterprise Plan", "p3.who": "For large real estate firms and developers with 16+ users.",
  "p3.f1": "Unlimited AI Suite Capabilities", "p3.f2": "Dedicated Server & Dual-DB Isolation", "p3.f3": "White-Label Custom Branding", "p3.f4": "Custom Bot Persona & Logic", "p3.f5": "24/7 Dedicated Support & SLA",
  "pr.start": "Select This Plan", "pr.demo": "Book Demo & Subscribe", "pr.contact": "Contact Us Now",
  "faq.kicker": "FAQ", "faq.h2": "Answers to Common Questions",
  "q1": "Do we need a private server or complex setup?", "a1": "No, it's 100% cloud-based. Simply scan the QR code to connect your WhatsApp number and go live within the same day.",
  "q2": "How does the system guarantee team adoption?", "a2": "Thanks to the RPG Gamification engine! Reps earn XP and coins for every action, redeemable in your company store.",
  "q3": "Can we import our existing leads from Excel?", "a3": "Yes, we provide instant Excel/CSV import tools with automatic duplicate cleaning.",
  "q4": "Is our client data safe and encrypted?", "a4": "Absolutely. Each company receives isolated storage with SSL encryption, audit logging, and SQL injection protection.",
  "cta.h": "Ready to Double Your Sales Team's Productivity?", "cta.p": "Book a 20-minute live demo and we'll set up your system within days.",
  "cta.btn": "Book Demo Now", "cta.wa": "Chat on WhatsApp 💬",
  "modal.h": "Book a Free Demo for AL SAEB CRM", "modal.p": "Enter your details and our team will get in touch immediately.",
  "modal.name": "Your Name:", "modal.phone": "WhatsApp / Phone:", "modal.company": "Real Estate Company Name:", "modal.plan": "Preferred Plan:", "modal.sub": "Confirm Demo Request via WhatsApp 🚀",
  "foot.login": "System Login (/admin)"
};

const AR = {};
document.querySelectorAll('[data-i18n]').forEach(el => AR[el.dataset.i18n] = el.innerHTML);

let lang = 'ar';
function toggleLang() {
  lang = (lang === 'ar') ? 'en' : 'ar';
  document.documentElement.lang = lang;
  document.documentElement.dir = (lang === 'ar') ? 'rtl' : 'ltr';
  document.body.style.fontFamily = (lang === 'ar')
    ? "'IBM Plex Sans Arabic','Plus Jakarta Sans',system-ui,sans-serif"
    : "'Plus Jakarta Sans','IBM Plex Sans Arabic',system-ui,sans-serif";
  document.getElementById('lang-btn').textContent = (lang === 'ar') ? 'EN' : 'ع';

  const dict = (lang === 'en') ? EN : AR;
  document.querySelectorAll('[data-i18n]').forEach(el => {
    const val = dict[el.dataset.i18n];
    if (val !== undefined) el.innerHTML = val;
  });
  renderPrices();
}

// Initial render
renderPrices();
updateROI();
