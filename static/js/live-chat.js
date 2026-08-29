/* شات مباشر بين كل الموظفين — نص + فويس نوت. مفيش أرشيف: أي رسالة
 * بتتمسح تلقائيًا بعد ٢٤ ساعة من السيرفر (شوف /api/chat/purge في
 * app.py)، والملف ده مايحطش أي كاش محلي دائم برضه (sessionStorage
 * بس لحالة الشاشة المفتوحة، مش للرسائل نفسها).
 *
 * مبني بالكامل هنا وقت التشغيل (مش جوّه admin.html) عشان مانلمسش
 * قايمة data-h-click الثابتة — كل عناصره بتتربط بـaddEventListener
 * مباشرة، وده مسموح تحت الـCSP الصارم (الممنوع بس onclick="" في
 * الـHTML الخام).
 */
(function () {
  'use strict';
  if (window._liveChatInit) return;
  window._liveChatInit = true;

  let panelOpen = false;
  let activePeer = null;
  let pollTimer = null;
  let convPollTimer = null;
  let mediaRecorder = null;
  let recordedChunks = [];
  let recordStart = 0;

  function esc(s) { const d = document.createElement('div'); d.textContent = s == null ? '' : String(s); return d.innerHTML; }
  function fmtTime(iso) {
    try { return new Date(iso).toLocaleTimeString('ar', { hour: '2-digit', minute: '2-digit' }); } catch (e) { return ''; }
  }

  function injectButton() {
    const host = document.getElementById('topbar-notifications');
    if (!host || document.getElementById('livechat-btn')) return;
    const btn = document.createElement('button');
    btn.id = 'livechat-btn';
    btn.className = 'btn btn-icon btn-ghost btn-sm';
    btn.title = 'شات الفريق';
    btn.style.position = 'relative';
    btn.innerHTML = '<i class="ti ti-message-circle" style="font-size:17px;"></i>' +
      '<span id="livechat-badge" class="hidden" style="position:absolute;top:6px;inset-inline-end:6px;width:8px;height:8px;background:var(--color-primary,#2563EB);border-radius:50%;box-shadow:0 0 0 2px var(--color-surface);"></span>';
    btn.addEventListener('click', togglePanel);
    host.parentNode.insertBefore(btn, host);
  }

  function injectPanel() {
    if (document.getElementById('livechat-panel')) return;

    // ⚠️ درج (drawer) ملاصق للحافة اليمين بطول الشاشة كاملة تحت
    // التوب بار — مش صندوق عايم في نص الشاشة. `inset-inline-start:0`
    // في RTL = يمين. الخلفية (`livechat-backdrop`) بتقفل الشات لو
    // ضغط برّاه، زي أي درج/مودال في النظام.
    const backdrop = document.createElement('div');
    backdrop.id = 'livechat-backdrop';
    backdrop.style.cssText = 'position:fixed;inset:0;z-index:2147481999;background:rgba(0,0,0,.35);';
    backdrop.style.display = 'none';
    backdrop.addEventListener('click', closePanel);
    document.body.appendChild(backdrop);

    const p = document.createElement('div');
    p.id = 'livechat-panel';
    // ⚠️ مفيش كلاس `hidden` هنا ولا `display` جوّه الـcssText. الاتنين
    // مع بعض كانوا بيبوظوا زرار القفل: `display:flex` inline بيغلب
    // أي `.hidden{display:none}` جاي من كلاس — الـspecificity بتاعت
    // الـstyle attribute أعلى من أي selector كلاس. زرار الإغلاق كان
    // بيضيف الكلاس فعلاً، بس المتصفح كان بيتجاهله. التحكم في الظهور
    // بقى مباشر عن طريق `p.style.display` في open/closePanel بس.
    p.style.cssText = 'position:fixed;z-index:2147482000;inset-block:64px 0;inset-inline-start:0;width:380px;max-width:88vw;background:var(--color-surface,#0f172a);border-inline-end:1px solid var(--color-divider,#1e293b);box-shadow:-8px 0 30px rgba(0,0,0,.4);flex-direction:column;overflow:hidden;';
    p.style.display = 'none';
    p.innerHTML = `
      <div style="display:flex;align-items:center;justify-content:space-between;padding:14px 16px;border-bottom:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <i class="ti ti-message-circle" style="font-size:18px;color:var(--color-primary,#2563EB);"></i>
          <div style="font-weight:800;font-size:15px;" id="lc-title">شات الفريق</div>
        </div>
        <button id="lc-close" class="btn btn-icon btn-ghost btn-sm" title="قفل"><i class="ti ti-x"></i></button>
      </div>
      <div id="lc-list" style="flex:1;overflow-y:auto;padding:8px;"></div>
      <div id="lc-conv" class="hidden" style="flex:1;display:flex;flex-direction:column;overflow:hidden;min-height:0;">
        <div style="display:flex;align-items:center;gap:10px;padding:10px 14px;border-bottom:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
          <button id="lc-back" class="btn btn-icon btn-ghost btn-sm"><i class="ti ti-arrow-right"></i></button>
          <div id="lc-conv-avatar" style="flex-shrink:0;display:flex;"></div>
          <div style="min-width:0;">
            <div id="lc-conv-name" style="font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"></div>
            <div id="lc-conv-role" style="font-size:10.5px;color:var(--color-text-muted,#94a3b8);"></div>
          </div>
        </div>
        <div id="lc-messages" style="flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:8px;min-height:0;"></div>
        <div id="lc-mic-hint" class="hidden" style="padding:8px 14px;font-size:11px;color:var(--color-warning,#f59e0b);background:rgba(245,158,11,.1);border-top:1px solid rgba(245,158,11,.25);flex-shrink:0;"></div>
        <div style="display:flex;align-items:center;gap:6px;padding:10px 12px;border-top:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
          <button id="lc-record" class="btn btn-icon btn-ghost btn-sm" title="رسالة صوتية"><i class="ti ti-microphone"></i></button>
          <input id="lc-input" type="text" placeholder="اكتب رسالة…" style="flex:1;padding:9px 12px;border-radius:10px;background:var(--color-bg,#0b1220);border:1px solid var(--color-divider,#1e293b);color:var(--color-text,#e2e8f0);font-size:13px;"/>
          <button id="lc-send" class="btn btn-primary btn-sm" title="بعت"><i class="ti ti-send"></i></button>
        </div>
        <div id="lc-recording-bar" class="hidden" style="display:flex;align-items:center;gap:8px;padding:10px 14px;background:rgba(239,68,68,.12);border-top:1px solid rgba(239,68,68,.3);flex-shrink:0;">
          <span style="width:8px;height:8px;border-radius:50%;background:#ef4444;animation:lc-pulse 1s infinite;flex-shrink:0;"></span>
          <span id="lc-rec-time" style="font-size:12px;color:#ef4444;font-weight:700;">0:00</span>
          <span style="flex:1;font-size:11px;color:var(--color-text-muted,#94a3b8);">جاري التسجيل… دوس تاني للإيقاف والإرسال</span>
          <button id="lc-cancel-rec" class="btn btn-icon btn-ghost btn-sm" title="إلغاء"><i class="ti ti-x"></i></button>
        </div>
      </div>
      <style>@keyframes lc-pulse{0%,100%{opacity:1}50%{opacity:.3}}</style>`;
    document.body.appendChild(p);

    document.getElementById('lc-close').addEventListener('click', closePanel);
    document.getElementById('lc-back').addEventListener('click', backToList);
    document.getElementById('lc-send').addEventListener('click', sendText);
    document.getElementById('lc-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') sendText(); });
    document.getElementById('lc-record').addEventListener('click', toggleRecord);
    document.getElementById('lc-cancel-rec').addEventListener('click', cancelRecord);
  }

  function togglePanel() { panelOpen ? closePanel() : openPanel(); }
  window.toggleLiveChatPanel = togglePanel;
  function openPanel() {
    injectPanel();
    document.getElementById('livechat-panel').style.display = 'flex';
    const bd = document.getElementById('livechat-backdrop'); if (bd) bd.style.display = 'block';
    panelOpen = true;
    loadConversations();
    convPollTimer = setInterval(loadConversations, 10000);
  }
  function closePanel() {
    const p = document.getElementById('livechat-panel');
    if (p) p.style.display = 'none';
    const bd = document.getElementById('livechat-backdrop'); if (bd) bd.style.display = 'none';
    panelOpen = false;
    clearInterval(pollTimer); clearInterval(convPollTimer);
    if (mediaRecorder && mediaRecorder.state === 'recording') mediaRecorder.stop();
  }
  function backToList() {
    document.getElementById('lc-conv').classList.add('hidden');
    document.getElementById('lc-list').classList.remove('hidden');
    document.getElementById('lc-title').textContent = 'شات الفريق';
    clearInterval(pollTimer);
    activePeer = null;
  }

  const roleLabels = { admin: 'أدمن', owner: 'أونر', manager: 'مدير', sales_agent: 'مبيعات', telesales: 'تيلي سيلز', accountant: 'محاسب' };

  // صورة الموظف الحقيقية لو رافع واحدة (`avatar_url`)، وإلا أول حرف
  // من اسمه على لون حسابه. الاتنين بنفس المقاس بالظبط عشان القايمة
  // ماتترجّعش لما بعض الناس يبقى عندهم صور والباقي لأ.
  function avatarHtml(person, size) {
    const s = size || 40;
    const base = `width:${s}px;height:${s}px;border-radius:50%;flex-shrink:0;object-fit:cover;`;
    if (person && person.avatar_url) {
      return `<img src="${esc(person.avatar_url)}" alt="${esc(person.full_name || '')}" style="${base}display:block;"/>`;
    }
    const letter = esc(((person && person.full_name) || '?').charAt(0).toUpperCase());
    return `<div style="${base}display:flex;align-items:center;justify-content:center;color:#fff;font-weight:800;font-size:${Math.round(s * 0.38)}px;background:${(person && person.avatar_color) || '#2563EB'};">${letter}</div>`;
  }

  async function loadConversations() {
    try {
      const r = await api('/api/chat/conversations');
      const list = document.getElementById('lc-list');
      if (!list) return;
      const convs = r.conversations || [];
      const anyUnread = convs.some(c => c.last_message);
      const badge = document.getElementById('livechat-badge');
      if (badge) badge.classList.toggle('hidden', !anyUnread);
      list.innerHTML = convs.length ? convs.map(c => `
        <div class="lc-item" data-id="${esc(c.id)}" style="display:flex;align-items:center;gap:12px;padding:11px 12px;border-radius:12px;cursor:pointer;transition:background .12s;">
          ${avatarHtml(c, 40)}
          <div style="flex:1;min-width:0;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:2px;">
              <span style="font-weight:700;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(c.full_name || '—')}</span>
              <span style="font-size:10px;color:var(--color-text-muted,#94a3b8);background:var(--color-bg,#0b1220);padding:2px 7px;border-radius:20px;flex-shrink:0;">${roleLabels[c.role] || c.role || ''}</span>
            </div>
            <div style="font-size:11.5px;color:${c.last_message ? 'var(--color-text-muted,#94a3b8)' : 'var(--color-text-dim,#64748b)'};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${c.last_message ? esc(c.last_message) : 'ابدأ محادثة'}</div>
          </div>
        </div>`).join('') : '<div style="text-align:center;padding:28px 20px;color:var(--color-text-muted,#94a3b8);font-size:12.5px;">مفيش موظفين تانيين</div>';
      list.querySelectorAll('.lc-item').forEach(el => {
        el.addEventListener('mouseover', () => { el.style.background = 'var(--color-primary-soft, rgba(37,99,235,.08))'; });
        el.addEventListener('mouseout', () => { el.style.background = ''; });
        el.addEventListener('click', () => openConversation(el.getAttribute('data-id'), convs.find(c => c.id === el.getAttribute('data-id'))));
      });
    } catch (e) { /* التحديث الدوري ما يكسرش الشاشة */ }
  }

  function openConversation(peerId, peerObj) {
    activePeer = peerId;
    document.getElementById('lc-list').classList.add('hidden');
    document.getElementById('lc-conv').classList.remove('hidden');
    const name = (peerObj && peerObj.full_name) || '—';
    document.getElementById('lc-title').textContent = 'شات الفريق';
    document.getElementById('lc-conv-name').textContent = name;
    const av = document.getElementById('lc-conv-avatar');
    if (av) av.innerHTML = avatarHtml(peerObj, 34);
    const rl = document.getElementById('lc-conv-role');
    if (rl) rl.textContent = (peerObj && (roleLabels[peerObj.role] || peerObj.role)) || '';
    const hint = document.getElementById('lc-mic-hint');
    if (hint) hint.classList.add('hidden');
    loadMessages(true);
    clearInterval(pollTimer);
    pollTimer = setInterval(() => loadMessages(false), 3000);
  }

  async function loadMessages(scrollBottom) {
    if (!activePeer) return;
    try {
      const r = await api('/api/chat/messages/' + activePeer);
      const wrap = document.getElementById('lc-messages');
      if (!wrap) return;
      const me = (typeof currentUser !== 'undefined' && currentUser && (currentUser.employee || currentUser).id) || null;
      wrap.innerHTML = (r.messages || []).map(m => {
        const mine = m.sender_id === me;
        // فقاعة بذيل مدبّب ناحية صاحبها — نفس عُرف أي تطبيق شات،
        // بيخلّي «مين قال إيه» واضح من غير ما تقرا.
        const bubbleStyle = mine
          ? 'align-self:flex-end;background:var(--color-primary,#2563EB);color:#fff;border-radius:14px 14px 4px 14px;'
          : 'align-self:flex-start;background:var(--color-bg,#0b1220);border:1px solid var(--color-divider,#1e293b);color:var(--color-text,#e2e8f0);border-radius:14px 14px 14px 4px;';
        const body = m.voice_url
          ? `<audio controls src="${esc(m.voice_url)}" style="max-width:230px;height:34px;display:block;"></audio>`
          : `<div style="font-size:13.5px;line-height:1.5;white-space:pre-wrap;word-break:break-word;">${esc(m.content || '')}</div>`;
        return `<div style="max-width:82%;padding:9px 12px;box-shadow:0 1px 2px rgba(0,0,0,.15);${bubbleStyle}">
          ${body}<div style="font-size:9.5px;opacity:.65;margin-top:4px;text-align:${mine ? 'left' : 'right'};">${fmtTime(m.created_at)}</div>
        </div>`;
      }).join('') || '<div style="text-align:center;color:var(--color-text-muted,#94a3b8);font-size:12.5px;padding:28px 20px;">لسه مفيش رسايل — ابدأ إنت</div>';
      if (scrollBottom) wrap.scrollTop = wrap.scrollHeight;
    } catch (e) { /* بولينج، ما نعملش توست لكل فشلة */ }
  }

  async function sendText() {
    const input = document.getElementById('lc-input');
    const text = (input.value || '').trim();
    if (!text || !activePeer) return;
    input.value = '';
    try {
      await api('/api/chat/messages', { method: 'POST', body: { receiver_id: activePeer, content: text } });
      loadMessages(true);
    } catch (e) { toast(e.message || 'فشل الإرسال', 'error'); }
  }

  async function toggleRecord() {
    if (mediaRecorder && mediaRecorder.state === 'recording') { mediaRecorder.stop(); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      recordedChunks = [];
      mediaRecorder = new MediaRecorder(stream);
      mediaRecorder.ondataavailable = (e) => { if (e.data.size > 0) recordedChunks.push(e.data); };
      mediaRecorder.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        document.getElementById('lc-recording-bar').classList.add('hidden');
        clearInterval(window._lcRecTimer);
        const cancelled = mediaRecorder._cancelled;
        mediaRecorder = null;
        if (cancelled || !recordedChunks.length) return;
        const blob = new Blob(recordedChunks, { type: 'audio/webm' });
        const durationSec = Math.round((Date.now() - recordStart) / 1000);
        await sendVoice(blob, durationSec);
      };
      mediaRecorder.start();
      recordStart = Date.now();
      document.getElementById('lc-recording-bar').classList.remove('hidden');
      window._lcRecTimer = setInterval(() => {
        const s = Math.floor((Date.now() - recordStart) / 1000);
        const el = document.getElementById('lc-rec-time');
        if (el) el.textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
      }, 500);
    } catch (e) {
      // ⚠️ رسالة عامة زي "محتاج إذن الميكروفون" مش كفاية — المشكلة
      // الأشهر إن المتصفح كان سجّل "ممنوع" لما هيدر السيرفر كان
      // قافل المايك من الأصل (قبل إصلاح Permissions-Policy)، ودلوقتي
      // بيرفض من غير ما يسأل تاني خالص. الحل الوحيد وقتها إعادة ضبط
      // صلاحية الموقع يدويًا، مش مجرد "اسمح" تاني.
      const hint = document.getElementById('lc-mic-hint');
      let msg;
      if (e.name === 'NotAllowedError' || e.name === 'SecurityError') {
        msg = '🔒 المايك مرفوض لهذا الموقع. دوس على أيقونة القفل 🔒 جنب رابط الموقع فوق ← الميكروفون ← اسمح، وبعدين حدّث الصفحة.';
      } else if (e.name === 'NotFoundError') {
        msg = '🎙️ مفيش ميكروفون متوصّل بالجهاز.';
      } else {
        msg = '⚠️ تعذّر فتح الميكروفون: ' + (e.message || e.name || 'خطأ غير معروف');
      }
      if (hint) { hint.textContent = msg; hint.classList.remove('hidden'); }
      toast(msg, 'error');
      console.warn('live-chat mic error:', e);
    }
  }
  function cancelRecord() {
    if (mediaRecorder && mediaRecorder.state === 'recording') { mediaRecorder._cancelled = true; mediaRecorder.stop(); }
  }
  async function sendVoice(blob, durationSec) {
    if (!activePeer) return;
    try {
      const fd = new FormData();
      fd.append('file', blob, 'voice.webm');
      fd.append('receiver_id', activePeer);
      fd.append('duration_sec', String(durationSec));
      const r = await fetch('/api/chat/voice', {
        method: 'POST',
        headers: { Authorization: 'Bearer ' + accessToken, 'X-Device-Id': (typeof DEVICE_ID !== 'undefined' ? DEVICE_ID : '') },
        body: fd,
      });
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.message || 'فشل إرسال الرسالة الصوتية'); }
      loadMessages(true);
    } catch (e) { toast(e.message || 'فشل إرسال الرسالة الصوتية', 'error'); }
  }

  function boot() {
    if (!document.getElementById('topbar-notifications')) { setTimeout(boot, 500); return; }
    injectButton();
    const navBtn = document.getElementById('livechat-nav-btn');
    if (navBtn && !navBtn._lcBound) { navBtn._lcBound = true; navBtn.addEventListener('click', openPanel); }
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
