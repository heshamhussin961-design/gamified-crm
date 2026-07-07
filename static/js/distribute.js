(function () {
  'use strict';
  function addAutoTitle(){ try{ var form=document.getElementById('distribute-form'); if(!form) return; var card=form.closest('.card'); if(!card||card._rdTitled) return;
    var t=document.createElement('div'); t.className='rd-card-title'; t.innerHTML='<i class="ti ti-bolt"></i> توزيع تلقائي بالتساوي';
    var sub=document.createElement('div'); sub.className='rd-card-sub'; sub.textContent='بيوزّع الليدز غير المخصصة بالتناوب على كل موظفي المبيعات النشطين.';
    card.insertBefore(sub,form); card.insertBefore(t,sub); card._rdTitled=true; }catch(e){} }
  function prettifyResult(){ try{ var box=document.getElementById('dist-result'); if(!box) return;
    new MutationObserver(function(){ try{ var pre=box.querySelector('pre'); if(!pre) return; var obj=null; try{ obj=JSON.parse(pre.textContent); }catch(e){ return; }
      if(!obj||typeof obj!=='object') return; var n=(obj.leads_assigned!=null)?obj.leads_assigned:(obj.assigned!=null?obj.assigned:null); var a=(obj.agents_involved!=null)?obj.agents_involved:null; if(n==null) return;
      box.innerHTML='<div class="rd-dist-ok"><div class="rd-dist-ok-h"><i class="ti ti-circle-check"></i> تم التوزيع بنجاح</div><div class="rd-dist-stats">'+
        '<div class="rd-dist-stat"><div class="rd-dist-num">'+Number(n).toLocaleString('en-US')+'</div><div class="rd-dist-lbl">ليد اتوزّع</div></div>'+
        (a!=null?'<div class="rd-dist-stat"><div class="rd-dist-num">'+a+'</div><div class="rd-dist-lbl">موظف</div></div>':'')+
        '</div></div>'; }catch(e){} }).observe(box,{childList:true,subtree:true}); }catch(e){} }
  function init(){ addAutoTitle(); prettifyResult(); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
