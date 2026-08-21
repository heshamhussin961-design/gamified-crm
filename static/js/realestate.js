(function () {
  'use strict';
  var RE_VIEWS=['listings','owners','offplan','developers','transactions'];
  function injectStyle(){ if(document.getElementById('rd-re-style')) return; var s=document.createElement('style'); s.id='rd-re-style';
    s.textContent='#lst-detail{ position:relative; }'+
      '.bh-close-x{ position:absolute; top:14px; left:14px; width:40px; height:40px; border-radius:50%; display:flex; align-items:center; justify-content:center; font-size:18px; line-height:1; cursor:pointer; background:var(--color-surface,#fff); border:1px solid var(--color-divider,#EAECF0); color:var(--color-text,#111827); box-shadow:0 2px 10px rgba(16,24,40,.14); transition:all .15s ease; z-index:6; }'+
      '.bh-close-x:hover{ background:var(--color-danger,#EF4444); color:#fff; border-color:transparent; transform:scale(1.06); }'+
      '.bh-card{ position:relative; }'+
      '.bh-card-num{ position:absolute; top:8px; right:8px; z-index:3; background:rgba(17,24,39,.80); color:#fff; font-size:11px; font-weight:800; padding:2px 9px; border-radius:999px; font-variant-numeric:tabular-nums; }'+
      '.rd-num-th,.rd-num-td{ width:46px; text-align:center !important; color:var(--color-text-dim,#98A2B3) !important; font-variant-numeric:tabular-nums; font-weight:700; }';
    document.head.appendChild(s); }
  function fixCloseBtn(){ try{ var d=document.getElementById('lst-detail'); if(!d) return; Array.prototype.forEach.call(d.querySelectorAll('.bh-back'),function(el){ var t=el.textContent||''; if(t.indexOf('رجوع')!==-1&&!el.classList.contains('bh-close-x')){ el.classList.add('bh-close-x'); el.textContent='✕'; el.title='إغلاق'; } }); }catch(e){} }
  function numberGrid(){ try{ var grid=document.getElementById('listings-grid'); if(!grid) return; Array.prototype.forEach.call(grid.querySelectorAll('.bh-card'),function(card){ if(card.querySelector('.bh-card-num')) return; var i=parseInt(card.getAttribute('data-i'),10); if(isNaN(i)) return; var b=document.createElement('span'); b.className='bh-card-num'; b.textContent='#'+(i+1); card.appendChild(b); }); }catch(e){} }
  function numberOneTable(tbl){ try{ var headRow=tbl.querySelector('thead tr'); if(headRow&&!headRow.querySelector('.rd-num-th')){ var th=document.createElement('th'); th.className='rd-num-th'; th.textContent='#'; headRow.insertBefore(th,headRow.firstChild); }
    var body=tbl.querySelector('tbody'); if(!body) return; var n=0;
    Array.prototype.forEach.call(body.children,function(tr){ if(tr.tagName!=='TR') return; if(tr.classList.contains('rd-skel-row')) return; var firstCell=tr.querySelector('td'); if(firstCell&&firstCell.hasAttribute('colspan')) return; if(tr.querySelector('.rd-num-td')){ n++; return; } n++; var td=document.createElement('td'); td.className='rd-num-td'; td.textContent=n; tr.insertBefore(td,tr.firstChild); }); }catch(e){} }
  function numberAllTables(){ RE_VIEWS.forEach(function(v){ try{ var sec=document.querySelector('section[data-view="'+v+'"]'); if(!sec) return; Array.prototype.forEach.call(sec.querySelectorAll('table'),numberOneTable); }catch(e){} }); }
  var pending=false, _obs=null;
  // بنفصل المراقبة وإحنا بنضيف الترقيم/الأرقام، ونرجّعها بعدين — عشان
  // التعديلات بتاعتنا ماتشغّلش المراقب تاني (سلسلة = تعطيل).
  function runAll(){ if(pending) return; pending=true; requestAnimationFrame(function(){ pending=false;
    if(_obs) _obs.disconnect(); try{ fixCloseBtn(); numberGrid(); numberAllTables(); }catch(e){} if(_obs&&document.body) _obs.observe(document.body,{childList:true,subtree:true}); }); }
  function init(){ injectStyle(); fixCloseBtn(); numberGrid(); numberAllTables(); try{ _obs=new MutationObserver(runAll); _obs.observe(document.body,{childList:true,subtree:true}); }catch(e){} }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
