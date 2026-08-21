/* ══════════════════════════════════════════════════════════
 *  اتستخرج من templates/skills.html — بلوك 1 من 1
 * ══════════════════════════════════════════════════════════
 *  الكود **مانتقلش فيه حرف**. الاستخراج عشان الـCSP الصارم
 *  يمنع السكربت الـinline، مش عشان إعادة تنظيم — فمتعيدش
 *  ترتيبه من غير داعي، والترتيب في الصفحة مهم زي ما هو.
 *  الأداة: tools/extract_inline_scripts.js
 * ══════════════════════════════════════════════════════════ */

var supabase, accessToken, emp = null;

// ─── تعريف الفروع والعُقد (thresholds مبنية على عدادات الموظف) ───
var BRANCHES = [
  { key:'messages', icon:'💬', name:'فرع واتساب', field:'total_messages', unit:'رسالة',
    nodes:[ {n:10,nm:'مُراسِل مبتدئ',ds:'ابعت 10 رسائل',ic:'📨'},
            {n:50,nm:'مُراسِل نشط',ds:'50 رسالة',ic:'📩'},
            {n:200,nm:'ملك المتابعة',ds:'200 رسالة',ic:'🏅'},
            {n:500,nm:'أسطورة الواتساب',ds:'500 رسالة',ic:'👑'} ] },
  { key:'calls', icon:'📞', name:'فرع المكالمات', field:'total_calls', unit:'مكالمة',
    nodes:[ {n:10,nm:'أول مكالمات',ds:'اعمل 10 مكالمات',ic:'☎️'},
            {n:50,nm:'مُتّصل محترف',ds:'50 مكالمة',ic:'📲'},
            {n:150,nm:'صوت المبيعات',ds:'150 مكالمة',ic:'🎙️'},
            {n:400,nm:'سيد الإقناع',ds:'400 مكالمة',ic:'👑'} ] },
  { key:'meetings', icon:'🤝', name:'فرع الاجتماعات', field:'total_meetings', unit:'اجتماع',
    nodes:[ {n:5,nm:'أول لقاء',ds:'احجز 5 اجتماعات',ic:'📅'},
            {n:20,nm:'منظّم لقاءات',ds:'20 اجتماع',ic:'🗓️'},
            {n:50,nm:'بانِي علاقات',ds:'50 اجتماع',ic:'🏆'},
            {n:120,nm:'دبلوماسي المبيعات',ds:'120 اجتماع',ic:'👑'} ] },
  { key:'deals', icon:'💎', name:'فرع الصفقات', field:'total_deals', unit:'صفقة',
    nodes:[ {n:1,nm:'أول صفقة',ds:'اقفل صفقة واحدة',ic:'✅'},
            {n:10,nm:'مُغلِق صفقات',ds:'10 صفقات',ic:'💰'},
            {n:30,nm:'نجم المبيعات',ds:'30 صفقة',ic:'⭐'},
            {n:75,nm:'أسطورة الإغلاق',ds:'75 صفقة',ic:'👑'} ] },
  { key:'mastery', icon:'⚡', name:'فرع الإتقان (XP)', field:'total_xp', unit:'XP',
    nodes:[ {n:500,nm:'متدرب',ds:'500 XP',ic:'🌱'},
            {n:2000,nm:'محترف',ds:'2,000 XP',ic:'🔥'},
            {n:5500,nm:'خبير',ds:'5,500 XP',ic:'💫'},
            {n:15000,nm:'الأسطورة',ds:'15,000 XP',ic:'👑'} ] }
];

