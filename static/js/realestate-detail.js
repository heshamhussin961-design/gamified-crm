(function () {
  'use strict';
  // ⚠️ الدالة دي كانت **بترجّع النص زي ما هو**:
  //
  //     function esc(s){ return (s==null?'':String(s)); }
  //
  //  اسمها `esc` وبتتنادى في كل مكان بيتحط في `innerHTML` (العنوان،
  //  الوصف، الموقع، اسم المبنى، رقم التصريح، السمات) — يعني كانت
  //  بتقول إنها بتهرّب وهي مابتعملش حاجة. أي حد بيقرا السطر اللي
  //  بيستخدمها بيفتكر الحقن مقفول.
  //
  //  بيانات الوحدات دي مش موثوقة: بتتكتب من الوكلاء وبتتستورد من
  //  `dubizzle_parser.py` و`import_offplan.py`. فالعنوان اللي فيه
  //  وسم HTML كان بيتحط في الصفحة كوسم.
  //
  //  التهريب دلوقتي حقيقي — نفس الطريقة المستخدمة في
  //  `static/js/live-chat.js`: المتصفح هو اللي بيهرّب عن طريق
  //  `textContent`، فمفيش حرف بيفوت.
  function esc(s){
    var d = document.createElement('div');
    d.textContent = (s == null ? '' : String(s));
    return d.innerHTML;
  }
  function imgsOf(l){ try{ return (window.bhImgs?window.bhImgs(l):(l.images||[]))||[]; }catch(e){ return []; } }
  function arrOf(v){ try{ return window.bhArr?window.bhArr(v):(Array.isArray(v)?v:[]); }catch(e){ return []; } }
  function money(n,cur){ return (Number(n)||0).toLocaleString('en-US')+' '+(cur||'AED'); }
  var SC={available:'#16a34a',reserved:'#e08a3c',sold:'#dc2626',rented:'#7c3aed',off_market:'#6b7280'};
  // العربي الرسمي من Property Finder لو موجود — شوف lstText في 03-leaderboard.js
  function T(l,k){ try{ return window.lstText?window.lstText(l,k):(l[k]||''); }catch(e){ return l[k]||''; } }
  function statusLabel(s){ return (window.LISTING_STATUS_LABELS&&window.LISTING_STATUS_LABELS[s])||s||'—'; }
  var _gal=[],_gi=0,_cur=null;
  function buildDetail(l){
    _gal=imgsOf(l); _gi=0; _cur=l;
    var sl=statusLabel(l.status), sc=SC[l.status]||'#6b7280'; var tp=l.listing_type==='sale'?'بيع':'إيجار';
    var area=Number(l.area_sqft)||0; var ppm=area>0?Math.round((Number(l.price)||0)/area):null; var m2=area>0?(area*0.092903).toFixed(1):null;
    var furn=l.furnished==null?'—':(l.furnished===true||l.furnished==='true'||l.furnished==='furnished'?'نعم':(l.furnished===false?'لا':esc(l.furnished)));
    var info=[['السعر',money(l.price,l.currency)],['النوع',tp],['الحالة',sl],['نوع العقار',esc(l.property_type)||'—'],['المدينة',esc(l.city)||'—'],['المنطقة',esc(l.district)||'—'],['الموقع',esc(T(l,'location'))||'—'],['غرف النوم',l.bedrooms==null?'—':l.bedrooms],['الحمامات',l.bathrooms==null?'—':l.bathrooms],['المساحة',area?area.toLocaleString()+' sqft'+(m2?' ('+m2+' m²)':''):'—'],['سعر المتر²',ppm?ppm.toLocaleString()+' AED/sqft':'—'],['المبنى',esc(l.building_name)||'—'],['الطابق',l.floor_number==null?'—':l.floor_number],['مواقف سيارات',l.parking_spots==null?0:l.parking_spots],['مفروش',furn],['الإطلالة',esc(l.view_type)||'—'],['رقم التصريح',esc(l.permit_number)||'—'],['المرجع',esc(l.reference_number)||'—'],['المالك',(l.owners&&l.owners.name)||'—'],['الوكيل',(l.agents&&l.agents.full_name)||'غير مسند']];
    var feats=arrOf(l.features);
    var infoRows=info.map(function(r){ return '<div class="rdx-row"><div class="k">'+r[0]+'</div><div class="v">'+r[1]+'</div></div>'; }).join('');
    var featHtml=feats.length?feats.map(function(f){ return '<div class="rdx-feat"><span>✓</span>'+esc(f)+'</div>'; }).join(''):'<div class="rdx-muted">لا توجد سمات مضافة</div>';
    var thumbs=_gal.map(function(g,k){ return '<img src="'+g+'" data-k="'+k+'" class="rdx-thumb'+(k===0?' active':'')+'" onerror="this.style.opacity=0.3">'; }).join('');
    var mainImg=_gal.length?'<img id="rdx-main-img" src="'+_gal[0]+'" onerror="this.style.opacity=0.2">':'<div class="rdx-noimg">🏠 لا توجد صور</div>';
    return '<div class="rdx"><div class="rdx-bar"><button class="rdx-close" type="button">✕ إغلاق</button><button class="rdx-editbtn" type="button">✏️ تعديل</button></div>'+
      '<div class="rdx-headrow"><div><h1 class="rdx-title">'+(esc(T(l,'title'))||'—')+'</h1><div class="rdx-pills"><span class="rdx-pill" style="background:#1d4ed8">'+tp+'</span><span class="rdx-pill" style="background:'+sc+'">'+sl+'</span>'+(area?'<span class="rdx-pill rdx-pill-soft">'+area.toLocaleString()+' sqft</span>':'')+'</div></div><div class="rdx-bigprice">'+money(l.price,l.currency)+'</div></div>'+
      '<div class="rdx-tabs"><button class="rdx-tab active" data-target="rdx-info">المعلومات</button><button class="rdx-tab" data-target="rdx-about">الوصف</button><button class="rdx-tab" data-target="rdx-features">السمات</button><button class="rdx-tab" data-target="rdx-location">الموقع</button></div>'+
      '<div id="rdx-info" class="rdx-main"><div class="rdx-left"><div class="rdx-rows">'+infoRows+'</div></div><div class="rdx-right"><div class="rdx-gal">'+mainImg+(_gal.length>1?'<button class="rdx-nav prev" type="button">‹</button><button class="rdx-nav next" type="button">›</button>':'')+(_gal.length?'<button class="rdx-expand" type="button" title="تكبير">⛶</button>':'')+'</div>'+(_gal.length?'<div class="rdx-thumbs">'+thumbs+'</div>':'')+'</div></div>'+
      '<div id="rdx-about" class="rdx-sec"><h2>الوصف</h2><div class="rdx-about">'+(esc(T(l,'description'))||'لا يوجد وصف.')+'</div></div>'+
      '<div id="rdx-features" class="rdx-sec"><h2>السمات</h2><div class="rdx-feats">'+featHtml+'</div></div>'+
      '<div id="rdx-location" class="rdx-sec"><h2>الموقع</h2><div class="rdx-rows"><div class="rdx-row"><div class="k">الموقع</div><div class="v">'+(esc(T(l,'location'))||'—')+'</div></div><div class="rdx-row"><div class="k">المنطقة</div><div class="v">'+(esc(l.district)||'—')+'</div></div><div class="rdx-row"><div class="k">المدينة</div><div class="v">'+(esc(l.city)||'—')+'</div></div></div>'+((l.lat&&l.lng)?'<div id="rdx-map" style="height:260px;border-radius:12px;overflow:hidden;margin-top:12px;background:#0f172a"></div><a class="rdx-maplink" href="https://www.google.com/maps?q='+l.lat+','+l.lng+'" target="_blank">📍 افتح في الخريطة</a>':'<div class="rdx-row"><div class="k">الخريطة</div><div class="v">الوحدة دي مالهاش إحداثيات على الخريطة</div></div>')+'</div></div>';
  }
  function setGal(k){ if(!_gal.length) return; _gi=(k+_gal.length)%_gal.length; var m=document.getElementById('rdx-main-img'); if(m){ m.src=_gal[_gi]; m.style.opacity=1; } Array.prototype.forEach.call(document.querySelectorAll('.rdx-thumb'),function(t,i){ t.classList.toggle('active',i===_gi); }); }
  function openLightbox(){ if(!_gal.length) return; var ov=document.createElement('div'); ov.className='rdx-lb'; var idx=_gi;
    function render(){ ov.innerHTML='<button class="rdx-lb-close" type="button">✕</button><button class="rdx-lb-nav prev" type="button">‹</button><img src="'+_gal[idx]+'"><button class="rdx-lb-nav next" type="button">›</button><div class="rdx-lb-count">'+(idx+1)+' / '+_gal.length+'</div>'; }
    render(); document.body.appendChild(ov);
    function close(){ ov.remove(); document.removeEventListener('keydown',onkey); }
    ov.addEventListener('click',function(e){ if(e.target.classList.contains('rdx-lb-close')||e.target===ov) close(); else if(e.target.classList.contains('prev')){ idx=(idx-1+_gal.length)%_gal.length; render(); } else if(e.target.classList.contains('next')){ idx=(idx+1)%_gal.length; render(); } });
    function onkey(e){ if(e.key==='Escape') close(); else if(e.key==='ArrowRight'){ idx=(idx+1)%_gal.length; render(); } else if(e.key==='ArrowLeft'){ idx=(idx-1+_gal.length)%_gal.length; render(); } }
    document.addEventListener('keydown',onkey); }
  function wire(){ var root=document.getElementById('lst-detail'); if(!root) return;
    var cl=root.querySelector('.rdx-close'); if(cl) cl.addEventListener('click',function(){ if(window.closeListingDetail) closeListingDetail(); });
    var eb=root.querySelector('.rdx-editbtn'); if(eb) eb.addEventListener('click',function(){ if(window.editListing&&_cur) editListing(_cur.id); });
    Array.prototype.forEach.call(root.querySelectorAll('.rdx-tab'),function(t){ t.addEventListener('click',function(){ Array.prototype.forEach.call(root.querySelectorAll('.rdx-tab'),function(x){ x.classList.remove('active'); }); t.classList.add('active'); var el=document.getElementById(t.getAttribute('data-target')); if(el) el.scrollIntoView({behavior:'smooth',block:'start'}); }); });
    var pv=root.querySelector('.rdx-nav.prev'); if(pv) pv.addEventListener('click',function(){ setGal(_gi-1); });
    var nx=root.querySelector('.rdx-nav.next'); if(nx) nx.addEventListener('click',function(){ setGal(_gi+1); });
    Array.prototype.forEach.call(root.querySelectorAll('.rdx-thumb'),function(t){ t.addEventListener('click',function(){ setGal(+t.getAttribute('data-k')); }); });
    var ex=root.querySelector('.rdx-expand'); if(ex) ex.addEventListener('click',openLightbox);
    var mi=document.getElementById('rdx-main-img'); if(mi) mi.addEventListener('click',openLightbox); }
  // ⚠️⚠️ **العطل اللي الجزء ده اتكتب من أوله عشانه:**
  //
  //  الإخفاء كان بيتسجّل في مصفوفة عامة `window._rdHidden`. لو
  //  المستخدم فتح تفاصيل وحدة وهو فاتح تفاصيل وحدة تانية (من
  //  الخريطة، من صف في الجدول، أو ضغطتين)، `hideSiblings` بتشتغل
  //  تاني وتلاقي العناصر **متخفية أصلاً** فبتتخطاها — والمصفوفة
  //  بترجع **فاضية**. وقتها القفل مابيرجّعش حاجة، فالعنوان والأزرار
  //  والفلاتر بيفضلوا `display:none` **للأبد**، والشاشة تبان فاضية
  //  ومفيهاش غير خانة البحث. والتنقل والرجوع مابيصلّحوش — الحالة
  //  محفوظة في الـDOM.
  //
  //  اتشاف على نسخة عميل يوم ١٨ سبتمبر ٢٠٢٦ (لقطة شاشة من حسين).
  //
  //  الحل: العلامة على العنصر نفسه (`data-rd-hidden`)، فالاسترجاع
  //  بيلاقيها مهما اتنادت الدالة كام مرة، ومش معتمد على متغيّر عام.
  function hideSiblings(){ var sec=document.querySelector('section[data-view="listings"]'); if(!sec) return; var bh=document.getElementById('bh-listings');
    Array.prototype.forEach.call(sec.children,function(ch){ if(ch===bh) return; if(ch.classList.contains('hidden')||ch.classList.contains('bh-hidden')) return; if(ch.style.display==='none'&&ch.getAttribute('data-rd-hidden')!=='1') return; ch.setAttribute('data-rd-hidden','1'); ch.style.display='none'; }); }
  function restoreSiblings(){ Array.prototype.forEach.call(document.querySelectorAll('[data-rd-hidden="1"]'),function(ch){ ch.style.display=''; ch.removeAttribute('data-rd-hidden'); });
    var gw=document.getElementById('listings-grid-wrap'); if(gw&&gw.style.display==='none'){ gw.style.display=''; }
    window._rdHidden=[]; }
  // حزام أمان: أي دخول لشاشة العقارات بيرجّع كل حاجة مخفية.
  // لو فضل فيه حالة عالقة من نسخة قديمة في تبويب مفتوح، دي بتنضّفها.
  window.rdRestoreListings = restoreSiblings;
  function override(){
    if(window.openListingDetail&&!window.openListingDetail._rdx){ window.openListingDetail=function(i){ var l=(window._listingsCache||[])[i]; if(!l) return; var det=document.getElementById('lst-detail'); if(!det) return; restoreSiblings(); det.innerHTML=buildDetail(l); det.classList.remove('bh-hidden'); var gw=document.getElementById('listings-grid-wrap'); if(gw){ gw.style.display=''; gw.classList.add('bh-hidden'); } hideSiblings(); try{ var bhl=document.getElementById('bh-listings'); if(bhl) bhl.scrollIntoView({block:'start'}); }catch(e){} wire(); showMap(l); }; window.openListingDetail._rdx=true; }
    if(window.closeListingDetail&&!window.closeListingDetail._rdx){ window.closeListingDetail=function(){ var det=document.getElementById('lst-detail'); if(det) det.classList.add('bh-hidden'); var gw=document.getElementById('listings-grid-wrap'); if(gw){ gw.classList.remove('bh-hidden'); gw.style.display=''; } restoreSiblings(); }; window.closeListingDetail._rdx=true; }
  }
  // ⚠️ الخريطة بتتحمّل **عند فتح التفاصيل بس** — مكتبة Leaflet
  //  ٣ ملفات، ومحمّلينها في كل فتحة للنظام يعني تحميل مدفوع لميزة
  //  مش كل الناس بتفتحها. `ensureLib` بيحمّلها مرة واحدة ويكاشها.
  function showMap(l){
    if(!l||!l.lat||!l.lng) return;
    var el=document.getElementById('rdx-map'); if(!el) return;
    var draw=function(){
      try{
        if(!window.L) return;
        var m=L.map(el,{scrollWheelZoom:false,attributionControl:false}).setView([+l.lat,+l.lng],15);
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19}).addTo(m);
        L.marker([+l.lat,+l.lng]).addTo(m).bindPopup(esc(T(l,'title')||'')).openPopup();
        // الحاوية بتتفتح وهي مخفية أحيانًا، فالمقاسات بتطلع صفر
        setTimeout(function(){ try{ m.invalidateSize(); }catch(e){} },250);
      }catch(e){ /* الخريطة زيادة — مش لازم توقّع التفاصيل */ }
    };
    if(window.L){ draw(); return; }
    if(typeof window.ensureLib==='function'){ window.ensureLib('leaflet').then(draw).catch(function(){}); }
  }
  function tableClick(){ document.addEventListener('click',function(e){ var tr=e.target.closest('#listings-body tr'); if(!tr) return; if(e.target.closest('button')||e.target.closest('a')||e.target.closest('input')) return; if(tr.classList.contains('rd-skel-row')) return; var eb=tr.querySelector('button[onclick*="editListing"]'); if(!eb) return; var m=(eb.getAttribute('onclick')||'').match(/editListing\('([^']+)'\)/); if(!m) return; var id=m[1]; var arr=window._listingsCache||[]; for(var k=0;k<arr.length;k++){ if(String(arr[k].id)===String(id)){ if(window.openListingDetail) window.openListingDetail(k); break; } } },true); }
  function init(){ override(); tableClick(); var n=0; var iv=setInterval(function(){ override(); if(++n>24) clearInterval(iv); },500); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
