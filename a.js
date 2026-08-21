/* AlSaeb CRM — runtime AR<->EN i18n engine */
(function () {
  window.getLang = function(){ return localStorage.getItem('alsaeb_lang')==='en' ? 'en' : 'ar'; };
  var DICT = window.I18N_AR_EN || {};
  var RULES = [
    [/^\s*أهلاً\s*[،,]?\s*/, 'Welcome, '],
    [/تقدّم المستوى/g, 'Level progress'],
    [/المستوى\s*·?\s*([0-9\u0660-\u0669][0-9\u0660-\u0669,]*)/g, 'Level $1'],
    [/([0-9\u0660-\u0669][0-9\u0660-\u0669,]*)\s*(?:صفقة|صفقات)/g, '$1 deals'],
    [/([0-9\u0660-\u0669][0-9\u0660-\u0669,]*)\s*ليدز?/g, '$1 leads'],
    [/·\s*الآن/g, '\u00b7 now'],
    [/^\s*الآن\s*$/, 'now'],
    /* ⚠️ النص اللي فيه **رقم متغيّر** مستحيل يبقى في قاموس —
       «٥ رسائل» و«٦ رسائل» مدخلين مختلفين. قياس التغطية على كل
       شاشة طلّع إن دي أكبر كتلة باقية بعد التواريخ.
       القواعد بتمسك الشكل وتسيب الرقم. */
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:رسالة|رسائل)/g, '$1 messages'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:مكالمة|مكالمات)/g, '$1 calls'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*موظف(?:ين)?/g, '$1 employees'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:عقارات|عقار)/g, '$1 properties'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:مشاريع|مشروع)/g, '$1 projects'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*(?:ساعات|ساعة)/g, '$1 hours'],
    [/([0-9٠-٩][0-9٠-٩.,]*)\s*بموقع دقيق/g, '$1 geolocated'],
    /* الوقت النسبي — `_ofAgo` بيولّده */
    [/اتضاف\s*من\s*([0-9٠-٩]+)\s*يوم/g, 'added $1d ago'],
    [/رجع للأرشيف\s*من\s*([0-9٠-٩]+)\s*يوم/g, 'released $1d ago'],
    [/استلمته\s*من\s*([0-9٠-٩]+)\s*يوم/g, 'claimed $1d ago'],
    [/من\s*([0-9٠-٩]+)\s*يوم/g, '$1d ago'],
    [/من\s*([0-9٠-٩]+)\s*ساعة/g, '$1h ago'],
    [/من\s*([0-9٠-٩]+)\s*دقيقة/g, '$1m ago'],
    /* الترقيم */
    [/صفحة\s*([0-9٠-٩]+)\s*من\s*([0-9٠-٩,]+)/g, 'Page $1 of $2'],
    [/عرض\s*([0-9٠-٩,]+)\s*[–-]\s*([0-9٠-٩,]+)\s*من\s*([0-9٠-٩,]+)/g,
     'Showing $1–$2 of $3'],
    [/متأخر\s*\(([0-9٠-٩]+%)\)/g, 'Overdue ($1)'],
    [/صفحة\s*([0-9٠-٩]+)\s*\/\s*([0-9٠-٩,]+)/g, 'Page $1 / $2'],
    [/بدون فريق/g, 'No team'],
    /* المسمّيات والحالات جوّه نص مركّب — القاموس بيطابق العقدة
       كاملة، فـ«موظف مبيعات · Level 1» مابيوصلهاش. القواعد بتشتغل
       على جزء من النص. */
    [/مندوب مبيعات نشط/g, 'Active sales agents'],
    [/موظف مبيعات/g, 'Sales agent'],
    [/مدير مبيعات/g, 'Sales manager'],
    [/غير موزّعة/g, 'Unassigned'],
    [/توزيع تلقائي بالتساوي/g, 'Auto-distribute evenly'],
    [/إجمالي الليدز/g, 'Total leads'],
    [/بياناتي الشخصية/g, 'My personal data'],
    [/اتضاف\s+([0-9٠-٩\/\-]+)/g, 'added $1'],
    [/\(متأخرة\)/g, '(overdue)'],
    [/غيّر حالة ليد/g, 'changed a lead status'],
    [/^\s*مسحوب\s*$/, 'Claimed'],
    [/^\s*أرشيف\s*$/, 'Archive'],
    [/^\s*كلاينت\s*$/, 'Client'],
    [/عقار\s*·\s*listings/g, 'Property · listings'],
    [/عام\s*·\s*other/g, 'General · other'],
    /* ── قواعد إضافية: سدّ ثغرات الترجمة (نصوص فيها أسماء/أرقام
       متغيّرة، فمستحيل تبقى في القاموس). القالب بيتترجم، الاسم يفضل. ── */
    [/آخر\s*([0-9٠-٩]+)\s*(?:أيام|يوم)/g, 'Last $1 days'],
    [/آخر\s*([0-9٠-٩]+)\s*(?:hours|ساعة|ساعات)/g, 'Last $1 hours'],
    [/النهاردة\s*\(آخر\s*([0-9٠-٩]+)\s*hours\)/g, 'Today (last $1 hours)'],
    [/([0-9٠-٩]+)\s*leads\s*مفتوح/g, '$1 leads open'],
    [/([0-9٠-٩]+)\s*leads\s*موزّعة/g, '$1 leads assigned'],
    [/([0-9٠-٩]+)\s*فعل/g, '$1 actions'],
    [/([0-9٠-٩]+)\s*حمام/g, '$1 bath'],
    [/([0-9٠-٩.]+)\s*د(?=\s|$|،|·)/g, '$1 min'],
    [/·\s*إيجار/g, '· Rent'],
    [/·\s*بيع/g, '· Sale'],
    /* رسائل النشاط (feed) — القالب ثابت والاسم متغيّر */
    [/(.+?)\s*كتب ملاحظة على\s*(.+)/g, '$1 wrote a note on $2'],
    [/(.+?)\s*حرّك حالة\s*(.+)/g, '$1 moved the status of $2'],
    [/(.+?)\s*اتغيّرت حالته على إيد\s*(.+)/g, "$1's status changed by $2"],
    [/(.+?)\s*رفع السماعة ودق لـ\s*(.+?)\.?\s*ده اللي بنستناه\.?/g, '$1 picked up and called $2. Exactly what we want.'],
    [/(.+?)\s*سجّل حضور/g, '$1 checked in'],
    [/(.+?)\s*سجّل انصراف/g, '$1 checked out'],
    [/رسالة من\s*(.+?)\s*لـ\s*(.+?)\s*—\s*ماشي كده/g, 'Message from $1 to $2 — good'],
    [/📞\s*مكالمة من\s*(.+?)\s*لـ\s*(.+?)\s*—\s*تسجّلت عندي/g, '📞 Call from $1 to $2 — logged'],
    [/(.+?):\s*عمل مكالمة/g, '$1: made a call'],
    [/([0-9٠-٩]+)\s*مندوب/g, '$1 agents'],
    [/تغيير حالة:/g, 'Status changes:'],
    [/ملاحظات:/g, 'Notes:'],
    [/حضور:/g, 'Attendance:'],
    [/انصراف:/g, 'Check-outs:'],
    [/([0-9٠-٩]+)\s*يوم/g, '$1 days'],
    /* لوحة الشرف / رأي «صائب» — أجزاء ثابتة فيها أرقام/أسماء متغيّرة */
    [/([0-9٠-٩]+)\s*حركة محسوبة/g, '$1 actions counted'],
    [/\/\s*يوم/g, '/day'],
    [/آخر حركة/g, 'last action'],
    [/شغّال:\s*([0-9٠-٩]+)\s*حركة في أسبوعين\s*\(([0-9٠-٩.]+)\/day\)،?\s*فوق الحد\.?/g,
     'Active: $1 actions in two weeks ($2/day), over the limit.'],
    [/الحد\s*([0-9٠-٩]+)\s*حركة\/day/g, 'limit $1 actions/day'],
    [/الحد\s*([0-9٠-٩]+)\/day\s*·\s*محسوب من وسيط\s*([0-9٠-٩.]+)\s*لـ/g,
     'Limit $1/day · from a $2 median for'],
    [/التقييم من\s*([0-9٠-٩]+)\s*leads\s*فأكتر/g, 'Rating from $1+ leads'],
    [/([0-9٠-٩]+)\s*agents\s*على\s*([0-9٠-٩]+)\s*days/g, '$1 agents over $2 days'],
    [/معاه\s*([0-9٠-٩]+)\s*leads\s*وصفر حركة محسوبة في أسبوعين\.\s*ده أوضح حالة تستاهل وقفة معاه\.?/g,
     'Has $1 leads and zero counted actions in two weeks. The clearest case worth pausing on.'],
    [/معاهم شغل ومش بيلمسوه:/g, "have work but aren't touching it:"],
    [/أنشط واحد:/g, 'Most active:'],
    [/معاهم ليدز وصفر حركة الأسبوع ده\.\s*أجيبلك أسماءهم؟/g,
     'They have leads and zero activity this week. Want me to fetch their names?'],
    [/ملهمش صاحب\.\s*أوزّع دفعة\s*([0-9٠-٩]+)\s*لكل مندوب؟\s*السقف هيحميك من الإغراق\.?/g,
     'No owner. Distribute a batch of $1 per agent? The cap protects you from overload.'],
    [/مفيش حاجة بتولّع،?\s*بس عندي كلمتين تستاهلوا:/g,
     'Nothing is on fire, but I have a couple of things worth noting:'],
    [/✅ الشركة رابحة خلال الفترة المحددة — صافي الربح:/g,
     '✅ Company is profitable in the selected period — net profit:'],
    [/سحب الليدز الساكتة/g, 'Pull dormant leads'],
    [/(.+?)\s*بعت واتساب لـ\s*(.+)/g, '$1 sent a WhatsApp to $2'],
    /* الفاصلة العربية → لاتينية في الوضع الإنجليزي (تجميلي) */
    [/،/g, ','],
    [/د\.إ/g, 'AED'],
    /* الأرقام الهندية (٠-٩) → لاتينية في الوضع الإنجليزي. لازم تفضل
       آخر قاعدة — بتشتغل على أي رقم عربي فاضل. دالة مش نص. */
    [/[٠-٩]/g, function (d) { return '٠١٢٣٤٥٦٧٨٩'.indexOf(d); }]
  ];

  var lang = localStorage.getItem('alsaeb_lang') || 'ar';
  var SKIP = { SCRIPT:1, STYLE:1, NOSCRIPT:1, TEXTAREA:1, CODE:1, PRE:1 };
  function norm(s){ return s.replace(/\s+/g,' ').trim(); }
  function tnode(node){
    if (node.nodeType === 3){
      var p = node.parentNode;
      if (!p || SKIP[p.nodeName]) return;
      if (lang === 'en'){
        if (node.__ar != null) return;
        var raw = node.nodeValue;
        var m = raw.match(/^(\s*)([\s\S]*?)(\s*)$/);
        var key = norm(m[2]);
        if (key){ if(DICT[key]){ node.__ar=raw; node.nodeValue=m[1]+DICT[key]+m[3]; } else { var _rep=m[2],_ch=false; for(var _r=0;_r<RULES.length;_r++){ if(RULES[_r][0].test(_rep)){ _rep=_rep.replace(RULES[_r][0],RULES[_r][1]); _ch=true; } } if(_ch){ node.__ar=raw; node.nodeValue=m[1]+_rep+m[3]; } } }
      } else {
        if (node.__ar != null){ node.nodeValue = node.__ar; node.__ar = null; }
      }
      return;
    }
    if (node.nodeType !== 1 || SKIP[node.nodeName]) return;
    ['placeholder','title','aria-label'].forEach(function(a){
      if (!node.hasAttribute || !node.hasAttribute(a)) return;
      var ak = '__ar_'+a;
      if (lang === 'en'){
        if (node.getAttribute(ak) != null) return;
        var key = norm(node.getAttribute(a));
        if (key && DICT[key]){ node.setAttribute(ak, node.getAttribute(a)); node.setAttribute(a, DICT[key]); }
      } else {
        if (node.getAttribute(ak) != null){ node.setAttribute(a, node.getAttribute(ak)); node.removeAttribute(ak); }
      }
    });
    var ch = node.childNodes;
    for (var i=0;i<ch.length;i++) tnode(ch[i]);
  }
  function apply(){
    document.documentElement.setAttribute('dir', lang==='en'?'ltr':'rtl');
    document.documentElement.setAttribute('lang', lang);
    if (document.body) tnode(document.body);
    var b = document.getElementById('lang-toggle-btn');
    if (b) b.textContent = lang==='en'?'AR':'EN';
  }
  window.toggleLang = function(){ lang = lang==='en'?'ar':'en'; localStorage.setItem('alsaeb_lang', lang); try{location.reload();}catch(_){apply();} };
  window.__applyLang = apply;
  // ⚠️ التجميع في إطار واحد (rAF) بدل المعالجة المتزامنة لكل تعديل.
  //
  // رندر جدول الليدز بيولّد **عشرات** التعديلات (skeleton، أزرار سريعة
  // على كل صف، ترقيم، أنيميشن الأرقام...). المعالج القديم كان بيمشي على
  // الشجرة **متزامن مع كل تعديل** — يعني عشرات المرور الكامل في الرندر
  // الواحد، وده كان بيعطّل الصفحة وقت إضافة/تعديل ليد. دلوقتي بنجمّع
  // العُقد المضافة ونعالجها **مرة واحدة** بعد ما الرندر يهدأ.
  var _pendingNodes = [];
  var _queued = false;
  function _flush(){
    _queued = false;
    var batch = _pendingNodes; _pendingNodes = [];
    for (var i=0;i<batch.length;i++){
      var n = batch[i];
      // العقدة ممكن تكون اتشالت قبل ما نوصلها — نتخطّاها بأمان
      if (n && (n.nodeType === 3 || n.nodeType === 1)) { try { tnode(n); } catch(_e){} }
    }
  }
  var mo = new MutationObserver(function(muts){
    if (lang !== 'en') return;
    for (var i=0;i<muts.length;i++){ var a=muts[i].addedNodes; for (var j=0;j<a.length;j++) _pendingNodes.push(a[j]); }
    if (_queued || !_pendingNodes.length) return;
    _queued = true;
    (window.requestAnimationFrame || window.setTimeout)(_flush, 0);
  });
  function boot(){ apply(); if (document.body) mo.observe(document.body,{childList:true,subtree:true}); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot); else boot();
})();
