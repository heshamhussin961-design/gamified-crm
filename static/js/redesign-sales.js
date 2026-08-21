(function () {
  'use strict';
  function colCount(){ try{ var n=document.querySelectorAll('#leads-table-wrap thead th').length; return n>0?n:11; }catch(e){ return 11; } }
  function buildSkeletonRows(rows){ var cols=colCount(), html='';
    for(var r=0;r<rows;r++){ html+='<tr class="rd-skel-row">';
      for(var c=0;c<cols;c++){ var w=c===2?'70%':(c===cols-1?'40%':(Math.random()>0.5?'85%':'60%'));
        html+='<td style="padding:17px 16px;"><div class="rd-skeleton" style="height:14px;width:'+w+';"></div></td>'; } html+='</tr>'; } return html; }
  function isLoading(body){ try{ var t=body.textContent||''; return t.indexOf('جاري التحميل')!==-1||t.indexOf('جارٍ التحميل')!==-1; }catch(e){ return false; } }
  function watchSkeleton(){ var body=document.getElementById('leads-body'); if(!body) return;
    var _o=null, _p=false;
    // بنفصل المراقبة وقت كتابة الـskeleton، وبندبلج المعالج بإطار
    // واحد — عشان مايفضلش يشتغل مع كل تغيير نص (زي أنيميشن الأرقام)
    // ويعمل سلسلة تعطّل الصفحة.
    var apply=function(){ try{ if(isLoading(body)&&!body.querySelector('.rd-skel-row')){ if(_o)_o.disconnect(); body.innerHTML=buildSkeletonRows(8); if(_o&&document.getElementById('leads-body')) _o.observe(body,{childList:true,subtree:true,characterData:true}); } }catch(e){} };
    apply(); _o=new MutationObserver(function(){ if(_p)return; _p=true; (window.requestAnimationFrame||window.setTimeout)(function(){ _p=false; apply(); },0); }); _o.observe(body,{childList:true,subtree:true,characterData:true}); }
  function animateBadge(el){ try{ if(el._rdBusy) return; var raw=el.textContent||''; var m=raw.match(/[\d,]+/); if(!m) return;
      var target=parseInt(m[0].replace(/,/g,''),10); if(isNaN(target)||target<=0) return; if(el._rdLast===target) return; el._rdLast=target; el._rdBusy=true;
      var prefix=raw.slice(0,m.index), suffix=raw.slice(m.index+m[0].length); var dur=750,start=performance.now(),from=0;
      function tick(now){ var p=Math.min(1,(now-start)/dur), eased=1-Math.pow(1-p,3); var val=Math.round(from+(target-from)*eased);
        el.textContent=prefix+val.toLocaleString('en-US')+suffix; if(p<1){ requestAnimationFrame(tick); } else { el.textContent=prefix+target.toLocaleString('en-US')+suffix; el._rdBusy=false; } }
      requestAnimationFrame(tick); }catch(e){ el._rdBusy=false; } }
  function watchBadge(){ var el=document.getElementById('leads-total-badge'); if(!el) return; animateBadge(el);
    new MutationObserver(function(){ animateBadge(el); }).observe(el,{childList:true,subtree:true,characterData:true}); }
  var focusIdx=-1;
  function injectStyle(){ if(document.getElementById('rd-sales-style')) return; var s=document.createElement('style'); s.id='rd-sales-style';
    s.textContent='#leads-body tr.rd-kbd-focus{ background: rgba(37,99,235,.08) !important; box-shadow: inset 4px 0 0 var(--color-primary,#2563EB), inset 0 0 0 1px rgba(37,99,235,.22) !important; }'+
      '#leads-kanban .kanban-card[draggable="true"]{ cursor: grab; }'+
      '#leads-kanban .kanban-card.rd-dragging{ opacity:.45; }'+
      '#leads-kanban .kanban-column-body.rd-drag-over{ outline:2px dashed var(--color-primary,#2563EB); outline-offset:-4px; background:rgba(37,99,235,.05); border-radius:12px; }';
    document.head.appendChild(s); }
  function dataRows(){ try{ return Array.prototype.slice.call(document.querySelectorAll('#leads-body tr')).filter(function(tr){
    if(tr.classList.contains('rd-skel-row')) return false; if(tr.offsetParent===null) return false; return tr.querySelectorAll('td').length>3; }); }catch(e){ return []; } }
  function clearFocus(){ try{ var p=document.querySelector('#leads-body tr.rd-kbd-focus'); if(p) p.classList.remove('rd-kbd-focus'); }catch(e){} focusIdx=-1; }
  function setFocus(idx){ var rows=dataRows(); if(!rows.length) return; if(idx<0) idx=0; if(idx>=rows.length) idx=rows.length-1;
    var p=document.querySelector('#leads-body tr.rd-kbd-focus'); if(p) p.classList.remove('rd-kbd-focus'); focusIdx=idx; var el=rows[idx]; el.classList.add('rd-kbd-focus'); try{ el.scrollIntoView({block:'nearest'}); }catch(e){} }
  function move(d){ var rows=dataRows(); if(!rows.length) return; if(focusIdx<0) setFocus(d>0?0:rows.length-1); else setFocus(focusIdx+d); }
  function openFocused(){ var rows=dataRows(); if(!rows.length) return; var i=focusIdx>=0?focusIdx:0; if(rows[i]){ try{ rows[i].click(); }catch(e){} } }
  function clickView(w){ var id=w==='kanban'?'leads-view-kanban-btn':'leads-view-table-btn'; var b=document.getElementById(id); if(b){ try{ b.click(); }catch(e){} } }
  function typing(){ var a=document.activeElement; if(!a) return false; var t=(a.tagName||'').toLowerCase(); return t==='input'||t==='textarea'||t==='select'||a.isContentEditable; }
  function leadsVisible(){ var w=document.getElementById('leads-table-wrap'); return !!(w&&w.offsetParent!==null); }
  function onKey(e){ try{ if(typing()||e.ctrlKey||e.metaKey||e.altKey) return; if(!leadsVisible()) return; var code=e.code, key=e.key;
    if(code==='KeyJ'||key==='ArrowDown'){ move(1); e.preventDefault(); } else if(code==='KeyK'||key==='ArrowUp'){ move(-1); e.preventDefault(); }
    else if(key==='Enter'){ if(focusIdx>=0){ openFocused(); e.preventDefault(); } } else if(code==='Digit1'){ clickView('table'); } else if(code==='Digit2'){ clickView('kanban'); } else if(key==='Escape'){ clearFocus(); } }catch(err){} }
  function watchKeyboard(){ document.addEventListener('keydown',onKey,true); var body=document.getElementById('leads-body'); if(body) new MutationObserver(function(){ clearFocus(); }).observe(body,{childList:true}); }
  var STATUSES=['new','contacted','interested','meeting_set','negotiation','closed_won','closed_lost']; var dragCard=null, fromBody=null;
  function extractId(card){ try{ var oc=card.getAttribute('onclick')||''; var m=oc.match(/openLeadDetail\('([^']+)'\)/); return m?m[1]:null; }catch(e){ return null; } }
  function cols(kb){ return Array.prototype.slice.call(kb.querySelectorAll('.kanban-column')); }
  function statusOfBody(kb,body){ try{ var col=body.closest('.kanban-column'); var i=cols(kb).indexOf(col); return i>=0?STATUSES[i]:null; }catch(e){ return null; } }
  function refreshCounts(kb){ cols(kb).forEach(function(col){ var body=col.querySelector('.kanban-column-body'); if(!body) return; var n=body.querySelectorAll('.kanban-card').length;
    var cs=col.querySelector('.kanban-column-count'); if(cs) cs.textContent=n; var empty=body.querySelector('.kanban-empty');
    if(n===0&&!empty){ var d=document.createElement('div'); d.className='kanban-empty'; d.textContent='لا يوجد ليدز'; body.appendChild(d); } if(n>0&&empty) empty.remove(); }); }
  function callApi(path,opts){ if(typeof api==='function') return api(path,opts); if(window.api) return window.api(path,opts); return Promise.reject(new Error('api غير متاح')); }
  function notify(msg,type){ try{ if(typeof toast==='function') toast(msg,type); else if(window.toast) window.toast(msg,type); }catch(e){} }
  function moveCard(kb,card,srcBody,dstBody){ var id=extractId(card); if(!id) return; var from=statusOfBody(kb,srcBody), to=statusOfBody(kb,dstBody); if(!to||from===to) return;
    dstBody.appendChild(card); refreshCounts(kb);
    callApi('/api/leads/'+id+'/status',{method:'PATCH',body:{status:to,reason:'سحب من الكانبان'}})
      .then(function(){ notify('✅ تم تغيير الحالة','ok'); })
      .catch(function(err){ try{ srcBody.appendChild(card); refreshCounts(kb); }catch(e){} notify((err&&err.message)?err.message:'تعذّر تغيير الحالة','error'); }); }
  function bindKanban(kb){ if(kb._rdDnd) return; kb._rdDnd=true;
    kb.addEventListener('dragstart',function(e){ var card=e.target&&e.target.closest?e.target.closest('.kanban-card'):null; if(!card) return; dragCard=card; fromBody=card.closest('.kanban-column-body'); card.classList.add('rd-dragging'); try{ e.dataTransfer.effectAllowed='move'; e.dataTransfer.setData('text/plain',extractId(card)||'1'); }catch(er){} });
    kb.addEventListener('dragend',function(){ if(dragCard) dragCard.classList.remove('rd-dragging'); dragCard=null; Array.prototype.forEach.call(kb.querySelectorAll('.rd-drag-over'),function(x){ x.classList.remove('rd-drag-over'); }); });
    kb.addEventListener('dragover',function(e){ var body=e.target&&e.target.closest?e.target.closest('.kanban-column-body'):null; if(!body) return; e.preventDefault(); try{ e.dataTransfer.dropEffect='move'; }catch(er){} body.classList.add('rd-drag-over'); });
    kb.addEventListener('dragleave',function(e){ var body=e.target&&e.target.closest?e.target.closest('.kanban-column-body'):null; if(body) body.classList.remove('rd-drag-over'); });
    kb.addEventListener('drop',function(e){ var dst=e.target&&e.target.closest?e.target.closest('.kanban-column-body'):null; if(!dst) return; e.preventDefault(); dst.classList.remove('rd-drag-over'); if(dragCard&&fromBody){ try{ moveCard(kb,dragCard,fromBody,dst); }catch(er){} } }); }
  function watchKanban(){ var kb=document.getElementById('leads-kanban'); if(!kb) return;
    var enable=function(){ try{ bindKanban(kb); kb.querySelectorAll('.kanban-card').forEach(function(c){ c.setAttribute('draggable','true'); }); }catch(e){} };
    enable(); new MutationObserver(function(){ enable(); }).observe(kb,{childList:true,subtree:true}); }
  function init(){ injectStyle(); try{ watchSkeleton(); }catch(e){} try{ watchBadge(); }catch(e){} try{ watchKeyboard(); }catch(e){} try{ watchKanban(); }catch(e){} }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
