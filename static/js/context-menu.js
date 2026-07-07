(function () {
  'use strict';
  var menu=null, target=null, savedSel='';
  function isTextInput(el){ if(!el) return false; var tag=(el.tagName||''); if(tag==='TEXTAREA') return true;
    if(tag==='INPUT'){ var t=(el.type||'text').toLowerCase(); return ['text','search','email','tel','url','number','password',''].indexOf(t)!==-1; } return false; }
  function isEditable(el){ return isTextInput(el)||(el&&el.isContentEditable); }
  function selText(el){ try{ if(isTextInput(el)) return (el.value||'').substring(el.selectionStart,el.selectionEnd);
    var s=window.getSelection?window.getSelection().toString():''; return s||''; }catch(e){ return ''; } }
  function fallbackCopy(text){ try{ var ta=document.createElement('textarea'); ta.value=text; ta.style.position='fixed'; ta.style.opacity='0';
    document.body.appendChild(ta); ta.select(); document.execCommand('copy'); document.body.removeChild(ta); }catch(e){} }
  function doCopy(text){ if(!text) return; try{ if(navigator.clipboard&&navigator.clipboard.writeText){ navigator.clipboard.writeText(text).catch(function(){ fallbackCopy(text); }); } else { fallbackCopy(text); } }catch(e){ fallbackCopy(text); } }
  function insertIntoInput(el,text){ try{ var s=el.selectionStart,e=el.selectionEnd,v=el.value||''; el.value=v.slice(0,s)+text+v.slice(e);
    var pos=s+text.length; el.setSelectionRange(pos,pos); el.dispatchEvent(new Event('input',{bubbles:true})); el.dispatchEvent(new Event('change',{bubbles:true})); }catch(er){} }
  function doPaste(el){ try{ el.focus(); var apply=function(text){ if(text==null) return; if(isTextInput(el)) insertIntoInput(el,text); else { try{ document.execCommand('insertText',false,text); }catch(e){} } };
    if(navigator.clipboard&&navigator.clipboard.readText){ navigator.clipboard.readText().then(apply).catch(function(){ try{ document.execCommand('paste'); }catch(e){} }); } else { try{ document.execCommand('paste'); }catch(e){} } }catch(er){} }
  function doCut(el){ var text=selText(el); if(!text) return; doCopy(text); try{ if(isTextInput(el)) insertIntoInput(el,''); else document.execCommand('delete'); }catch(e){} }
  function doSelectAll(el){ try{ if(isTextInput(el)){ el.focus(); el.select(); }
    else if(el&&el.isContentEditable){ var r=document.createRange(); r.selectNodeContents(el); var sel=window.getSelection(); sel.removeAllRanges(); sel.addRange(r); }
    else if(window.getSelection){ var r2=document.createRange(); r2.selectNodeContents(el||document.body); var s2=window.getSelection(); s2.removeAllRanges(); s2.addRange(r2); } }catch(e){} }
  function buildMenu(){ var m=document.createElement('div'); m.id='rd-ctx-menu';
    m.style.cssText=['position:fixed','z-index:2147483646','min-width:170px','display:none','background:var(--color-card,#1e293b)','color:var(--color-text,#e2e8f0)','border:1px solid var(--color-border,rgba(148,163,184,.25))','border-radius:12px','box-shadow:0 14px 40px rgba(0,0,0,.35),0 2px 8px rgba(0,0,0,.2)','padding:6px','font-family:inherit','font-size:14px','user-select:none','direction:rtl'].join(';');
    document.body.appendChild(m); return m; }
  function addItem(label,icon,enabled,fn){ var it=document.createElement('div'); it.className='rd-ctx-item';
    it.style.cssText=['display:flex','align-items:center','gap:10px','padding:8px 12px','border-radius:8px','cursor:'+(enabled?'pointer':'default'),'opacity:'+(enabled?'1':'.4'),'white-space:nowrap','transition:background .12s'].join(';');
    it.innerHTML='<span style="width:18px;text-align:center;opacity:.85;">'+icon+'</span><span>'+label+'</span>';
    if(enabled){ it.addEventListener('mouseenter',function(){ it.style.background='rgba(37,99,235,.18)'; }); it.addEventListener('mouseleave',function(){ it.style.background='transparent'; });
      it.addEventListener('mousedown',function(ev){ ev.preventDefault(); }); it.addEventListener('click',function(){ hide(); try{ fn(); }catch(e){} }); }
    menu.appendChild(it); }
  function addSep(){ var s=document.createElement('div'); s.style.cssText='height:1px;margin:5px 8px;background:var(--color-border,rgba(148,163,184,.2));'; menu.appendChild(s); }
  function show(x,y){ menu.innerHTML=''; var ed=isEditable(target); var sel=savedSel;
    addItem('نسخ','📋',!!sel,function(){ doCopy(sel); }); addItem('قص','✂️',!!sel&&ed,function(){ doCut(target); }); addItem('لصق','📥',ed,function(){ doPaste(target); }); addSep(); addItem('تحديد الكل','⬛',true,function(){ doSelectAll(target); });
    menu.style.display='block'; menu.style.visibility='hidden'; var mw=menu.offsetWidth,mh=menu.offsetHeight,vw=window.innerWidth,vh=window.innerHeight;
    if(x+mw>vw-6) x=vw-mw-6; if(y+mh>vh-6) y=vh-mh-6; if(x<6) x=6; if(y<6) y=6; menu.style.left=x+'px'; menu.style.top=y+'px'; menu.style.visibility='visible'; }
  function hide(){ if(menu) menu.style.display='none'; }
  function onContext(e){ try{ target=e.target; savedSel=selText(target); e.preventDefault(); show(e.clientX,e.clientY); }catch(er){} }
  function init(){ try{ menu=buildMenu(); document.addEventListener('contextmenu',onContext,true);
    document.addEventListener('click',function(e){ if(menu&&(!e.target||e.target.closest('#rd-ctx-menu')==null)) hide(); },true);
    document.addEventListener('scroll',hide,true); window.addEventListener('resize',hide); document.addEventListener('keydown',function(e){ if(e.key==='Escape') hide(); }); }catch(er){} }
  if(document.readyState==='loading'){ document.addEventListener('DOMContentLoaded',init); } else { init(); }
})();
