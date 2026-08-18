(function () {
  'use strict';
  function animateKpi(el){ try{ var node=el.firstChild; if(!node||node.nodeType!==3) return; var m=(node.nodeValue||'').match(/[\d,]+/); if(!m) return; var target=parseInt(m[0].replace(/,/g,''),10); if(isNaN(target)) return; if(el._txT===target) return; el._txT=target; var dur=850,s=performance.now(); function tick(now){ var p=Math.min(1,(now-s)/dur), e=1-Math.pow(1-p,3); node.nodeValue=Math.round(target*e).toLocaleString('en-US'); if(p<1) requestAnimationFrame(tick); else node.nodeValue=target.toLocaleString('en-US'); } requestAnimationFrame(tick); }catch(e){} }
  function watchKpi(){ var g=document.getElementById('txn-summary'); if(!g) return; var run=function(){ try{ g.querySelectorAll('.kpi-value').forEach(animateKpi); }catch(e){} }; run(); rdWatch(g,{childList:true,subtree:true},run); }
  function stColor(s){ return {pending:'#a16207',approved:'#1d4ed8',completed:'#15803d',cancelled:'#b91c1c'}[s]||'#475569'; }
  function stBg(s){ return {pending:'rgba(234,179,8,.16)',approved:'rgba(37,99,235,.12)',completed:'rgba(22,163,74,.14)',cancelled:'rgba(239,68,68,.12)'}[s]||'rgba(100,116,139,.14)'; }
  function stLabel(s){ return (window.TXN_STATUS_LABELS&&window.TXN_STATUS_LABELS[s])||s||'—'; }
  function overrideView(){ if(window.viewTransaction&&window.viewTransaction._tx) return;
    window.viewTransaction=function(id){ try{ var t=(window._txnsCache||[]).find(function(x){ return String(x.id)===String(id); }); if(!t) return;
      var sc=stColor(t.status), sl=stLabel(t.status); var typeLabel=t.type==='sale'?'🏠 بيع':'🔑 إيجار'; var prop=(t.listings&&t.listings.title)||'—', buyer=(t.leads&&t.leads.name)||'—';
      var rows=''; rows+='<div class="txm-row"><span class="k">📅 التاريخ</span><span class="v">'+(t.created_at?new Date(t.created_at).toLocaleDateString(LOC()):'—')+'</span></div>';
      rows+='<div class="txm-row"><span class="k">🏠 العقار</span><span class="v">'+prop+'</span></div>';
      rows+='<div class="txm-row"><span class="k">👤 المشتري/المستأجر</span><span class="v">'+buyer+'</span></div>';
      rows+='<div class="txm-row"><span class="k">🔖 النوع</span><span class="v">'+typeLabel+'</span></div>';
      if(t.notes) rows+='<div class="txm-row"><span class="k">📝 ملاحظات</span><span class="v">'+t.notes+'</span></div>';
      var html='<div class="txm"><div class="txm-head"><div class="txm-title">🧾 تفاصيل العملية</div><span class="txm-pill" style="background:'+stBg(t.status)+';color:'+sc+';border:1px solid '+sc+'44">'+sl+'</span></div><div class="txm-amounts"><div class="txm-amt"><div class="l">المبلغ</div><div class="v" style="color:#16a34a">'+Number(t.amount||0).toLocaleString()+' <small>AED</small></div></div><div class="txm-amt"><div class="l">العمولة</div><div class="v" style="color:#2563eb">'+Number(t.commission_amount||0).toLocaleString()+' <small>AED</small></div></div></div><div class="txm-rows">'+rows+'</div><div class="txm-acts"><button class="btn btn-primary btn-sm" id="txm-edit">✏️ تعديل</button><button class="btn btn-sm" id="txm-del" style="color:var(--color-danger)">🗑️ حذف</button><button class="btn btn-ghost btn-sm" id="txm-close" style="margin-inline-start:auto">إغلاق</button></div></div>';
      var modal=document.createElement('div'); modal.className='txm-overlay'; if(!document.getElementById('txm-fix-style')){var _st=document.createElement('style');_st.id='txm-fix-style';_st.textContent='.txm-overlay{position:fixed!important;inset:0!important;z-index:99999!important;background:rgba(0,0,0,.55)!important;display:flex!important;align-items:flex-start!important;justify-content:center!important;overflow:auto!important;padding:32px 16px!important}.txm-box{background:var(--color-surface,#fff)!important;color:var(--color-text,#0f172a)!important;border-radius:16px!important;max-width:680px!important;width:100%!important;margin:0 auto!important;box-shadow:0 24px 60px rgba(0,0,0,.35)!important;max-height:none!important;height:auto!important}';document.head.appendChild(_st);} modal.onclick=function(e){ if(e.target===modal) modal.remove(); }; modal.innerHTML='<div class="txm-box">'+html+'</div>'; document.body.appendChild(modal);
      var ed=modal.querySelector('#txm-edit'); if(ed) ed.onclick=function(){ modal.remove(); if(window.editTransaction) editTransaction(t.id); };
      var dl=modal.querySelector('#txm-del'); if(dl) dl.onclick=function(){ modal.remove(); if(window.deleteTransaction) deleteTransaction(t.id); };
      var cl=modal.querySelector('#txm-close'); if(cl) cl.onclick=function(){ modal.remove(); };
      document.addEventListener('keydown',function esc(e){ if(e.key==='Escape'){ modal.remove(); document.removeEventListener('keydown',esc); } });
    }catch(e){} }; window.viewTransaction._tx=true; }
  function init(){ watchKpi(); overrideView(); var n=0; var iv=setInterval(function(){ overrideView(); if(++n>20) clearInterval(iv); },400); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
