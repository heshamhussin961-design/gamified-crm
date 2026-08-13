/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 6 من 9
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
(function(){
  if(window.__ssDevLogo) return; window.__ssDevLogo=true;
  function initials(name){
    name=(name||'').trim(); if(!name) return '';
    return name.replace(/[^A-Za-z؀-ۿ ]/g,' ').split(/\s+/).filter(Boolean).slice(0,2).map(function(w){return w[0];}).join('').toUpperCase();
  }
  function fix(img){
    if(img.__ssFixed) return; img.__ssFixed=true;
    var name=(img.getAttribute('alt')||img.getAttribute('title')||'').trim();
    var cs; try{ cs=getComputedStyle(img); }catch(e){ cs={}; }
    var w=(img.width||0)||parseInt(cs.width)||40, h=(img.height||0)||parseInt(cs.height)||40;
    var span=document.createElement('span');
    span.textContent = initials(name) || '🏢';
    span.title = name||'مطوّر';
    if(img.className) span.className=img.className;
    span.style.cssText='display:inline-flex;align-items:center;justify-content:center;'+
      'background:#1e293b;color:#93c5fd;font-weight:700;font-family:Cairo,sans-serif;'+
      'border-radius:8px;overflow:hidden;vertical-align:middle;line-height:1;'+
      'width:'+w+'px;height:'+h+'px;font-size:'+Math.max(10,Math.round(Math.min(w,h)*0.42))+'px;';
    if(img.parentNode) img.parentNode.replaceChild(span,img);
  }
  document.addEventListener('error', function(e){
    var t=e.target;
    if(t && t.tagName==='IMG' && /\/developers\//.test(t.src||'')){ fix(t); }
  }, true);
})();
