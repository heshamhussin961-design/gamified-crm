(function () {
  'use strict';
  var LABELS={new:'جديد',contacted:'تم التواصل',interested:'مهتم',no_answer:'لم يرد',meeting_set:'اجتماع محدد',negotiation:'تفاوض',closed_won:'فاز',closed_lost:'خسارة',rejected:'غير مهتم'};
  function statusLabel(s){ return (window.STATUS_LABELS&&window.STATUS_LABELS[s])||LABELS[s]||s; }
  function animateKpi(el){ try{ var node=el.firstChild; if(!node||node.nodeType!==3) return; var m=(node.nodeValue||'').match(/[\d,]+/); if(!m) return;
    var target=parseInt(m[0].replace(/,/g,''),10); if(isNaN(target)) return; if(el._kTarget===target) return; el._kTarget=target;
    var dur=800,start=performance.now();
    function tick(now){ var p=Math.min(1,(now-start)/dur), e=1-Math.pow(1-p,3); node.nodeValue=Math.round(target*e).toLocaleString('en-US'); if(p<1) requestAnimationFrame(tick); else node.nodeValue=target.toLocaleString('en-US'); }
    requestAnimationFrame(tick); }catch(er){} }
  function watchKpi(){ var grid=document.getElementById('dash-quick-stats'); if(!grid) return; var run=function(){ try{ grid.querySelectorAll('.kpi-value').forEach(animateKpi); }catch(e){} }; run(); new MutationObserver(run).observe(grid,{childList:true,subtree:true}); }
  function watchPipeline(){ var box=document.getElementById('pipeline-cards'); if(!box) return; var run=function(){ try{ box.querySelectorAll('.chip[class*="status-"]').forEach(function(ch){ var t=(ch.textContent||'').trim(); if(LABELS[t]) ch.textContent=statusLabel(t); }); }catch(e){} }; run(); new MutationObserver(run).observe(box,{childList:true,subtree:true}); }
  function init(){ try{ watchKpi(); }catch(e){} try{ watchPipeline(); }catch(e){} }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
