/* ══════════════════════════════════════════════════════════════
 *  اتستخرج من templates/admin.html — بلوك 5 من 9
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
  if(window.__smartSelectInit) return; window.__smartSelectInit=true;
  var openSel=null;
  function norm(s){return (s||'').toString().toLowerCase()
    .replace(/[ً-ْٰ]/g,'')
    .replace(/[آأإ]/g,'ا')
    .replace(/ى/g,'ي')
    .replace(/ة/g,'ه')
    .replace(/[‎‏]/g,'').trim();}
  function isRTL(){var d=document.documentElement.getAttribute('dir')||document.body.getAttribute('dir')||getComputedStyle(document.body).direction;return d==='rtl';}
  function selectedText(sel){var o=sel.options[sel.selectedIndex];return o?o.textContent.trim():'';}
  function isPlaceholder(sel){var o=sel.options[sel.selectedIndex];return !o||o.value==='';}
  function syncLabel(sel){var w=sel.__ssWrap;if(!w)return;var lbl=w.querySelector('.ss-label');
    lbl.textContent=selectedText(sel)||(sel.options[0]?sel.options[0].textContent.trim():'');
    w.querySelector('.ss-trigger').classList.toggle('ss-placeholder',isPlaceholder(sel));}
  function buildList(sel,filter){var list=sel.__ssPanel.querySelector('.ss-list');var q=norm(filter);
    list.innerHTML='';var any=false;
    for(var i=0;i<sel.options.length;i++){var o=sel.options[i];var txt=o.textContent.trim();
      if(q&&norm(txt).indexOf(q)===-1)continue;any=true;
      var d=document.createElement('div');d.className='ss-opt'+(i===sel.selectedIndex?' ss-sel':'');
      if(o.disabled)d.setAttribute('data-disabled','1');d.setAttribute('data-idx',i);d.textContent=txt;list.appendChild(d);}
    if(!any){var e=document.createElement('div');e.className='ss-empty';e.textContent='لا توجد نتائج';list.appendChild(e);}}
  function place(sel){var w=sel.__ssWrap,p=sel.__ssPanel,t=w.querySelector('.ss-trigger');
    var r=t.getBoundingClientRect();
    p.style.minWidth=r.width+'px';
    var pw=p.offsetWidth,ph=p.offsetHeight,vw=window.innerWidth,vh=window.innerHeight,rtl=isRTL();
    var left=rtl?(r.right-pw):r.left;
    if(left+pw>vw-8)left=vw-pw-8;
    if(left<8)left=8;
    var top=r.bottom+6;
    if(top+ph>vh-8 && (r.top-ph-6)>8)top=r.top-ph-6;
    p.style.left=left+'px';p.style.top=top+'px';}
  function triggerOffscreen(sel){var r=sel.__ssWrap.querySelector('.ss-trigger').getBoundingClientRect();
    return r.bottom<0||r.top>window.innerHeight||r.right<0||r.left>window.innerWidth;}
  function open(sel){if(openSel)close();openSel=sel;
    var w=sel.__ssWrap,p=sel.__ssPanel,inp=p.querySelector('.ss-search');
    syncLabel(sel);inp.value='';buildList(sel,'');
    place(sel);
    w.classList.add('ss-open');p.classList.add('ss-open');
    var s=p.querySelector('.ss-opt.ss-sel');if(s)s.scrollIntoView({block:'nearest'});
    setTimeout(function(){inp.focus();},20);}
  function close(){if(!openSel)return;var s=openSel;openSel=null;
    s.__ssWrap.classList.remove('ss-open');s.__ssPanel.classList.remove('ss-open');}
  function pick(sel,idx){if(sel.options[idx]&&sel.options[idx].disabled)return;
    if(sel.selectedIndex!==idx){sel.selectedIndex=idx;
      sel.dispatchEvent(new Event('input',{bubbles:true}));sel.dispatchEvent(new Event('change',{bubbles:true}));}
    syncLabel(sel);close();}
  function moveActive(p,dir){var opts=[].slice.call(p.querySelectorAll('.ss-opt'));if(!opts.length)return;
    var cur=p.querySelector('.ss-opt.ss-active');var i=cur?opts.indexOf(cur):-1;i+=dir;
    if(i<0)i=opts.length-1;if(i>=opts.length)i=0;
    opts.forEach(function(o){o.classList.remove('ss-active');});opts[i].classList.add('ss-active');
    opts[i].scrollIntoView({block:'nearest'});}
  function enhance(sel){if(sel.__ss||sel.multiple||sel.size>1)return;if(sel.hasAttribute('data-no-smart'))return;sel.__ss=true;
    var wrap=document.createElement('div');wrap.className='ss-wrap';
    var st=sel.getAttribute('style')||'';var mw=st.match(/max-width\s*:\s*[^;]+/i);var ww=st.match(/(?:^|;)\s*width\s*:\s*[^;]+/i);
    if(mw)wrap.style.maxWidth=mw[0].split(':')[1].trim();if(ww)wrap.style.width=ww[0].split(':').pop().trim();
    sel.parentNode.insertBefore(wrap,sel);wrap.appendChild(sel);sel.__ssWrap=wrap;
    var origCls=sel.className;sel.classList.add('ss-native');
    var trig=document.createElement('button');trig.type='button';trig.className='ss-trigger '+origCls;
    trig.setAttribute('aria-haspopup','listbox');
    trig.innerHTML='<span class="ss-label"></span><span class="ss-caret">▾</span>';
    wrap.appendChild(trig);
    var panel=document.createElement('div');panel.className='ss-panel';
    panel.innerHTML='<div class="ss-search-box"><span class="ss-mag">🔍</span>'+
      '<input type="text" class="ss-search" placeholder="بحث..." autocomplete="off" spellcheck="false"></div>'+
      '<div class="ss-list" role="listbox"></div>';
    document.body.appendChild(panel);                 // <-- anchored to body, escapes overflow/transform
    sel.__ssPanel=panel;syncLabel(sel);
    trig.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();
      if(panel.classList.contains('ss-open'))close();else open(sel);});
    var inp=panel.querySelector('.ss-search');
    inp.addEventListener('input',function(){buildList(sel,inp.value);place(sel);});
    inp.addEventListener('keydown',function(e){
      if(e.key==='ArrowDown'){e.preventDefault();moveActive(panel,1);}
      else if(e.key==='ArrowUp'){e.preventDefault();moveActive(panel,-1);}
      else if(e.key==='Enter'){e.preventDefault();var a=panel.querySelector('.ss-opt.ss-active')||panel.querySelector('.ss-opt');if(a)pick(sel,+a.getAttribute('data-idx'));}
      else if(e.key==='Escape'){e.preventDefault();close();trig.focus();}});
    panel.querySelector('.ss-list').addEventListener('click',function(e){
      var o=e.target.closest('.ss-opt');if(!o||o.getAttribute('data-disabled')==='1')return;
      pick(sel,+o.getAttribute('data-idx'));});
    sel.addEventListener('change',function(){syncLabel(sel);});
    new MutationObserver(function(){syncLabel(sel);}).observe(sel,{childList:true});}
  document.addEventListener('mousedown',function(e){
    if(openSel && !openSel.__ssWrap.contains(e.target) && !openSel.__ssPanel.contains(e.target))close();});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')close();});
  window.addEventListener('resize',function(){if(openSel)place(openSel);},{passive:true});
  window.addEventListener('scroll',function(e){
    if(!openSel)return;
    if(openSel.__ssPanel.contains(e.target))return;   // ignore scrolling inside the results list
    if(triggerOffscreen(openSel)){close();return;}
    place(openSel);                                    // keep panel glued under its filter
  },true);
  function scan(root){var list=(root||document).querySelectorAll('select:not(.ss-native)');for(var i=0;i<list.length;i++)enhance(list[i]);}
  // ⚠️ كان بيعمل `scan(document)` — يعني `querySelectorAll` على
  // **الصفحة كلها** بعد أي تغيير في أي مكان. والصفحة دي ٨٩١ كيلوبايت،
  // فكل رندر لجدول ليدز كان بيمشي على كل عنصر `select` في النظام من
  // أوله. دلوقتي بنفحص العناصر اللي **اتضافت** بس.
  function boot(){scan(document);var pending=[],queued=false;
    var mo=new MutationObserver(function(muts){
      for(var i=0;i<muts.length;i++){var a=muts[i].addedNodes;
        for(var j=0;j<a.length;j++){if(a[j].nodeType===1)pending.push(a[j]);}}
      if(queued||!pending.length)return;queued=true;
      requestAnimationFrame(function(){queued=false;
        var batch=pending;pending=[];
        for(var k=0;k<batch.length;k++){
          var n=batch[k];
          if(n.tagName==='SELECT')enhance(n);else scan(n);}});});
    mo.observe(document.body,{childList:true,subtree:true});}
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
