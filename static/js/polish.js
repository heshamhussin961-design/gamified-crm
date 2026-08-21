(function () {
  'use strict';
  function injectStyle(){ if(document.getElementById('rd-polish-style')) return; var s=document.createElement('style'); s.id='rd-polish-style';
    s.textContent='.rd-skeleton{ background:linear-gradient(90deg, var(--color-bg,#f1f5f9) 25%, rgba(0,0,0,.06) 37%, var(--color-bg,#f1f5f9) 63%); background-size:960px 100%; animation:rdShimmerG 1.4s linear infinite; border-radius:8px; }'+
      '@keyframes rdShimmerG{ 0%{ background-position:-480px 0; } 100%{ background-position:480px 0; } }'+
      'tr.rd-skel-row td{ border-bottom:1px solid var(--color-divider,#EAECF0) !important; }'+
      'td.rd-empty-cell, .rd-empty-box{ text-align:center !important; padding:36px 16px !important; color:var(--color-text-dim,#98A2B3) !important; font-size:14px !important; }'+
      '.rd-empty-cell .rd-empty-ic, .rd-empty-box .rd-empty-ic{ display:block; font-size:30px; opacity:.5; margin-bottom:8px; }';
    document.head.appendChild(s); }
  function loadingText(el){ var t=el.textContent||''; return t.indexOf('جاري التحميل')!==-1||t.indexOf('جارٍ التحميل')!==-1||t.indexOf('جارى التحميل')!==-1; }
  function colCountOf(tbody){ try{ var table=tbody.closest('table'); var n=table?table.querySelectorAll('thead th').length:0; if(!n){ var fr=tbody.querySelector('tr'); n=fr?fr.querySelectorAll('td,th').length:0; } return n>0?n:5; }catch(e){ return 5; } }
  function skelTbody(tbody){ try{ if(!loadingText(tbody)) return; if(tbody.querySelector('.rd-skel-row')) return; var cols=colCountOf(tbody), rows=6, html='';
    for(var r=0;r<rows;r++){ html+='<tr class="rd-skel-row">'; for(var c=0;c<cols;c++){ var w=c===0?'40%':(Math.random()>0.5?'80%':'55%'); html+='<td style="padding:14px 16px;"><div class="rd-skeleton" style="height:13px;width:'+w+';"></div></td>'; } html+='</tr>'; }
    tbody.innerHTML=html; }catch(e){} }
  function scanTables(){ try{ Array.prototype.forEach.call(document.querySelectorAll('table tbody'),skelTbody); }catch(e){} }
  var EMPTY_RE=/^\s*(لا (توجد|يوجد)|مفيش|لا توجد نتائج)/;
  function enhanceEmpty(){ try{ Array.prototype.forEach.call(document.querySelectorAll('table tbody td[colspan]'),function(td){ if(td._rdEmpty) return; var t=(td.textContent||'').trim();
    if(EMPTY_RE.test(t)&&!loadingText(td)){ td._rdEmpty=true; td.classList.add('rd-empty-cell'); if(!td.querySelector('.rd-empty-ic')) td.innerHTML='<span class="rd-empty-ic">🗒️</span>'+t; } }); }catch(e){} }
  var pending=false, _obs=null;
  // ⚠️ بنفصل المراقبة وإحنا بنعدّل، ونرجّعها بعد ما نخلص. من غير كده
  // التعديلات بتاعتنا (skeleton/تفريغ) بتشغّل المراقب تاني = سلسلة
  // بتصادم مع باقي المراقبين على نفس الصفحة = تعطيل.
  function runAll(){ if(pending) return; pending=true; requestAnimationFrame(function(){ pending=false;
    if(_obs) _obs.disconnect(); try{ scanTables(); enhanceEmpty(); }catch(e){} if(_obs&&document.body) _obs.observe(document.body,{childList:true,subtree:true}); }); }
  function init(){ injectStyle(); scanTables(); enhanceEmpty(); try{ _obs=new MutationObserver(runAll); _obs.observe(document.body,{childList:true,subtree:true}); }catch(e){} }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
