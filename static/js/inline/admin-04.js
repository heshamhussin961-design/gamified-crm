/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 4 من 9
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ الترتيب والمكان **مهمّين**: الملف ده بيتحمّل من غير `defer`
 *  وفي نفس مكانه القديم بالظبط في القالب. البلوك IIFE بيشتغل
 *  فورًا وممكن يلمس عناصر فوقه في الصفحة — أي نقل أو دمج مع
 *  بلوك تاني بيغيّر حالة الـDOM وقت التشغيل.
 *
 *  السبب: `script-src-elem` كان بيتخالف على /admin، وده بيمنع
 *  شيل `unsafe-inline` من الـCSP. المحتوى اتنقل حرفيًا.
 * ══════════════════════════════════════════════════════════════ */
// ⚠️ **متشتغلش لوحدها عند التحميل** — بتتنده من `showApp()` في
// app-admin.js بعد الدخول وللأدمن/المدير بس.
//
// العطلة اللي كانت موجودة: الجولة كانت IIFE بتشتغل فور تحميل
// `/admin`، يعني **قبل تسجيل الدخول** — فكانت بتطبّ فوق شاشة
// الدخول وتغطّي زرارها (z-index 99999)، وبمحتوى إداري («أقسام
// الإدارة») بيتعرض حتى لمندوب المبيعات. أول موظف جديد كان
// هيتفرمل على أول شاشة.
window.__startAdminOnboarding = function(){
  if (localStorage.getItem('ob_admin_done')) return;
  var steps=[
   {e:'\uD83D\uDC4B',t:'أهلاً بيك في لوحة التحكم',b:'جولة سريعة (٥ خطوات) على أهم أقسام الإدارة. تقدر تتخطاها في أي وقت.'},
   {e:'\uD83D\uDC65',t:'ابدأ بفريقك',b:'من «الفريق» ضيف موظفين المبيعات، عدّل أدوارهم، أو اقفل/افتح أي حساب بضغطة.'},
   {e:'\uD83C\uDFAF',t:'وزّع الليدز',b:'استورد الليدز من Excel أو استقبلها من Webhooks، ووزّعها تلقائياً على الفريق.'},
   {e:'\u2705',t:'اعتمد العمليات',b:'العمليات اللي بيرفعها المندوبين بتيجي لك للاعتماد من قسم «العمليات».'},
   {e:'\uD83D\uDCCA',t:'تابع الأداء',b:'الـ Dashboard وKPI وتقارير الـ AI بيدّوك صورة كاملة عن أداء الفريق. بالتوفيق!'}
  ];
  var i=0,ov=document.getElementById('obOverlay'),dots=document.getElementById('obDots');
  steps.forEach(function(_,k){var d=document.createElement('span');if(k===0)d.className='active';dots.appendChild(d);});
  function render(){document.getElementById('obEmoji').textContent=steps[i].e;document.getElementById('obTitle').textContent=steps[i].t;document.getElementById('obBody').textContent=steps[i].b;[].forEach.call(dots.children,function(d,k){d.className=(k===i?'active':'');});document.getElementById('obNext').textContent=(i===steps.length-1?'تمام، يلا \uD83D\uDE80':'التالي');}
  function done(){localStorage.setItem('ob_admin_done','1');ov.classList.remove('show');}
  document.getElementById('obNext').onclick=function(){if(i<steps.length-1){i++;render();}else{done();}};
  document.getElementById('obSkip').onclick=done;
  render();ov.classList.add('show');
};