// ─── المواسم/الإيفنتات المحدودة (بتتفعّل حسب التاريخ) ───
// month: 0=يناير .. 11=ديسمبر ؛ النطاق شامل
var SEASONS = [
  { name:'🌙 موسم رمضان', mult:'2x XP', desc:'كل نقاط الخبرة بالضعف طوال الشهر الكريم — اقفل صفقاتك دلوقتي!',
    test:function(d){ return false; /* فعّلها بتواريخ رمضان كل سنة */ } },
  { name:'☀️ تحدي الصيف', mult:'1.5x Coins', desc:'كوينز أكتر على كل إجراء خلال يونيو–أغسطس.',
    test:function(d){ var m=d.getMonth(); return m>=5 && m<=7; } },
  { name:'🎉 ختام السنة', mult:'2x XP', desc:'سباق نهاية السنة — أعلى نقاط في ديسمبر تكسب جوايز.',
    test:function(d){ return d.getMonth()===11; } }
];

function $(id){ return document.getElementById(id); }
function num(x){ return (Number(x)||0).toLocaleString('en-US'); }

async function boot(){
  var cfg = await fetch('/api/config').then(function(r){return r.json();});
  supabase = window.supabase.createClient(cfg.supabase_url, cfg.supabase_anon_key, { auth:{ persistSession:true } });
  var s = (await supabase.auth.getSession()).data.session;
  if (s){ accessToken = s.access_token; await load(); }
  else { $('loading').style.display='none'; $('login').style.display='block'; }
}

$('signin').onclick = async function(){
  $('lerr').textContent='';
  var r = await supabase.auth.signInWithPassword({ email:$('email').value.trim(), password:$('pass').value });
  if (r.error){ $('lerr').textContent='بيانات غلط: '+r.error.message; return; }
  accessToken = r.data.session.access_token;
  $('login').style.display='none'; $('loading').style.display='block';
  await load();
};

async function load(){
  try{
    var res = await fetch('/api/me', { headers:{ 'Authorization':'Bearer '+accessToken } }).then(function(r){return r.json();});
    emp = res.employee || res;
  }catch(e){ $('loading').textContent='تعذّر تحميل بياناتك'; return; }
  $('loading').style.display='none'; $('app').style.display='block';
  renderSeason(); renderHeader(); renderBranches();
}

function renderHeader(){
  var items = [
    ['المستوى', emp.level!=null?emp.level:'—'],
    ['XP', num(emp.total_xp)],
    ['الكوينز', num(emp.coins)],
    ['الصفقات', num(emp.total_deals)],
    ['اللقب', emp.title||'—']
  ];
  $('hdr').innerHTML = items.map(function(it){
    return '<div class="stat"><div class="v">'+it[1]+'</div><div class="l">'+it[0]+'</div></div>';
  }).join('');
}

function renderSeason(){
  var now=new Date(), active=null;
  for (var i=0;i<SEASONS.length;i++){ if (SEASONS[i].test(now)){ active=SEASONS[i]; break; } }
  if (!active) return;
  var el=$('season'); el.classList.add('show');
  el.querySelector('.t').textContent = active.name + ' — ' + active.mult;
  el.querySelector('.d').textContent = active.desc;
}

function renderBranches(){
  $('branches').innerHTML = BRANCHES.map(function(b){
    var val = Number(emp[b.field])||0;
    var maxN = b.nodes[b.nodes.length-1].n;
    var pct = Math.min(100, Math.round(val/maxN*100));
    var unlocked = b.nodes.filter(function(n){return val>=n.n;}).length;
    var nodes = b.nodes.map(function(n){
      var done = val>=n.n;
      var remain = done ? '✓ مفتوح' : (num(n.n-val)+' '+b.unit+' باقي');
      return '<div class="node '+(done?'unlocked':'locked')+'">'+
        '<div class="ic">'+(done?n.ic:'🔒')+'</div>'+
        '<div class="info"><div class="nm">'+n.nm+'</div><div class="ds">'+n.ds+'</div></div>'+
        '<div class="badge">'+remain+'</div></div>';
    }).join('');
    return '<div class="branch">'+
      '<h2>'+b.icon+' '+b.name+'</h2>'+
      '<div class="meta">'+num(val)+' '+b.unit+' · فتحت '+unlocked+'/'+b.nodes.length+' مهارات</div>'+
      '<div class="bar"><i style="width:'+pct+'%"></i></div>'+
      nodes+'</div>';
  }).join('');
}

boot();
