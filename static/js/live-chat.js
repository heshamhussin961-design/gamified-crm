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
  let audioCtx = null;
  let analyser = null;
  let waveRAF = null;
  let replyingTo = null;      // { id, preview } — الرسالة اللي بنرد عليها
  let searchQuery = '';
  let typingSentAt = 0;       // آخر مرة بعتنا نبضة «بيكتب» — مايتبعتش أكتر من مرة كل ثانيتين
  let lastMsgs = [];          // آخر دفعة رسائل اتحمّلت — مرجع للردود والبحث من غير جولة تانية للسيرفر
  const lastNotifiedAt = {};  // peerId → آخر last_at اتعمله إشعار، عشان مانكررش نفس الرسالة
  let notifySeeded = false;   // أول نبضة بعد فتح الصفحة بتسجّل الموجود من غير إشعار — وإلا كل محادثة قديمة هتزن مرة واحدة
  let soundMuted = false;
  try { soundMuted = localStorage.getItem('lc_sound_muted') === '1'; } catch (e) {}
  // src → { url } أو { p } وهو لسه بيحمّل. بيعيش أطول من أي
  // مشغّل، فإعادة الرسم مابتسحبش الملف من تحت التشغيل.
  const VOICE_CACHE = new Map();

  function esc(s) { const d = document.createElement('div'); d.textContent = s == null ? '' : String(s); return d.innerHTML; }
  // الشات بيتبني وقت التشغيل، ومحرّك الترجمة بيمشي على الـDOM بعد
  // الحقن — بس السمات (title) على عناصر بتتولد وتتشال بسرعة ممكن
  // تفوته. `__t` بيترجم وقت البناء، فالنتيجة أكيدة.
  function t(s) { return (window.__t ? window.__t(s) : s); }
  function fmtTime(iso) {
    // ⚠️ اللغة مش مثبّتة على 'ar' — الساعة كانت بتطلع «٠٢:٣٧ م»
    // جوّه واجهة إنجليزي بالكامل.
    const loc = (window.getLang && window.getLang() === 'en') ? 'en-GB' : 'ar';
    try { return new Date(iso).toLocaleTimeString(loc, { hour: '2-digit', minute: '2-digit' }); } catch (e) { return ''; }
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
        <div style="display:flex;align-items:center;gap:2px;">
          <button id="lc-mute" title="كتم صوت التنبيهات" style="width:28px;height:28px;border-radius:50%;border:none;background:transparent;color:var(--color-text-muted,#94a3b8);cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0;">
            <svg id="lc-mute-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>
          </button>
          <button id="lc-close" class="btn btn-icon btn-ghost btn-sm" title="قفل"><i class="ti ti-x"></i></button>
        </div>
      </div>
      <div id="lc-list" style="flex:1;overflow-y:auto;padding:8px;"></div>
      <div id="lc-conv" class="hidden" style="flex:1;display:flex;flex-direction:column;overflow:hidden;min-height:0;">
        <div style="display:flex;align-items:center;gap:10px;padding:10px 14px;border-bottom:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
          <button id="lc-back" class="btn btn-icon btn-ghost btn-sm"><i class="ti ti-arrow-right"></i></button>
          <div id="lc-conv-avatar" style="flex-shrink:0;display:flex;"></div>
          <div style="min-width:0;flex:1;">
            <div id="lc-conv-name" style="font-weight:700;font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"></div>
            <div id="lc-conv-role" style="font-size:10.5px;color:var(--color-text-muted,#94a3b8);"></div>
          </div>
          <button id="lc-search-toggle" title="بحث في الرسائل" style="width:32px;height:32px;border-radius:50%;border:none;background:transparent;color:var(--color-text-muted,#94a3b8);cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;padding:0;">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
          </button>
        </div>
        <div id="lc-search-row" class="hidden" style="display:none;align-items:center;gap:8px;padding:8px 14px;border-bottom:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
          <input id="lc-search-input" type="text" placeholder="بحث في الرسائل..." style="flex:1;min-width:0;padding:7px 12px;border-radius:16px;background:var(--color-bg,#0b1220);border:1px solid var(--color-divider,#1e293b);color:var(--color-text,#e2e8f0);font-size:12.5px;outline:none;"/>
          <span id="lc-search-count" style="font-size:10.5px;color:var(--color-text-muted,#94a3b8);white-space:nowrap;flex-shrink:0;"></span>
        </div>
        <div id="lc-messages" style="flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:8px;min-height:0;"></div>
        <div id="lc-mic-hint" class="hidden" style="padding:8px 14px;font-size:11px;color:var(--color-warning,#f59e0b);background:rgba(245,158,11,.1);border-top:1px solid rgba(245,158,11,.25);flex-shrink:0;"></div>

        <!-- شريط الرد — بيبان فوق شريط الكتابة لما تختار "رد" على
             رسالة، زي أي تطبيق شات. الاقتباس بيتشال لما ترسل أو
             تدوس × . -->
        <div id="lc-reply-bar" class="hidden" style="display:none;align-items:center;gap:8px;padding:8px 14px;border-top:1px solid var(--color-divider,#1e293b);background:var(--color-bg,#0b1220);flex-shrink:0;">
          <div style="flex:1;min-width:0;border-inline-start:3px solid var(--color-primary,#2563EB);padding-inline-start:8px;">
            <div style="font-size:10.5px;font-weight:700;color:var(--color-primary,#2563EB);">↩️ رد</div>
            <div id="lc-reply-text" style="font-size:12px;color:var(--color-text-muted,#94a3b8);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;"></div>
          </div>
          <button id="lc-reply-cancel" title="إلغاء الرد" style="width:24px;height:24px;border-radius:50%;border:none;background:transparent;color:var(--color-text-muted,#94a3b8);cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;padding:0;font-size:16px;line-height:1;">×</button>
        </div>

        <!-- شريط الكتابة: خانة النص أصغر، والزراير جنب بعض على
             اليسار بنفس المقاس عشان يبانوا زوج مرتّب مش زرارين
             مختلفين. الأيقونات SVG مرسومة هنا مباشرة — أيقونات
             Tabler بتيجي من خط خارجي، ولو الخط اتأخر أو اتحجب الزرار
             بيبان **فاضي** (وده اللي حصل: «علامة المايك والإرسال مش
             ظاهرة»). SVG مالوش الاعتماد ده. -->
        <div id="lc-compose" style="display:flex;align-items:center;gap:8px;padding:12px;border-top:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
          <input id="lc-file-input" type="file" class="hidden" style="display:none;"/>
          <button id="lc-attach" title="إرفاق ملف أو صورة" style="width:40px;height:40px;border-radius:50%;border:1px solid var(--color-divider,#1e293b);background:var(--color-bg,#0b1220);color:var(--color-text-muted,#94a3b8);cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;padding:0;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>
          </button>
          <input id="lc-input" type="text" placeholder="اكتب رسالة…" style="flex:1;min-width:0;padding:10px 16px;border-radius:22px;background:var(--color-bg,#0b1220);border:1px solid var(--color-divider,#1e293b);color:var(--color-text,#e2e8f0);font-size:13.5px;outline:none;"/>
          <div style="display:flex;align-items:center;gap:6px;flex-shrink:0;">
            <button id="lc-record" title="رسالة صوتية" style="width:40px;height:40px;border-radius:50%;border:1px solid var(--color-divider,#1e293b);background:var(--color-bg,#0b1220);color:var(--color-text-muted,#94a3b8);cursor:pointer;display:flex;align-items:center;justify-content:center;transition:all .15s;padding:0;">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="2" width="6" height="11" rx="3"/><path d="M5 10v1a7 7 0 0 0 14 0v-1"/><line x1="12" y1="18" x2="12" y2="22"/></svg>
            </button>
            <button id="lc-send" title="إرسال" style="width:40px;height:40px;border-radius:50%;border:none;background:var(--color-primary,#2563EB);color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;box-shadow:0 2px 10px rgba(37,99,235,.45);transition:transform .12s;padding:0;">
              <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="transform:scaleX(-1);"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
            </button>
          </div>
        </div>

        <!-- وضع التسجيل: بيحلّ محل شريط الكتابة زي واتساب، مش شريط
             أحمر تحذيري تحته. موجة صوت حيّة + وقت + سلة للإلغاء +
             زرار أزرق للإرسال. -->
        <div id="lc-recording-bar" style="display:none;align-items:center;gap:8px;padding:12px;border-top:1px solid var(--color-divider,#1e293b);flex-shrink:0;">
          <button id="lc-cancel-rec" title="إلغاء" style="width:40px;height:40px;border-radius:50%;border:1px solid rgba(239,68,68,.3);background:transparent;color:var(--color-danger,#ef4444);cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;padding:0;">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
          </button>
          <div style="flex:1;display:flex;align-items:center;gap:10px;padding:9px 14px;border-radius:22px;background:var(--color-bg,#0b1220);min-width:0;">
            <span style="width:9px;height:9px;border-radius:50%;background:#ef4444;animation:lc-pulse 1.2s infinite;flex-shrink:0;"></span>
            <span id="lc-rec-time" style="font-size:13px;font-weight:700;font-variant-numeric:tabular-nums;color:var(--color-text,#e2e8f0);flex-shrink:0;">0:00</span>
            <div id="lc-wave" style="flex:1;display:flex;align-items:center;gap:2px;height:22px;overflow:hidden;"></div>
          </div>
          <button id="lc-send-voice" title="إرسال" style="width:40px;height:40px;border-radius:50%;border:none;background:var(--color-primary,#2563EB);color:#fff;cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;box-shadow:0 2px 10px rgba(37,99,235,.45);padding:0;">
            <svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="transform:scaleX(-1);"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
          </button>
        </div>
      </div>
      <style>
        @keyframes lc-pulse{0%,100%{opacity:1}50%{opacity:.25}}
        #lc-record:hover{background:var(--color-primary-soft,rgba(37,99,235,.12))!important;color:var(--color-primary,#2563EB)!important;}
        #lc-send:active,#lc-send-voice:active{transform:scale(.92);}
        .lc-wave-bar{width:3px;border-radius:2px;background:var(--color-primary,#2563EB);opacity:.85;transition:height .08s linear;}
      </style>`;
    document.body.appendChild(p);

    document.getElementById('lc-close').addEventListener('click', closePanel);
    document.getElementById('lc-back').addEventListener('click', backToList);
    document.getElementById('lc-send').addEventListener('click', sendText);
    document.getElementById('lc-input').addEventListener('keydown', (e) => { if (e.key === 'Enter') sendText(); });
    document.getElementById('lc-input').addEventListener('input', pingTyping);
    document.getElementById('lc-record').addEventListener('click', toggleRecord);
    document.getElementById('lc-cancel-rec').addEventListener('click', cancelRecord);
    document.getElementById('lc-send-voice').addEventListener('click', () => {
      if (mediaRecorder && mediaRecorder.state === 'recording') mediaRecorder.stop();
    });
    document.getElementById('lc-reply-cancel').addEventListener('click', clearReplying);
    document.getElementById('lc-attach').addEventListener('click', () => {
      document.getElementById('lc-file-input').click();
    });
    document.getElementById('lc-file-input').addEventListener('change', (e) => {
      const file = e.target.files && e.target.files[0];
      e.target.value = '';
      if (file) sendFile(file);
    });
    document.getElementById('lc-search-toggle').addEventListener('click', toggleSearch);
    document.getElementById('lc-search-input').addEventListener('input', (e) => {
      searchQuery = e.target.value || '';
      applySearchFilter();
    });
    document.getElementById('lc-mute').addEventListener('click', toggleMute);
    updateMuteIcon();
  }

  const MUTE_ICON = '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/>';
  const MUTED_ICON = '<polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/>';
  function updateMuteIcon() {
    const icon = document.getElementById('lc-mute-icon');
    const btn = document.getElementById('lc-mute');
    if (icon) icon.innerHTML = soundMuted ? MUTED_ICON : MUTE_ICON;
    if (btn) btn.title = soundMuted ? t('شغّل صوت التنبيهات') : t('كتم صوت التنبيهات');
  }
  function toggleMute() {
    soundMuted = !soundMuted;
    try { localStorage.setItem('lc_sound_muted', soundMuted ? '1' : '0'); } catch (e) {}
    updateMuteIcon();
  }

  // ⚠️ نغمة قصيرة مولّدة بـWeb Audio — مش ملف صوت. أي ملف هيحتاج
  // مسار CSP وتحميل، والنغمة دي حرفين كود وبتشتغل فورًا من غير
  // طلب شبكة. سياق صوت منفصل عن بتاع تسجيل الفويس نوت (`audioCtx`
  // فوق) عشان ماتتلخبطش لو المستخدم بيسجّل ورسالة توصله في نفس اللحظة.
  let _pingCtx = null;
  function playPingSound() {
    if (soundMuted) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!_pingCtx || _pingCtx.state === 'closed') _pingCtx = new Ctx();
      const ctx = _pingCtx;
      const t0 = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(880, t0);
      osc.frequency.exponentialRampToValueAtTime(660, t0 + 0.12);
      gain.gain.setValueAtTime(0.0001, t0);
      gain.gain.exponentialRampToValueAtTime(0.22, t0 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t0 + 0.28);
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start(t0); osc.stop(t0 + 0.3);
    } catch (e) { /* الصوت تحسين، مش أساسي — فشله ما يوقفش الإشعار */ }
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
    // قفل الشات هو المكان الوحيد اللي بنفضّي فيه الكاش — إعادة الرسم
    // بتحصل كل ٣ ثواني، ولو لغينا الروابط هناك بنسحب الملف من تحت
    // مشغّل لسه بيحمّل.
    document.querySelectorAll('.lc-voice').forEach(o => { if (o._release) o._release(); });
    VOICE_CACHE.forEach(v => { if (v.url) { try { URL.revokeObjectURL(v.url); } catch (e) {} } });
    VOICE_CACHE.clear();
    clearReplying();
  }
  function backToList() {
    document.getElementById('lc-conv').classList.add('hidden');
    document.getElementById('lc-list').classList.remove('hidden');
    document.getElementById('lc-title').textContent = 'شات الفريق';
    clearInterval(pollTimer);
    activePeer = null;
    clearReplying();
    closeSearch();
  }

  function toggleSearch() {
    const row = document.getElementById('lc-search-row');
    if (!row) return;
    const opening = row.style.display === 'none' || !row.style.display;
    if (opening) {
      row.style.display = 'flex'; row.classList.remove('hidden');
      const inp = document.getElementById('lc-search-input');
      if (inp) inp.focus();
    } else {
      closeSearch();
    }
  }
  function closeSearch() {
    const row = document.getElementById('lc-search-row');
    if (row) { row.style.display = 'none'; row.classList.add('hidden'); }
    const inp = document.getElementById('lc-search-input');
    if (inp) inp.value = '';
    searchQuery = '';
    applySearchFilter();
  }
  // بيفلتر الفقاعات المرسومة خلاص بدل ما يطلب من السيرفر — الرسائل
  // كلها محمّلة أصلاً (٥٠٠ أقصى)، فمفيش داعي لجولة شبكة لكل حرف
  // بيتكتب في خانة البحث.
  function applySearchFilter() {
    const wrap = document.getElementById('lc-messages');
    if (!wrap) return;
    const q = searchQuery.trim().toLowerCase();
    let count = 0;
    wrap.querySelectorAll('.lc-msg').forEach(el => {
      const mid = el.getAttribute('data-mid');
      const msg = lastMsgs.find(m => m.id === mid);
      const raw = (msg && msg.content) || '';
      const textEl = el.querySelector('.lc-msg-text');
      if (!q) {
        el.style.display = '';
        if (textEl) textEl.textContent = raw;
        return;
      }
      const idx = raw.toLowerCase().indexOf(q);
      const match = idx !== -1;
      el.style.display = match ? '' : 'none';
      if (match) {
        count++;
        if (textEl) {
          textEl.innerHTML = esc(raw.slice(0, idx)) +
            '<mark style="background:#f59e0b;color:#1a1a1a;border-radius:2px;padding:0 1px;">' +
            esc(raw.slice(idx, idx + q.length)) + '</mark>' + esc(raw.slice(idx + q.length));
        }
      } else if (textEl) {
        textEl.textContent = raw;
      }
    });
    const cnt = document.getElementById('lc-search-count');
    if (cnt) cnt.textContent = q ? (count + ' ' + t('نتيجة')) : '';
  }

  function msgPreview(m) {
    if (!m) return t('رسالة محذوفة');
    if (m.content) return m.content.slice(0, 90);
    if (m.voice_url) return t('🎙️ رسالة صوتية');
    if (m.file_url) return '📎 ' + (m.file_name || t('ملف'));
    return '';
  }
  function setReplying(msgId) {
    const msg = lastMsgs.find(m => m.id === msgId);
    if (!msg) return;
    replyingTo = msg;
    const bar = document.getElementById('lc-reply-bar');
    const txt = document.getElementById('lc-reply-text');
    if (txt) txt.textContent = msgPreview(msg);
    if (bar) { bar.style.display = 'flex'; bar.classList.remove('hidden'); }
    const inp = document.getElementById('lc-input');
    if (inp) inp.focus();
  }
  function clearReplying() {
    replyingTo = null;
    const bar = document.getElementById('lc-reply-bar');
    if (bar) { bar.style.display = 'none'; bar.classList.add('hidden'); }
  }

  // نبضة «بيكتب دلوقتي» — مرة كل ثانيتين أقصى، مش مع كل حرف.
  function pingTyping() {
    if (!activePeer) return;
    const now = Date.now();
    if (now - typingSentAt < 2000) return;
    typingSentAt = now;
    api('/api/chat/typing', { method: 'POST', body: { receiver_id: activePeer } }).catch(() => {});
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

  // ⚠️ الفرق بين لابتوب وديسكتوب مش موجود في الـUser-Agent —
  // مستحيل نعرفه من غير تطبيق مخصّص. اللي نقدر نقوله بثقة: موبايل
  // ولا كمبيوتر، وأنهي نظام تشغيل.
  function deviceIcon(device) {
    if (!device) return '';
    return device.mobile ? '📱' : '💻';
  }
  // "أونلاين دلوقتي" أو "آخر ظهور: Xد/Xس" — نفس منطق شريط
  // "الموظفين أونلاين"، بس هنا لكل شخص في قايمة الشات.
  function presenceText(c) {
    if (c.is_online) return t('أونلاين الآن');
    if (c.minutes_ago == null) return t('غير متصل');
    const m = c.minutes_ago;
    const ago = m < 60 ? `${m}${t('د')}` : `${Math.floor(m / 60)}${t('س')}`;
    return t('آخر ظهور') + ': ' + ago;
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
          <div style="position:relative;flex-shrink:0;">
            ${avatarHtml(c, 40)}
            <span style="position:absolute;bottom:-1px;inset-inline-end:-1px;width:11px;height:11px;border-radius:50%;border:2px solid var(--color-surface,#0f172a);background:${c.is_online ? 'var(--color-success,#22c55e)' : 'var(--color-text-dim,#64748b)'};"></span>
          </div>
          <div style="flex:1;min-width:0;">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:2px;">
              <span title="${esc(c.full_name || '')}" style="font-weight:700;font-size:13.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;min-width:0;">${esc(c.full_name || '—')}</span>
              <span style="font-size:9.5px;color:var(--color-text-muted,#94a3b8);background:var(--color-bg,#0b1220);padding:2px 6px;border-radius:20px;flex-shrink:0;">${roleLabels[c.role] || c.role || ''}</span>
            </div>
            <div style="font-size:11.5px;color:${c.last_message ? 'var(--color-text-muted,#94a3b8)' : 'var(--color-text-dim,#64748b)'};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${c.last_message ? esc(c.last_message) : t('ابدأ محادثة')}</div>
            <div style="font-size:10px;color:${c.is_online ? 'var(--color-success,#22c55e)' : 'var(--color-text-dim,#64748b)'};margin-top:1px;">${deviceIcon(c.device)} ${esc(presenceText(c))}</div>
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
    if (rl) {
      const roleTxt = (peerObj && (roleLabels[peerObj.role] || peerObj.role)) || '';
      const presence = peerObj ? presenceText(peerObj) : '';
      const label = roleTxt && presence ? roleTxt + ' · ' + presence : (roleTxt || presence);
      rl.textContent = label;
      rl.dataset.roleLabel = label;   // مرجع نرجعله بعد ما يبان "بيكتب…"
    }
    const hint = document.getElementById('lc-mic-hint');
    if (hint) hint.classList.add('hidden');
    clearReplying();
    closeSearch();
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

      /* ══ ليه مابنرسمش على طول ══
         النبضة بتيجي كل ٣ ثواني وكانت بتمسح `innerHTML` وتبنيه من
         أول وجديد **في كل مرة**. يعني عنصر `<audio>` اللي شغّال
         بيتشال من الصفحة وهو بينطق — وده بالظبط «الفويس بيشتغل
         ثانيتين ويقف». مش عطل في الملف ولا في السيرفر: الملف بيتقدّم
         كامل (200 بالطول الكامل، و206 على Range).

         فحصين قبل أي رسم:
           ١. لو مفيش أي تغيير في اللستة، مانلمسش الـDOM أصلاً —
              ده كمان بيوقّف رعشة الفقاعات.
           ٢. ولو في رسالة صوتية شغّالة دلوقتي، نأجّل الرسم لحد ما
              تخلص. رسالة جديدة هتستنى نبضة أو اتنين — أهون بكتير
              من إن الصوت يتقطع في وشّه. */
      const msgs = r.messages || [];
      lastMsgs = msgs;
      const idMap = new Map(msgs.map(m => [m.id, m]));
      // مؤشر «بيكتب دلوقتي» — بيحل محل تسمية الدور مؤقتًا. الدور
      // الحقيقي متخزّن في data-role-label من openConversation.
      const roleEl = document.getElementById('lc-conv-role');
      if (roleEl) roleEl.textContent = r.peer_typing ? t('بيكتب الآن…') : (roleEl.dataset.roleLabel || '');
      const sig = msgs.map(m => m.id + ':' + (m.read_at ? 'r' : '') +
                                (m.delivered_at ? 'd' : '')).join(',') + '|typing:' + (r.peer_typing ? 1 : 0);
      // «مشغول» = بينطق **أو** لسه بيجيب الملف. التحميل لازم
      // يتحسب: الضغطة بتسبق الصوت بجزء من الثانية، ولو الرسم اتعاد
      // في الفتحة دي العنصر بيتشال قبل ما يبدأ.
      const busy = [...wrap.querySelectorAll('.lc-voice')]
        .some(o => o._busy || (o._audio && !o._audio.paused));
      if (busy) return;
      if (sig === wrap._lcSig && !scrollBottom) return;
      wrap._lcSig = sig;

      // حرّر مشغّلات الصوت القديمة قبل ما نمسح الماركب اللي شايلها
      wrap.querySelectorAll('.lc-voice').forEach(o => { if (o._release) o._release(); });
      wrap.innerHTML = msgs.map(m => {
        const mine = m.sender_id === me;
        // فقاعة بذيل مدبّب ناحية صاحبها — نفس عُرف أي تطبيق شات،
        // بيخلّي «مين قال إيه» واضح من غير ما تقرا.
        const bubbleStyle = mine
          ? 'align-self:flex-end;background:var(--color-primary,#2563EB);color:#fff;border-radius:14px 14px 4px 14px;'
          : 'align-self:flex-start;background:var(--color-bg,#0b1220);border:1px solid var(--color-divider,#1e293b);color:var(--color-text,#e2e8f0);border-radius:14px 14px 14px 4px;';
        const body = m.voice_url ? voicePlayerHtml(m, mine)
          : m.file_url ? fileBubbleHtml(m, mine)
          : `<div class="lc-msg-text" style="font-size:13.5px;line-height:1.5;white-space:pre-wrap;word-break:break-word;">${esc(m.content || '')}</div>`;
        // اقتباس الرد — لو الرسالة الأصلية اتمسحت أو خرجت من نافذة
        // الـ٥٠٠ رسالة المحمّلة، msgPreview بترجع "رسالة محذوفة"
        // بدل ما تفشل بصمت.
        const quoteHtml = m.reply_to_id
          ? `<div class="lc-quote" style="font-size:11.5px;opacity:.8;border-inline-start:2px solid ${mine ? 'rgba(255,255,255,.5)' : 'var(--color-primary,#2563EB)'};padding-inline-start:6px;margin-bottom:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:230px;">${esc(msgPreview(idMap.get(m.reply_to_id)))}</div>`
          : '';
        // ─── علامات الحالة — نفس واتساب بالظبط ───
        //   ✓        اتبعتت للسيرفر
        //   ✓✓ رمادي وصلت لجهاز المستلم (التطبيق مفتوح عنده)
        //   ✓✓ أزرق  فتح المحادثة وشافها
        // «اتقرت» بتتضمّن «وصلت» — فبنسأل عن read_at الأول.
        const ticks = mine ? (
          m.read_at
            ? '<span class="lc-tick" title="' + t('اتقرت') + '" style="margin-inline-start:5px;color:#53bdeb;letter-spacing:-4px;font-weight:700;">✓✓</span>'
            : (m.delivered_at
                ? '<span class="lc-tick" title="' + t('وصلت') + '" style="margin-inline-start:5px;opacity:.8;letter-spacing:-4px;font-weight:700;">✓✓</span>'
                : '<span class="lc-tick" title="' + t('اتبعتت') + '" style="margin-inline-start:5px;opacity:.65;font-weight:700;">✓</span>')
        ) : '';
        // الحذف لصاحب الرسالة بس — بيمسح المرفق من القرص كمان لو
        // فويس أو ملف. الرد متاح لأي رسالة، عشان كده على الجنب التاني.
        const delBtn = mine
          ? `<button class="lc-del" data-mid="${esc(m.id)}" title="مسح الرسالة" style="position:absolute;inset-inline-start:-26px;top:50%;transform:translateY(-50%);width:22px;height:22px;border:none;border-radius:50%;background:transparent;color:var(--color-text-dim,#64748b);cursor:pointer;opacity:0;transition:opacity .12s;display:flex;align-items:center;justify-content:center;"><i class="ti ti-trash" style="font-size:13px;"></i></button>`
          : '';
        const replyBtn = `<button class="lc-reply-btn" data-mid="${esc(m.id)}" title="${t('رد')}" style="position:absolute;inset-inline-end:-26px;top:50%;transform:translateY(-50%);width:22px;height:22px;border:none;border-radius:50%;background:transparent;color:var(--color-text-dim,#64748b);cursor:pointer;opacity:0;transition:opacity .12s;display:flex;align-items:center;justify-content:center;"><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 17 4 12 9 7"/><path d="M20 18v-2a4 4 0 0 0-4-4H4"/></svg></button>`;
        return `<div class="lc-msg" data-mid="${esc(m.id)}" style="position:relative;max-width:82%;padding:9px 12px;box-shadow:0 1px 2px rgba(0,0,0,.15);${bubbleStyle}">
          ${delBtn}${replyBtn}${quoteHtml}${body}
          <div style="font-size:9.5px;opacity:.7;margin-top:4px;display:flex;align-items:center;justify-content:${mine ? 'flex-start' : 'flex-end'};gap:2px;">${fmtTime(m.created_at)}${ticks}</div>
        </div>`;
      }).join('') || '<div style="text-align:center;color:var(--color-text-muted,#94a3b8);font-size:12.5px;padding:28px 20px;">لسه مفيش رسايل — ابدأ إنت</div>';
      wrap.querySelectorAll('.lc-msg').forEach(el => {
        const del = el.querySelector('.lc-del');
        const reply = el.querySelector('.lc-reply-btn');
        el.addEventListener('mouseenter', () => {
          if (del) del.style.opacity = '1';
          if (reply) reply.style.opacity = '1';
        });
        el.addEventListener('mouseleave', () => {
          if (del) del.style.opacity = '0';
          if (reply) reply.style.opacity = '0';
        });
        if (del) del.addEventListener('click', (ev) => { ev.stopPropagation(); deleteMessage(del.getAttribute('data-mid')); });
        if (reply) reply.addEventListener('click', (ev) => { ev.stopPropagation(); setReplying(reply.getAttribute('data-mid')); });
      });
      wrap.querySelectorAll('.lc-voice').forEach(bindVoicePlayer);
      if (scrollBottom) wrap.scrollTop = wrap.scrollHeight;
      applySearchFilter();
    } catch (e) { /* بولينج، ما نعملش توست لكل فشلة */ }
  }

  // ⚠️ مشغّل مخصّص بدل `<audio controls>` — مش تجميل، ده إصلاح عطل.
  //
  // MediaRecorder بيطلّع webm **بلا حقل مدة** في الهيدر (بيسجّل بث
  // حي، فالطول مش معروف وقت الكتابة). المشغّل الافتراضي بيقرا
  // `duration = Infinity`، فشريط التقدّم بيتصرّف غلط والتشغيل بيقف
  // بدري. جرّبت حيلة «اقفز لآخر الملف عشان المتصفح يحسب المدة» —
  // مابتشتغلش بثبات (بتعلّق في القياس).
  //
  // الحل: إحنا **عارفين المدة أصلاً** — بنخزّنها في
  // `voice_duration_sec` وقت الرفع. فبنرسم المشغّل بنفسنا ونعتمد
  // على `currentTime` (بيشتغل صح حتى لو المدة Infinity) بدل ما
  // نستنى المتصفح يستنتج طول الملف.
  function fmtDur(s) {
    s = Math.max(0, Math.round(s || 0));
    return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  }
  function voicePlayerHtml(m, mine) {
    const fg = mine ? '#fff' : 'var(--color-primary,#2563EB)';
    const track = mine ? 'rgba(255,255,255,.28)' : 'var(--color-divider,#1e293b)';
    return `<div class="lc-voice" data-src="${esc(m.voice_url)}" data-dur="${Number(m.voice_duration_sec) || 0}"
                 style="display:flex;align-items:center;gap:10px;min-width:190px;">
      <button class="lc-v-play" style="width:32px;height:32px;border-radius:50%;border:none;background:${mine ? 'rgba(255,255,255,.2)' : 'var(--color-primary-soft,rgba(37,99,235,.15))'};color:${fg};cursor:pointer;display:flex;align-items:center;justify-content:center;flex-shrink:0;padding:0;">
        <svg class="lc-v-icon" width="15" height="15" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 3 20 12 6 21 6 3"/></svg>
      </button>
      <div style="flex:1;min-width:0;">
        <div class="lc-v-track" style="height:4px;border-radius:3px;background:${track};cursor:pointer;position:relative;">
          <div class="lc-v-fill" style="height:100%;width:0%;border-radius:3px;background:${fg};"></div>
        </div>
        <div class="lc-v-time" style="font-size:10px;opacity:.75;margin-top:4px;">${fmtDur(m.voice_duration_sec)}</div>
      </div>
    </div>`;
  }
  // صورة بتتعرض كاملة جوّه الفقاعة، أي ملف تاني شريحة اسم+حجم قابلة
  // للفتح في تاب جديد — نفس منطق مرفقات واتساب.
  function fmtSize(b) {
    if (!b) return '';
    if (b < 1024 * 1024) return Math.round(b / 1024) + ' KB';
    return (b / (1024 * 1024)).toFixed(1) + ' MB';
  }
  function fileBubbleHtml(m, mine) {
    if ((m.file_type || '').indexOf('image/') === 0) {
      return `<a href="${esc(m.file_url)}" target="_blank" rel="noopener noreferrer" style="display:block;max-width:230px;">
        <img src="${esc(m.file_url)}" alt="${esc(m.file_name || '')}" style="max-width:100%;max-height:260px;border-radius:10px;display:block;object-fit:cover;"/>
      </a>`;
    }
    const fg = mine ? '#fff' : 'var(--color-primary,#2563EB)';
    return `<a href="${esc(m.file_url)}" target="_blank" rel="noopener noreferrer" style="display:flex;align-items:center;gap:8px;text-decoration:none;color:inherit;min-width:190px;">
      <div style="width:34px;height:34px;border-radius:8px;background:${mine ? 'rgba(255,255,255,.2)' : 'var(--color-primary-soft,rgba(37,99,235,.15))'};display:flex;align-items:center;justify-content:center;flex-shrink:0;color:${fg};">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
      </div>
      <div style="min-width:0;">
        <div style="font-size:12.5px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:150px;">${esc(m.file_name || t('ملف'))}</div>
        <div style="font-size:10px;opacity:.7;">${esc(fmtSize(m.file_size))}</div>
      </div>
    </a>`;
  }
  const PLAY_SVG = '<polygon points="6 3 20 12 6 21 6 3"/>';
  const PAUSE_SVG = '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>';
  function bindVoicePlayer(box) {
    const src = box.getAttribute('data-src');
    const total = Number(box.getAttribute('data-dur')) || 0;
    const btn = box.querySelector('.lc-v-play');
    const icon = box.querySelector('.lc-v-icon');
    const fill = box.querySelector('.lc-v-fill');
    const time = box.querySelector('.lc-v-time');
    const trackEl = box.querySelector('.lc-v-track');
    const audio = new Audio();
    // ⚠️ `preload='metadata'` هو اللي كان بيوقّف التشغيل بعد ثانيتين.
    // ملف الـMediaRecorder مالوش مدة في الهيدر ولا فهرس Cues، فالمتصفح
    // بيسحب أول جزء بس، وبعدين مايعرفش يكمّل — بيقف عند حدود اللي
    // حمّله. مش عطل في السيرفر: اتأكدت إنه بيرجّع 200 بالطول الكامل
    // و206 على طلب Range وaccept-ranges شغّال.
    audio.preload = 'auto';

    // والإصلاح الحقيقي: بنجيب الملف **كامل** الأول ونشغّله من الذاكرة.
    // كده مفيش بث ولا تفاوض على المدى — الحاجة كلها موجودة قبل ما
    // نضغط تشغيل. الرسايل الصوتية بتتمسح بعد ٢٤ ساعة وحجمها كيلوبايتات،
    // فتحميلها كامل مالوش تكلفة تُذكر.
    //
    // ⚠️ الكاش على مستوى الملف مش جوّه المشغّل. المشغّل بيتبني من
    // أول وجديد مع كل إعادة رسم، ولو الـblob كان مملوكًا ليه كان
    // بيتلغي تحته وهو لسه بيحمّل: تضغط تشغيل → الجلب بياخد جزء من
    // الثانية → النبضة بتوصل ومعاها رسالة جديدة → الرسم بيتعاد
    // ويلغي الرابط → الجلب بيخلص ونشغّل عنصر مصدره اتسحب منه،
    // فينتهي عند صفر على طول. ده كان سبب «بيشتغل ثانيتين ويقف»
    // الفاضل بعد إصلاح إعادة الرسم.
    function ensureLoaded() {
      const hit = VOICE_CACHE.get(src);
      if (hit && hit.url) { audio.src = hit.url; return Promise.resolve(); }
      if (hit && hit.p) return hit.p.then(u => { audio.src = u; });
      const p = fetch(src, { credentials: 'same-origin' })
        .then(r => { if (!r.ok) throw new Error('HTTP ' + r.status); return r.blob(); })
        .then(b => {
          const u = URL.createObjectURL(b);
          VOICE_CACHE.set(src, { url: u });
          audio.src = u;
          return u;
        })
        .catch(e => {
          VOICE_CACHE.delete(src);
          audio.src = src;   // آخر محاولة: من الرابط مباشرة
          throw e;
        });
      VOICE_CACHE.set(src, { p });
      return p;
    }
    const objUrlOf = () => (VOICE_CACHE.get(src) || {}).url || null;

    // الترتيب مقصود: مدة العنصر لو صالحة، بعدين المقيسة، وآخر
    // حاجة المتخزّنة وقت التسجيل — دي دايمًا موجودة.
    const known = () => (isFinite(audio.duration) && audio.duration > 0) ? audio.duration : total;
    btn.addEventListener('click', async () => {
      // صوت واحد شغّال في المرة — زي أي تطبيق شات
      document.querySelectorAll('.lc-voice').forEach(o => { if (o !== box && o._audio) { o._audio.pause(); } });
      if (!audio.paused) { audio.pause(); return; }
      box._busy = true;   // من دلوقتي لحد ما الصوت يبدأ، الرسم ممنوع
      try {
        try { await ensureLoaded(); } catch (e) { /* بنكمّل على الرابط المباشر */ }
        await audio.play().catch(() => toast(t('تعذّر تشغيل الصوت'), 'error'));
      } finally { box._busy = false; }
    });

    /* ⚠️ مفيش قياس للمدة هنا — بنعتمد على `voice_duration_sec`
       المتخزّنة وقت التسجيل.
       الحيلة المعروفة (تسحب لمكان بعيد فالمتصفح يحسب الطول) بتشتغل
       فعلاً — طلّعت ٥.٩٤ ث بدل Infinity — بس بتخرّب التشغيل: على
       نفس العنصر بينتهي عند صفر، وعلى عنصر تاني بنفس رابط الـblob
       بيتقطع في النص. المتصفح بيشارك المورد بين الاتنين. المدة
       المتخزّنة دقيقة كفاية للشريط، والتشغيل السليم أهم. */
    audio.addEventListener('play', () => { icon.innerHTML = PAUSE_SVG; });
    audio.addEventListener('pause', () => { icon.innerHTML = PLAY_SVG; });
    audio.addEventListener('ended', () => {
      icon.innerHTML = PLAY_SVG; fill.style.width = '0%'; time.textContent = fmtDur(total); audio.currentTime = 0;
    });
    audio.addEventListener('timeupdate', () => {
      const d = known();
      if (d > 0) fill.style.width = Math.min(100, (audio.currentTime / d) * 100) + '%';
      time.textContent = fmtDur(audio.currentTime) + ' / ' + fmtDur(d);
    });
    trackEl.addEventListener('click', (e) => {
      const d = known();
      if (!d) return;
      const r = trackEl.getBoundingClientRect();
      // RTL: الشريط بيمتلي من اليمين، فالنسبة معكوسة
      const ratio = document.dir === 'rtl' || getComputedStyle(document.body).direction === 'rtl'
        ? (r.right - e.clientX) / r.width : (e.clientX - r.left) / r.width;
      try { audio.currentTime = Math.max(0, Math.min(d, ratio * d)); } catch (err) {}
    });
    box._audio = audio;
    // الفقاعات بتتعاد رسمها مع كل نبضة تحديث — من غير التحرير ده
    // بنكوّم نسخة من كل رسالة صوتية في الذاكرة كل ٣ ثواني.
    // بنوقف بس. إلغاء الرابط مسؤولية الكاش عند قفل الشات — لو
    // اتلغى هنا، أي مشغّل تاني لنفس الرسالة بيلاقي مصدره فاضي.
    box._release = () => { try { audio.pause(); } catch (e) {} };
  }

  async function deleteMessage(id) {
    if (!id || !confirm('تمسح الرسالة دي؟')) return;
    try {
      await api('/api/chat/messages/' + id, { method: 'DELETE' });
      loadMessages(false);
    } catch (e) { toast(e.message || 'فشل المسح', 'error'); }
  }

  async function sendText() {
    const input = document.getElementById('lc-input');
    const text = (input.value || '').trim();
    if (!text || !activePeer) return;
    input.value = '';
    const body = { receiver_id: activePeer, content: text };
    if (replyingTo) body.reply_to_id = replyingTo.id;
    clearReplying();
    try {
      await api('/api/chat/messages', { method: 'POST', body });
      loadMessages(true);
    } catch (e) { toast(e.message || 'فشل الإرسال', 'error'); }
  }

  // موجة صوت حيّة بتتحرّك مع صوتك فعلاً (AnalyserNode) — مش أنيميشن
  // وهمي. ده الفرق اللي بيخلّي الواحد يعرف إن المايك شغّال بجد.
  function startWave(stream) {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      audioCtx = new Ctx();
      const src = audioCtx.createMediaStreamSource(stream);
      analyser = audioCtx.createAnalyser();
      analyser.fftSize = 256;
      src.connect(analyser);
      const wave = document.getElementById('lc-wave');
      if (!wave) return;
      const BARS = 28;
      wave.innerHTML = Array.from({ length: BARS }, () => '<div class="lc-wave-bar" style="height:3px;"></div>').join('');
      const bars = wave.querySelectorAll('.lc-wave-bar');
      const data = new Uint8Array(analyser.frequencyBinCount);
      const step = Math.floor(data.length / BARS) || 1;
      const tick = () => {
        if (!analyser) return;
        analyser.getByteFrequencyData(data);
        for (let i = 0; i < BARS; i++) {
          const v = data[i * step] / 255;
          bars[i].style.height = Math.max(3, Math.round(v * 22)) + 'px';
        }
        waveRAF = requestAnimationFrame(tick);
      };
      tick();
    } catch (e) { /* الموجة تحسين شكلي — فشلها ما يمنعش التسجيل */ }
  }
  function stopWave() {
    if (waveRAF) cancelAnimationFrame(waveRAF);
    waveRAF = null; analyser = null;
    if (audioCtx) { try { audioCtx.close(); } catch (e) {} audioCtx = null; }
    const wave = document.getElementById('lc-wave');
    if (wave) wave.innerHTML = '';
  }
  function showRecordingUI(on) {
    const compose = document.getElementById('lc-compose');
    const bar = document.getElementById('lc-recording-bar');
    if (compose) compose.style.display = on ? 'none' : 'flex';
    if (bar) bar.style.display = on ? 'flex' : 'none';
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
        stopWave();
        showRecordingUI(false);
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
      showRecordingUI(true);
      startWave(stream);
      window._lcRecTimer = setInterval(() => {
        const s = Math.floor((Date.now() - recordStart) / 1000);
        const el = document.getElementById('lc-rec-time');
        if (el) el.textContent = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
      }, 200);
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
      if (replyingTo) fd.append('reply_to_id', replyingTo.id);
      const r = await fetch('/api/chat/voice', {
        method: 'POST',
        headers: { Authorization: 'Bearer ' + accessToken, 'X-Device-Id': (typeof DEVICE_ID !== 'undefined' ? DEVICE_ID : '') },
        body: fd,
      });
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.message || 'فشل إرسال الرسالة الصوتية'); }
      clearReplying();
      loadMessages(true);
    } catch (e) { toast(e.message || 'فشل إرسال الرسالة الصوتية', 'error'); }
  }

  // ⚠️ سقف الحجم هنا **تجميلي بس** — بيمنع رفعة كبيرة أوي من غير
  // ما المستخدم يستنى. الفحص الحقيقي (النوع والحجم) في السيرفر
  // (`storage_local.save_file`)، ومفيش طريقة تتلف من غيره.
  const CHAT_FILE_MAX = 10 * 1024 * 1024;
  async function sendFile(file) {
    if (!activePeer) return;
    if (file.size > CHAT_FILE_MAX) { toast(t('الملف كبير أوي (الحد ١٠ ميجا)'), 'error'); return; }
    try {
      const fd = new FormData();
      fd.append('file', file, file.name);
      fd.append('receiver_id', activePeer);
      if (replyingTo) fd.append('reply_to_id', replyingTo.id);
      const r = await fetch('/api/chat/file', {
        method: 'POST',
        headers: { Authorization: 'Bearer ' + accessToken, 'X-Device-Id': (typeof DEVICE_ID !== 'undefined' ? DEVICE_ID : '') },
        body: fd,
      });
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.message || 'فشل الرفع'); }
      clearReplying();
      loadMessages(true);
    } catch (e) { toast(e.message || 'فشل الرفع', 'error'); }
  }

  // ─── إشعار داخل الصفحة ───
  // بطاقة صغيرة في الركن، منفصلة عن نظام toast() العام: دي لازم
  // تتضغط وتفتح المحادثة، وtoast() العام نص بس بيختفي من غير رد فعل.
  function showChatNotification(conv) {
    const host = document.body;
    const card = document.createElement('div');
    card.className = 'lc-notify-card';
    card.style.cssText = 'position:fixed;bottom:20px;inset-inline-end:20px;z-index:2147483000;display:flex;align-items:center;gap:10px;padding:12px 14px;border-radius:14px;background:var(--color-surface,#0f172a);border:1px solid var(--color-divider,#1e293b);box-shadow:0 8px 30px rgba(0,0,0,.35);cursor:pointer;max-width:300px;animation:lc-notify-in .25s cubic-bezier(.22,.61,.36,1) both;';
    card.innerHTML = `
      ${avatarHtml(conv, 36)}
      <div style="min-width:0;flex:1;">
        <div style="font-weight:700;font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(conv.full_name || '')}</div>
        <div style="font-size:11.5px;color:var(--color-text-muted,#94a3b8);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(conv.last_message || '')}</div>
      </div>`;
    card.addEventListener('click', () => {
      card.remove();
      openPanel();
      openConversation(conv.id, conv);
    });
    host.appendChild(card);
    setTimeout(() => { card.style.animation = 'lc-notify-out .2s ease both'; setTimeout(() => card.remove(), 200); }, 6000);
  }

  // ─── المراقب الخلفي — شغّال طول ما الصفحة مفتوحة، مش بس والدرج
  // مفتوح ───
  // بيبني خط أساس صامت أول نبضة (وإلا كل محادثة قديمة من آخر ٢٤
  // ساعة هتزنّ مرة واحدة أول ما الصفحة تفتح)، وبعدين أي last_at
  // أحدث من المُسجّل = رسالة جديدة فعلاً.
  async function pollForNewMessages() {
    try {
      const r = await api('/api/chat/conversations');
      const convs = r.conversations || [];
      if (!notifySeeded) {
        convs.forEach(c => { if (c.last_at) lastNotifiedAt[c.id] = c.last_at; });
        notifySeeded = true;
        return;
      }
      for (const c of convs) {
        if (!c.last_at || c.last_from_me) continue;   // مفيش رسالة، أو آخر رسالة أنا اللي بعتها
        if (lastNotifiedAt[c.id] === c.last_at) continue;
        lastNotifiedAt[c.id] = c.last_at;
        // الشخص فاتح نفس المحادثة دي دلوقتي؟ ما نزعجوش، الرسالة
        // هتبان في المحادثة نفسها خلال ٣ ثواني (نبضة loadMessages).
        if (panelOpen && activePeer === c.id) continue;
        playPingSound();
        showChatNotification(c);
      }
    } catch (e) { /* بولينج خلفي، ما يكسرش حاجة */ }
  }

  function boot() {
    if (!document.getElementById('topbar-notifications')) { setTimeout(boot, 500); return; }
    injectButton();
    const navBtn = document.getElementById('livechat-nav-btn');
    if (navBtn && !navBtn._lcBound) { navBtn._lcBound = true; navBtn.addEventListener('click', openPanel); }
    if (!document.getElementById('lc-notify-style')) {
      const s = document.createElement('style');
      s.id = 'lc-notify-style';
      s.textContent = '@keyframes lc-notify-in{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}' +
        '@keyframes lc-notify-out{from{opacity:1}to{opacity:0;transform:translateY(6px)}}';
      document.head.appendChild(s);
    }
    pollForNewMessages();
    setInterval(pollForNewMessages, 15000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();
})();
