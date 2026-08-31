(function () {
  'use strict';
  function callApi(p) { return window.api ? window.api(p) : Promise.reject(); }
  var KEY = 'np_seen_ts';
  var lastSeen = null, primed = false, audioCtx = null, unread = 0;
  function seenTs(){ try { return localStorage.getItem(KEY) || ''; } catch(e){ return ''; } }
  function setSeen(ts){ try { if(ts) localStorage.setItem(KEY, ts); } catch(e){} }
  function ensureCtx(){ try { audioCtx = audioCtx || new (window.AudioContext||window.webkitAudioContext)(); if(audioCtx.state==='suspended') audioCtx.resume(); } catch(e){} return audioCtx; }
  function tone(f,st,dur,vol){ var c=ensureCtx(); if(!c) return; var o=c.createOscillator(),g=c.createGain(); o.type='sine'; o.frequency.value=f; o.connect(g); g.connect(c.destination); var t0=c.currentTime+st; g.gain.setValueAtTime(0.0001,t0); g.gain.exponentialRampToValueAtTime(vol,t0+0.02); g.gain.exponentialRampToValueAtTime(0.0001,t0+dur); o.start(t0); o.stop(t0+dur+0.02); }
  function chime(){ tone(880,0,0.38,0.25); tone(1174,0.12,0.42,0.22); }
  function badge(n){ var btn=document.getElementById('topbar-notifications'); if(!btn) return; btn.style.position='relative'; var b=document.getElementById('np-badge'); if(!b){ b=document.createElement('span'); b.id='np-badge'; b.style.cssText='position:absolute;top:-3px;inset-inline-end:-3px;min-width:17px;height:17px;padding:0 4px;border-radius:999px;background:#ef4444;color:#fff;font-size:10px;font-weight:800;display:none;align-items:center;justify-content:center;box-shadow:0 0 0 2px var(--color-bg,#0b1220);z-index:5'; btn.appendChild(b); } if(n>0){ b.textContent=n>99?'99+':String(n); b.style.display='flex'; } else b.style.display='none'; }
  // ⚠️ نفس عطل الوقت العاري: السيرفر بيكتب وقت من غير علامة
  // منطقة، و`new Date()` بتقراه محلي. «الآن» كانت بتطلع «منذ
  // ٤ ساعات» لأي حد بره توقيت السيرفر.
  function _t(iso){ return (window.toDubai ? window.toDubai(iso) : new Date(iso)).getTime(); }
  function timeAgo(iso){ try{ var s=Math.floor((Date.now()-_t(iso))/1000); if(s<60) return 'الآن'; var m=Math.floor(s/60); if(m<60) return 'منذ '+m+' دقيقة'; var h=Math.floor(m/60); if(h<24) return 'منذ '+h+' ساعة'; return 'منذ '+Math.floor(h/24)+' يوم'; }catch(e){ return ''; } }
  function esc(s){ return String(s==null?'':s).replace(/[<>&"]/g,function(c){return {'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;'}[c];}); }
  // ══════════════════════════════════════════════════════════
  //  الإشعار ده بيفتح إيه؟
  // ══════════════════════════════════════════════════════════
  //
  // ⚠️ الخريطة القديمة كانت بتدوّر على كلمة `lead` جوّه اسم النوع.
  // يعني `lead_assigned` كانت بتشتغل، لكن `status_changed` —
  // وهي **تعديل حالة ليد**، ٢٦٨ إشعار — مافيهاش كلمة lead،
  // فكانت بترجّع null والدوسة **مابتعملش أي حاجة**. ولا خطأ ولا
  // أي رد فعل: الشاشة ساكتة والمستخدم فاكر إن الزرار باظ.
  //
  // بقت خريطة صريحة بالأسماء الفعلية اللي في `activity_feed`،
  // والبحث بالكلمة اتساب كشبكة أمان للأنواع الجديدة.
  var NP_VIEWS = {
    lead_assigned:     'leads',
    status_changed:    'leads',
    auto_distribute:   'leads',
    watchdog_alert:    'leads',
    watchdog_reclaim:  'leads',
    watchdog_inactive: 'staff-report',
    target_escalation: 'kpi',
    employee_action:   'feed',
    call_made:         'feed',
    whatsapp_sent:     'whatsapp',
    profile_reminder:  'my-account',
    quest_assigned:    'dashboard',
    level_up:          'dashboard',
    skill_unlocked:    'dashboard',
    item_purchased:    'dashboard',
    checkout_reminder: 'attendance',
    offer:             'offers',
    weekly_performance_ready: 'weekly-report',
    document_download_request: 'workflow',
    document_download_response: 'workflow'
  };
  function npView(type){
    type = type || '';
    if (NP_VIEWS[type]) return NP_VIEWS[type];
    if (type.indexOf('lead') !== -1) return 'leads';
    if (type.indexOf('partnership') !== -1) return 'partnerships';
    if (type.indexOf('deal') !== -1 || type.indexOf('transaction') !== -1) return 'transactions';
    if (type.indexOf('attendance') !== -1) return 'attendance';
    if (type.indexOf('quest') !== -1) return 'dashboard';
    return null;
  }
  // الإشعار بيحمل `lead_id` في الـmetadata — يبقى نفتح **الليد نفسه**
  // مش قايمة الليدز وسيبه يدوّر. ده اللي المستخدم متوقّعه لما يدوس.
  function npLeadId(ev){
    var m = ev && ev.metadata;
    if (typeof m === 'string') { try { m = JSON.parse(m); } catch (e) { m = null; } }
    return (m && m.lead_id) || '';
  }
  function npOpenable(ev){ return !!(npLeadId(ev) || npView(ev.event_type)); }
  function ensurePanel(){
    var p=document.getElementById('np-panel'); if(p) return p;
    p=document.createElement('div'); p.id='np-panel';
    p.style.cssText='position:fixed;z-index:99999;width:340px;max-height:62vh;display:none;flex-direction:column;background:var(--color-card,#0f172a);border:1px solid var(--color-divider,#334155);border-radius:14px;box-shadow:0 18px 50px rgba(0,0,0,.45);font-family:inherit;overflow:hidden';
    p.innerHTML='<div style="padding:12px 14px;font-weight:800;font-size:14px;border-bottom:1px solid var(--color-divider,#334155);display:flex;justify-content:space-between;align-items:center;color:var(--color-text,#e2e8f0)"><span>🔔 الإشعارات</span><span id="np-clear" style="font-size:12px;color:var(--color-primary,#3b82f6);cursor:pointer;font-weight:700">تحديد الكل كمقروء</span></div><div id="np-list" style="overflow-y:auto;padding:6px"></div>';
    if (!document.getElementById('np-style')) {
      var st = document.createElement('style'); st.id = 'np-style';
      st.textContent = '.np-item:hover{background:rgba(148,163,184,.12)}';
      document.head.appendChild(st);
    }
    document.body.appendChild(p);
    p.querySelector('#np-clear').addEventListener('click', function(){ unread=0; badge(0); setSeen(lastSeen||new Date().toISOString()); });
    p.querySelector('#np-list').addEventListener('click', function (e) {
      var it = e.target.closest('[data-np-type]');
      if (!it) return;
      var leadId = it.getAttribute('data-np-lead') || '';
      var v = npView(it.getAttribute('data-np-type'));
      closePanel();
      // الليد المحدّد له الأولوية على الشاشة العامة
      if (leadId && window.openLeadDetail) { try { openLeadDetail(leadId); return; } catch (_) {} }
      if (v && window.navigate) { try { navigate(v); } catch (_) {} }
    });
    return p;
  }
  function renderList(events){
    var l=document.getElementById('np-list'); if(!l) return;
    if(!events.length){ l.innerHTML='<div style="padding:28px 10px;text-align:center;color:var(--color-text-muted,#94a3b8);font-size:13px">لا توجد إشعارات</div>'; return; }
    l.innerHTML=events.map(function(ev){
      // ⚠️ كان فيه `onmouseover`/`onmouseout` هنا — والصفحة دي تحت
      // CSP صارمة، يعني المتصفح بيتجاهلهم في صمت. الهوفر بقى CSS.
      var open = npOpenable(ev);
      var lid = npLeadId(ev);
      return '<div class="np-item" data-np-type="' + esc(ev.event_type) +
        '" data-np-lead="' + esc(lid) + '" style="cursor:' + (open ? 'pointer' : 'default') +
        ';padding:10px 11px;border-radius:10px;display:flex;gap:10px;align-items:flex-start">' +
        '<div style="font-size:18px;flex:none">'+(ev.icon||'📌')+'</div>'+
        '<div style="flex:1;min-width:0"><div style="font-size:13px;font-weight:700;color:var(--color-text,#e2e8f0);line-height:1.45">'+esc(ev.title)+'</div>'+
        (ev.message?'<div style="font-size:12px;color:var(--color-text-muted,#94a3b8);margin-top:2px">'+esc(ev.message)+'</div>':'')+
        '<div style="font-size:11px;color:var(--color-text-muted,#94a3b8);margin-top:3px;opacity:.85">'+timeAgo(ev.created_at)+(open?' · اضغط للفتح ↗':'')+'</div></div></div>';
    }).join('');
  }
  function positionPanel(){ var btn=document.getElementById('topbar-notifications'),p=document.getElementById('np-panel'); if(!btn||!p) return; var r=btn.getBoundingClientRect(); p.style.top=(r.bottom+8)+'px'; p.style.left=Math.max(8,Math.min(window.innerWidth-348,r.left-340+r.width))+'px'; }
  function openPanel(){ var p=ensurePanel(); positionPanel(); p.style.display='flex'; callApi('/api/my/notifications?limit=30').then(function(res){ renderList((res||{}).events||[]); }).catch(function(){ renderList([]); }); unread=0; badge(0); setSeen(lastSeen||new Date().toISOString()); }
  function closePanel(){ var p=document.getElementById('np-panel'); if(p) p.style.display='none'; }
  function togglePanel(){ var p=document.getElementById('np-panel'); if(p && p.style.display==='flex') closePanel(); else openPanel(); }
  function showOne(ev,sound){ var msg=(ev.icon?ev.icon+' ':'')+(ev.title||'إشعار جديد'); if(window.toast) try{ window.toast(msg,'info'); }catch(e){} if(sound) chime(); }
  function poll(){
    var firstNoBaseline=(!primed && !seenTs());
    var baseSince=primed?lastSeen:seenTs();
    var url=firstNoBaseline?'/api/my/notifications?limit=1':('/api/my/notifications?limit=30'+(baseSince?('&since='+encodeURIComponent(baseSince)):''));
    callApi(url).then(function(res){ var d=res||{},events=d.events||[]; if(!primed){ if(firstNoBaseline){ setSeen(d.server_time); } else if(events.length){ unread=events.length; badge(unread); showOne(events[0],true); } primed=true; } else if(events.length){ events.slice().reverse().forEach(function(ev){ showOne(ev,true); }); unread+=events.length; badge(unread); } lastSeen=d.server_time||lastSeen; }).catch(function(){});
  }
  // ⚠️ كانت ٦٠ ثانية ووقف كامل لما التبويب يبقى مخفي — يعني تحويل
  // ليد لمندوب كان ممكن ياخد دقيقة كاملة عشان يسمع رنة، وأصلاً
  // مايسمعش خالص لو الشاشة في الخلفية. طلب صريح: الرنة لازم توصل
  // "أول بأول" لأي حد، أدمن أو أونر أو مندوب، من غير ما يستنى.
  //
  // ١٠ ثواني وهو شغّال بيبان قدام المستخدم، و٣٠ ثانية (مش وقف
  // كامل) وهو في الخلفية — عشان التبويب المفتوح ورا نافذة تانية
  // (مش مقفول) يفضل يزنّ من غير ما يستنى المستخدم يرجعله.
  var POLL_MS = 10000, POLL_MS_HIDDEN = 30000, pollTimer = null;
  function startPolling(ms){ stopPolling(); pollTimer = setInterval(poll, ms || POLL_MS); }
  function stopPolling(){ if(pollTimer){ clearInterval(pollTimer); pollTimer = null; } }
  function onVisibility(){
    if(document.hidden){ startPolling(POLL_MS_HIDDEN); }
    else { poll(); startPolling(POLL_MS); }   // لحظة الرجوع بنلحق الفايت فوراً
  }
  function init(){
    (function _startPoll(){ if(!window.accessToken){ setTimeout(_startPoll, 800); return; } poll(); startPolling(); })();
    document.addEventListener('visibilitychange', onVisibility);
    var btn=document.getElementById('topbar-notifications');
    if(btn) btn.addEventListener('click', function(e){ e.preventDefault(); e.stopPropagation(); ensureCtx(); togglePanel(); });
    document.addEventListener('click', function(e){ var p=document.getElementById('np-panel'); if(p && p.style.display==='flex' && !p.contains(e.target) && !(btn&&btn.contains(e.target))) closePanel(); });
    window.addEventListener('resize', function(){ var p=document.getElementById('np-panel'); if(p && p.style.display==='flex') positionPanel(); });
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',init); else init();
})();
