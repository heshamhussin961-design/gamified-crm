(function () {
  'use strict';
  var STATUSES=['new','contacted','interested','no_answer','meeting_set','negotiation','closed_won','closed_lost','rejected'];
  var LABELS={new:'جديد',contacted:'تم التواصل',interested:'مهتم',no_answer:'لم يرد',meeting_set:'اجتماع محدد',negotiation:'تفاوض',closed_won:'فاز',closed_lost:'خسارة',rejected:'غير مهتم'};
  var COLORS={new:'#2563EB',contacted:'#7C3AED',interested:'#0891B2',no_answer:'#475569',meeting_set:'#C2410C',negotiation:'#B45309',closed_won:'#047857',closed_lost:'#BE123C',rejected:'#9F1239'};
  function statusLabel(s){ return (window.STATUS_LABELS&&window.STATUS_LABELS[s])||LABELS[s]||s; }
  function callApi(path,opts){ if(typeof api==='function') return api(path,opts); if(window.api) return window.api(path,opts); return Promise.reject(new Error('api غير متاح')); }
  function notify(msg,type){ try{ if(typeof toast==='function') toast(msg,type); else if(window.toast) window.toast(msg,type); }catch(e){} }
  function rowId(tr){ try{ var oc=tr.getAttribute('onclick')||''; var m=oc.match(/openLeadDetail\('([^']+)'\)/); return m?m[1]:null; }catch(e){ return null; } }
  function rowPhone(tr){ try{ var cell=tr.querySelector('td[style*="font-mono"]')||tr.querySelector('td[style*="--font-mono"]'); var txt=cell?cell.textContent:'';
    if(!txt){ var tds=tr.querySelectorAll('td'); for(var i=0;i<tds.length;i++){ var t=tds[i].textContent||''; if(/\+?\d[\d\s()\-]{6,}/.test(t)){ txt=t; break; } } }
    var d=(txt||'').replace(/[^\d]/g,''); return d.length>=7?d:null; }catch(e){ return null; } }
  // الرقم في القايمة متخفي لغير المالك — بنجيبه للّيد ده بس وقت
  // الضغط (`/api/leads/<id>/contact`)، وبيتسجّل مين فتحه.
  async function realPhone(row){
    var raw = String((row && (row.phone || row.dataset && row.dataset.phone)) || '');
    var id = row && (row.id || (row.dataset && row.dataset.leadId));
    if (raw.indexOf('\u2022') === -1 || !id) return raw;
    try {
      var r = await window.api('/api/leads/' + id + '/contact');
      return String(((r && (r.data || r)) || {}).phone || '');
    } catch (e) {
      if (window.toast) window.toast(e.message || 'تعذّر جلب الرقم', 'error');
      return '';
    }
  }
  window.__realPhone = realPhone;
  function waOpen(d){ try{ window.open('https://wa.me/'+d,'_blank'); }catch(e){} }
  function telOpen(d){ try{ var a=document.createElement('a'); a.href='tel:'+d; a.style.display='none'; document.body.appendChild(a); a.click(); document.body.removeChild(a); }catch(e){} }
  function injectStyle(){ if(document.getElementById('rd-qa-style')) return; var s=document.createElement('style'); s.id='rd-qa-style';
    s.textContent='.rd-qa{ display:inline-flex; gap:4px; margin-inline-end:8px; vertical-align:middle; }'+
      '.rd-qa-btn{ width:30px; height:30px; display:inline-flex; align-items:center; justify-content:center; border:1px solid var(--color-divider,#EAECF0); background:var(--color-surface,#fff); border-radius:9px; cursor:pointer; color:var(--color-text-muted,#667085); transition:all .15s; padding:0; }'+
      '.rd-qa-btn:hover{ transform:translateY(-1px); }'+
      '.rd-qa-wa:hover{ color:#fff; background:#25D366; border-color:#25D366; }'+
      '.rd-qa-call:hover{ color:#fff; background:#2563EB; border-color:#2563EB; }'+
      '.rd-qa-status:hover{ color:#fff; background:#7C3AED; border-color:#7C3AED; }'+
      '.rd-qa-btn i{ font-size:16px; }'+
      '#rd-qa-menu{ position:fixed; z-index:2147483645; min-width:160px; display:none; background:var(--color-card,#fff); border:1px solid var(--color-divider,#EAECF0); border-radius:12px; box-shadow:0 14px 40px rgba(16,24,40,.18); padding:6px; direction:rtl; }'+
      '#rd-qa-menu .rd-qa-item{ display:flex; align-items:center; gap:9px; padding:8px 11px; border-radius:8px; cursor:pointer; font-size:13.5px; color:var(--color-text,#111827); white-space:nowrap; }'+
      '#rd-qa-menu .rd-qa-item:hover{ background:rgba(37,99,235,.10); }';
    document.head.appendChild(s); }
  var menu=null, mTr=null, mId=null;
  function buildMenu(){ if(menu) return menu; menu=document.createElement('div'); menu.id='rd-qa-menu'; document.body.appendChild(menu); return menu; }
  function hideMenu(){ if(menu) menu.style.display='none'; }
  function updateChip(tr,status){ try{ var chip=tr.querySelector('.chip[class*="status-"]'); if(!chip) return; chip.className='chip status-'+status; chip.textContent=statusLabel(status); }catch(e){} }
  function applyStatus(tr,id,s){ var chip=tr.querySelector('.chip[class*="status-"]'); var prevTxt=chip?chip.textContent:'', prevCls=chip?chip.className:''; updateChip(tr,s);
    callApi('/api/leads/'+id+'/status',{method:'PATCH',body:{status:s,reason:'أكشن سريع'}}).then(function(){ notify('✅ تم تغيير الحالة','ok'); })
      .catch(function(err){ try{ if(chip){ chip.className=prevCls; chip.textContent=prevTxt; } }catch(e){} notify((err&&err.message)?err.message:'تعذّر تغيير الحالة','error'); }); }
  function openMenu(x,y,tr,id){ buildMenu(); menu.innerHTML=''; mTr=tr; mId=id;
    STATUSES.forEach(function(s){ var it=document.createElement('div'); it.className='rd-qa-item';
      it.innerHTML='<span style="width:8px;height:8px;border-radius:50%;background:'+(COLORS[s]||'#888')+';"></span><span>'+statusLabel(s)+'</span>';
      it.addEventListener('mousedown',function(e){ e.preventDefault(); }); it.addEventListener('click',function(){ hideMenu(); applyStatus(tr,id,s); }); menu.appendChild(it); });
    menu.style.display='block'; menu.style.visibility='hidden'; var mw=menu.offsetWidth,mh=menu.offsetHeight,vw=window.innerWidth,vh=window.innerHeight;
    if(x+mw>vw-6) x=vw-mw-6; if(y+mh>vh-6) y=y-mh-34; if(x<6) x=6; if(y<6) y=6; menu.style.left=x+'px'; menu.style.top=y+'px'; menu.style.visibility='visible'; }
  function mkBtn(icon,cls,title,fn){ var b=document.createElement('button'); b.type='button'; b.className='rd-qa-btn '+cls; b.title=title; b.innerHTML='<i class="ti '+icon+'"></i>';
    if(fn){ b.addEventListener('click',fn); } else { b.disabled=true; b.style.opacity='.3'; b.style.cursor='default'; } return b; }
  function decorate(tr){ try{ if(tr._rdQa) return; if(tr.classList.contains('rd-skel-row')) return; var tds=tr.querySelectorAll('td'); if(tds.length<4) return;
    var id=rowId(tr); var last=tds[tds.length-1]; if(!id||!last) return; var phone=rowPhone(tr);
    var wrap=document.createElement('span'); wrap.className='rd-qa';
    var wa=mkBtn('ti-brand-whatsapp','rd-qa-wa','واتساب', phone?function(e){ e.stopPropagation(); waOpen(phone); }:null);
    var call=mkBtn('ti-phone-call','rd-qa-call','اتصال', phone?function(e){ e.stopPropagation(); telOpen(phone); }:null);
    var st=mkBtn('ti-arrows-exchange','rd-qa-status','تغيير الحالة', function(e){ e.stopPropagation(); var r=st.getBoundingClientRect(); openMenu(r.left,r.bottom+4,tr,id); });
    wrap.appendChild(wa); wrap.appendChild(call); wrap.appendChild(st); last.insertBefore(wrap,last.firstChild); tr._rdQa=true; }catch(e){} }
  function scan(){ try{ var rows=document.querySelectorAll('#leads-body tr'); Array.prototype.forEach.call(rows,decorate); }catch(e){} }
  function init(){ injectStyle(); var body=document.getElementById('leads-body'); if(!body) return; scan();
    new MutationObserver(function(){ scan(); }).observe(body,{childList:true});
    document.addEventListener('click',function(e){ if(menu&&(!e.target||(e.target.closest&&e.target.closest('#rd-qa-menu')==null)&&(e.target.closest('.rd-qa-status')==null))) hideMenu(); },true);
    document.addEventListener('scroll',hideMenu,true); window.addEventListener('resize',hideMenu); document.addEventListener('keydown',function(e){ if(e.key==='Escape') hideMenu(); }); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
