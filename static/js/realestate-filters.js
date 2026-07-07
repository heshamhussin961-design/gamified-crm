(function () {
  'use strict';
  function $id(i){ return document.getElementById(i); }
  function val(i){ var e=$id(i); return e?e.value:''; }
  function num(i){ var e=$id(i); if(!e) return null; var v=parseFloat(e.value); return isNaN(v)?null:v; }
  function distinct(arr,key){ var s={},o=[]; (arr||[]).forEach(function(x){ var v=x&&x[key]; if(v!=null&&v!==''&&!s[v]){ s[v]=1; o.push(v); } }); return o.sort(); }
  function fill(sel,vals){ if(!sel) return; var cur=sel.value; while(sel.options.length>1) sel.remove(1); vals.forEach(function(v){ sel.add(new Option(v,v)); }); sel.value=cur; }
  function mkSel(id,ph){ var s=document.createElement('select'); s.id=id; s.add(new Option(ph,'')); return s; }
  function mkInp(id,ph){ var e=document.createElement('input'); e.id=id; e.type='number'; e.placeholder=ph; return e; }
  function unconstrain(ids){ ids.forEach(function(id){ var e=$id(id); if(e){ e.style.maxWidth='none'; e.style.minWidth='0'; } }); }
  function lstFilter(list){ var city=val('rd-l-city'),dist=val('rd-l-district'),pt=val('rd-l-ptype'),ba=val('rd-l-bath'),m2min=num('rd-l-m2min'),m2max=num('rd-l-m2max');
    return (list||[]).filter(function(l){ if(city&&l.city!==city)return false; if(dist&&l.district!==dist)return false; if(pt&&l.property_type!==pt)return false;
      if(ba){ var b=l.bathrooms==null?-1:Number(l.bathrooms); if(ba==='4'){ if(b<4)return false; } else if(String(b)!==ba)return false; }
      if(m2min!=null||m2max!=null){ var ar=Number(l.area_sqft)||0; var ppm=ar>0?(Number(l.price)||0)/ar:0; if(m2min!=null&&ppm<m2min)return false; if(m2max!=null&&ppm>m2max)return false; } return true; }); }
  function fillListingSelects(){ var all=window._listingsAll||[]; fill($id('rd-l-city'),distinct(all,'city')); fill($id('rd-l-district'),distinct(all,'district')); fill($id('rd-l-ptype'),distinct(all,'property_type')); }
  function wrapListings(){ if(window.renderListingsGrid&&!window.renderListingsGrid._rdw){ var o=window.renderListingsGrid; var w=function(l){ var r=o(lstFilter(l)); try{ fillListingSelects(); }catch(e){} return r; }; w._rdw=true; window.renderListingsGrid=w; }
    if(window.renderListingsTable&&!window.renderListingsTable._rdw){ var o2=window.renderListingsTable; var w2=function(l){ return o2(lstFilter(l)); }; w2._rdw=true; window.renderListingsTable=w2; } }
  function applyL(){ if(window.applyListingFilters) try{ applyListingFilters(); }catch(e){} }
  function buildListingUI(){ var typeSel=$id('lst-type'), adv=$id('lst-adv'), s=$id('lst-search'); if(!typeSel||!adv||$id('rd-l-city')) return;
    var bar=typeSel.parentNode; bar.classList.add('rd-filterwrap');
    adv.classList.add('rd-advwrap'); adv.style.display='';
    unconstrain(['lst-currency','lst-price-min','lst-price-max','lst-beds','lst-area-min','lst-area-max','lst-search','lst-type','lst-status']);
    var anchor=adv.firstChild;
    var city=mkSel('rd-l-city','كل المدن'),dist=mkSel('rd-l-district','كل المناطق'),pt=mkSel('rd-l-ptype','كل أنواع العقار');
    [city,dist,pt].forEach(function(el){ el.className='select'; el.addEventListener('change',applyL); adv.insertBefore(el,anchor); });
    var m1=mkInp('rd-l-m2min','سعر المتر² من'),m2=mkInp('rd-l-m2max','سعر المتر² إلى');
    var ba=mkSel('rd-l-bath','كل الحمامات'); ['1','2','3','4'].forEach(function(b){ ba.add(new Option(b==='4'?'+4 حمام':b+' حمام',b)); });
    [m1,m2].forEach(function(e){ e.className='input'; e.addEventListener('input',function(){ clearTimeout(window._rdlf); window._rdlf=setTimeout(applyL,250); }); adv.appendChild(e); });
    ba.className='select'; ba.addEventListener('change',applyL); adv.appendChild(ba);
    var btn=document.createElement('button'); btn.type='button'; btn.className='rd-more-btn'; btn.textContent='⚙️ المزيد من الفلاتر';
    btn.addEventListener('click',function(){ var open=adv.classList.toggle('rd-open'); btn.textContent=open?'▴ فلاتر أقل':'⚙️ المزيد من الفلاتر'; });
    bar.appendChild(btn); fillListingSelects(); }
  function ofFilter(list){ var dist=val('rd-o-district'),pmin=num('rd-o-pmin'),pmax=num('rd-o-pmax');
    return (list||[]).filter(function(p){ if(dist&&p.location!==dist)return false; var pr=Number(p.price_from)||0; if(pmin!=null&&pr<pmin)return false; if(pmax!=null&&pr>pmax)return false; return true; }); }
  function fillOffplanSelects(){ fill($id('rd-o-district'),distinct(window._offplanCache,'location')); }
  function wrapOffplan(){ if(window.bhRenderCards&&!window.bhRenderCards._rdw){ var o=window.bhRenderCards; var w=function(list){ var f=ofFilter(list); window._offplanShown=f; var r=o(f); try{ fillOffplanSelects(); }catch(e){} return r; }; w._rdw=true; window.bhRenderCards=w; } }
  function applyO(){ if(window.bhFilter) try{ bhFilter(); }catch(e){} }
  function buildOffplanUI(){ var bar=document.querySelector('#bh-listing .bh-filterbar'); if(!bar||$id('rd-o-district')) return; bar.classList.add('rd-filterwrap');
    unconstrain(['bh-q','bh-f-city','bh-f-dev','bh-f-status','bh-f-price']);
    var dist=mkSel('rd-o-district','كل المناطق'); dist.className='bh-sel'; dist.addEventListener('change',applyO); bar.appendChild(dist);
    var adv=document.createElement('div'); adv.id='rd-o-adv'; adv.className='rd-advwrap';
    var pmin=mkInp('rd-o-pmin','السعر من'),pmax=mkInp('rd-o-pmax','السعر إلى');
    [pmin,pmax].forEach(function(e){ e.className='bh-sel'; e.addEventListener('input',function(){ clearTimeout(window._rdof); window._rdof=setTimeout(applyO,250); }); adv.appendChild(e); });
    bar.parentNode.insertBefore(adv,bar.nextSibling);
    var btn=document.createElement('button'); btn.type='button'; btn.className='rd-more-btn'; btn.textContent='⚙️ المزيد';
    btn.addEventListener('click',function(){ var open=adv.classList.toggle('rd-open'); btn.textContent=open?'▴ أقل':'⚙️ المزيد'; }); bar.appendChild(btn);
    fillOffplanSelects(); }
  function buildAll(){ try{ wrapListings(); }catch(e){} try{ wrapOffplan(); }catch(e){} try{ buildListingUI(); }catch(e){} try{ buildOffplanUI(); }catch(e){} }
  function init(){ buildAll(); var n=0; var iv=setInterval(function(){ n++; buildAll(); if(n>24) clearInterval(iv); },500); }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
