(function () {
  'use strict';
  var PAGE_SIZE=20;
  var TARGETS=['listings-grid','offplan-list','developers-list'];
  function injectStyle(){ if(document.getElementById('rd-pager-style')) return; var s=document.createElement('style'); s.id='rd-pager-style';
    s.textContent='.rd-pager{ display:flex; justify-content:center; align-items:center; gap:6px; flex-wrap:wrap; margin:22px 0 10px; }'+
      '.rd-pg-btn{ min-width:36px; height:36px; padding:0 11px; border-radius:10px; border:1px solid var(--color-divider,#EAECF0); background:var(--color-surface,#fff); color:var(--color-text,#111827); font-weight:700; font-size:14px; cursor:pointer; font-variant-numeric:tabular-nums; transition:all .15s ease; }'+
      '.rd-pg-btn:hover:not(:disabled){ border-color:var(--color-primary,#2563EB); color:var(--color-primary,#2563EB); }'+
      '.rd-pg-btn.active{ background:var(--color-primary,#2563EB); color:#fff !important; border-color:var(--color-primary,#2563EB); }'+
      '.rd-pg-btn:disabled{ opacity:.4; cursor:default; }'+
      '.rd-pg-ell{ color:var(--color-text-dim,#98A2B3); padding:0 2px; }';
    document.head.appendChild(s); }
  function getCards(c){ return Array.prototype.slice.call(c.children).filter(function(el){ if(el.nodeType!==1) return false; var cl=el.classList; if(!cl) return false; if(cl.contains('rd-pager')||cl.contains('bh-empty')||cl.contains('col-span-full')) return false; return cl.contains('bh-card')||cl.contains('card'); }); }
  function ensurePager(c){ var p=c.nextElementSibling; if(p&&p.classList&&p.classList.contains('rd-pager')) return p; p=document.createElement('div'); p.className='rd-pager'; c.parentNode.insertBefore(p,c.nextSibling); return p; }
  function showPage(cards,page){ var s=(page-1)*PAGE_SIZE, e=s+PAGE_SIZE; cards.forEach(function(el,idx){ el.style.display=(idx>=s&&idx<e)?'':'none'; }); }
  function buildPager(pager,pages,cur,onGo){ pager.innerHTML='';
    function btn(label,page,o){ var b=document.createElement('button'); b.type='button'; b.className='rd-pg-btn'+(o&&o.active?' active':''); b.textContent=label; if(o&&o.disabled){ b.disabled=true; } else { b.addEventListener('click',function(){ onGo(page); }); } pager.appendChild(b); }
    btn('‹',cur-1,{disabled:cur<=1});
    var win=[]; [1,2,cur-1,cur,cur+1,pages-1,pages].forEach(function(p){ if(p>=1&&p<=pages&&win.indexOf(p)===-1) win.push(p); });
    win.sort(function(a,b){ return a-b; }); var last=0;
    win.forEach(function(p){ if(last&&p-last>1){ var e=document.createElement('span'); e.className='rd-pg-ell'; e.textContent='…'; pager.appendChild(e); } btn(String(p),p,{active:p===cur}); last=p; });
    btn('›',cur+1,{disabled:cur>=pages}); }
  // ⚠️ الحاويات اللي بترقّم نفسها بتتعلّم بـ`data-paged` (شوف
  // `renderPaged` في `admin.html`). الملف ده بيرقّم بطريقة «ارسم الكل
  // وبعدين اخفي» — وهي الطريقة اللي خلّت شاشة المشاريع تبني ١٥ ألف
  // عنصر عشان تعرض ٢٠ (`TBT = 3,370ms`).
  //
  // من غير الحارس ده هيبقى فيه مرقّمين على نفس الحاوية: بتاعنا
  // بيرسم ٢٠، وده يشوف ٢٠ فيقول «أقل من الحد» ويخفي شريطه — يعني
  // مايكسرش حاجة، بس بيفضل يراقب ويعيد الحساب على الفاضي مع كل رندر.
  function paginate(c){ try{ if(c.hasAttribute('data-paged')) return; var cards=getCards(c); var pager=ensurePager(c);
    if(cards.length<=PAGE_SIZE){ pager.style.display='none'; cards.forEach(function(el){ el.style.display=''; }); return; }
    pager.style.display=''; var pages=Math.ceil(cards.length/PAGE_SIZE); var cur=c._rdPage||1; if(cur>pages)cur=pages; if(cur<1)cur=1; c._rdPage=cur;
    showPage(cards,cur);
    var onGo=function(p){ if(p<1||p>pages)return; c._rdPage=p; showPage(cards,p); buildPager(pager,pages,p,onGo); try{ c.scrollIntoView({block:'nearest',behavior:'smooth'}); }catch(e){} };
    buildPager(pager,pages,cur,onGo); }catch(e){} }
  function setup(){ TARGETS.forEach(function(id){ var c=document.getElementById(id); if(!c) return; paginate(c);
    if(!c._rdPgObs){ c._rdPgObs=true; var pend=false; new MutationObserver(function(){ if(pend)return; pend=true; requestAnimationFrame(function(){ pend=false;
      // ⚠️ كان بيرجّع لصفحة ١ مع **أي** تغيير — يعني كل تحديث خلفي كل ٤٥
      // ثانية كان بيرمي المستخدم من صفحة ٢ لصفحة ١ وهو بيقرا. الرسم بيعلّم
      // نفسه `_rdKeepPage` لو هو تحديث خلفي؛ الفلتر والبحث بيرجّعوا لـ١ عادي.
      if(c._rdKeepPage){ c._rdKeepPage=false; } else { c._rdPage=1; } paginate(c); }); }).observe(c,{childList:true}); } }); }
  function init(){ injectStyle(); setup(); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
