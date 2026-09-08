/* ══════════════════════════════════════════════════════════════
 *  التحقق بخطوتين (2FA) — تسجيل وإلغاء من صفحة «حسابي»
 * ══════════════════════════════════════════════════════════════
 *
 *  ⚠️ **ده لازم يشتغل في المتصفح مش على السيرفر.**
 *
 *  في `app.py` فيه `/api/auth/mfa/enroll` بينده
 *  `supabase.auth.mfa.enroll(...)` على كلاينت مفتاح الخدمة — والكلاينت
 *  ده **مالوش جلسة** (محدش عمل عليه sign_in)، فالمسار بيرجّع
 *  «Auth session missing!» على طول. اتقاس على الإنتاج ٨ سبتمبر
 *  ٢٠٢٦: صفر حساب مفعّل عليه 2FA، والسبب إن المسار عمره ما اشتغل.
 *
 *  (نفس الغلط بالظبط كان في تغيير كلمة السر واتصلح قبل كده —
 *  التعليق في `app.py:6515` بيحكي الحكاية.)
 *
 *  التسجيل لازم يمشي بجلسة **المستخدم نفسه**، ودي موجودة في
 *  المتصفح في كلاينت Supabase. عشان كده الملف ده.
 *
 *  الخطوات زي ما Supabase عايزها:
 *      enroll  → بيرجّع QR + سر
 *      challenge → بيفتح محاولة
 *      verify  → بياخد الكود من التطبيق ويثبّت العامل
 * ══════════════════════════════════════════════════════════════ */
(function () {
  'use strict';

  function sb() {
    return window.supabase && window.supabase.auth && window.supabase.auth.mfa
      ? window.supabase : null;
  }

  function el(id) { return document.getElementById(id); }

  function say(msg, kind) {
    if (typeof window.toast === 'function') window.toast(msg, kind);
  }

  // ─── الحالة الحالية: عندي عامل مفعّل ولا لأ؟ ───
  async function listFactors() {
    const c = sb();
    if (!c) return [];
    try {
      const { data, error } = await c.auth.mfa.listFactors();
      if (error) throw error;
      return (data && (data.totp || data.all)) || [];
    } catch (e) {
      return [];
    }
  }

  async function render() {
    const box = el('ma-2fa');
    if (!box) return;
    if (!sb()) {
      box.innerHTML = '<div style="color:var(--color-text-muted);font-size:var(--fs-xs)">'
        + 'التحقق بخطوتين مش متاح دلوقتي</div>';
      return;
    }
    const factors = await listFactors();
    const active = factors.filter(function (f) { return f.status === 'verified'; });

    if (active.length) {
      box.innerHTML =
        '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">'
        + '<span class="badge badge-success">مفعّل ✅</span>'
        + '<span style="font-size:var(--fs-xs);color:var(--color-text-muted)">'
        + 'حسابك محمي بكود من تطبيق المصادقة</span>'
        + '<button id="ma-2fa-off" class="btn btn-ghost btn-sm" style="color:var(--color-danger)">إلغاء التفعيل</button>'
        + '</div>';
      el('ma-2fa-off').addEventListener('click', function () { disable(active[0].id); });
      return;
    }

    box.innerHTML =
      '<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">'
      + '<span class="badge badge-warning">مش مفعّل</span>'
      + '<span style="font-size:var(--fs-xs);color:var(--color-text-muted)">'
      + 'كود من تطبيق المصادقة مع كلمة السر — بيمنع دخول حد معاه الباسورد لوحده</span>'
      + '<button id="ma-2fa-on" class="btn btn-primary btn-sm">فعّل التحقق بخطوتين</button>'
      + '</div><div id="ma-2fa-setup"></div>';
    el('ma-2fa-on').addEventListener('click', enroll);
  }

  // ─── التفعيل ───
  async function enroll() {
    const c = sb();
    const wrap = el('ma-2fa-setup');
    if (!c || !wrap) return;
    wrap.innerHTML = '<div style="font-size:var(--fs-xs);color:var(--color-text-muted);padding:8px 0">⏳ بيجهّز...</div>';
    try {
      // ⚠️ لو فيه عامل قديم مش متحقق منه، Supabase بترفض تسجيل واحد
      // جديد باسم متكرر. بنشيله الأول بدل ما المستخدم يقف على خطأ
      // مش مفهوم.
      const old = await listFactors();
      for (const f of old) {
        if (f.status !== 'verified') {
          try { await c.auth.mfa.unenroll({ factorId: f.id }); } catch (e) { /* عادي */ }
        }
      }

      const { data, error } = await c.auth.mfa.enroll({
        factorType: 'totp', friendlyName: 'AlSaeb ' + Date.now(),
      });
      if (error) throw error;

      const qr = (data.totp && data.totp.qr_code) || '';
      const secret = (data.totp && data.totp.secret) || '';
      wrap.innerHTML =
        '<div style="margin-top:12px;padding:14px;border-radius:12px;background:var(--color-surface);'
        + 'border:1px solid var(--color-divider)">'
        + '<div style="font-size:var(--fs-sm);margin-bottom:10px">'
        + '١. افتح تطبيق مصادقة (Google Authenticator أو Microsoft Authenticator) وامسح الكود:</div>'
        + '<div style="background:#fff;padding:10px;border-radius:8px;width:fit-content;margin-bottom:10px">'
        + (qr.indexOf('<svg') === 0 ? qr : '<img alt="QR" src="' + qr + '" width="190" height="190">')
        + '</div>'
        + '<div style="font-size:var(--fs-xs);color:var(--color-text-muted);margin-bottom:12px">'
        + 'مش عارف تمسح؟ اكتب السر يدوي: <code style="user-select:all">' + secret + '</code></div>'
        + '<div style="font-size:var(--fs-sm);margin-bottom:8px">٢. اكتب الكود اللي ظهر في التطبيق:</div>'
        + '<div style="display:flex;gap:8px;flex-wrap:wrap">'
        + '<input id="ma-2fa-code" inputmode="numeric" maxlength="6" placeholder="000000" '
        + 'style="padding:9px 12px;border-radius:8px;border:1px solid var(--color-divider);'
        + 'background:var(--color-bg);color:var(--color-text);width:130px;letter-spacing:4px;text-align:center">'
        + '<button id="ma-2fa-verify" class="btn btn-primary btn-sm">تأكيد</button>'
        + '<button id="ma-2fa-cancel" class="btn btn-ghost btn-sm">إلغاء</button>'
        + '</div></div>';

      el('ma-2fa-cancel').addEventListener('click', function () {
        c.auth.mfa.unenroll({ factorId: data.id }).catch(function () {});
        wrap.innerHTML = '';
      });
      el('ma-2fa-verify').addEventListener('click', function () { verify(data.id); });
      el('ma-2fa-code').addEventListener('keydown', function (e) {
        if (e.key === 'Enter') verify(data.id);
      });
    } catch (e) {
      wrap.innerHTML = '';
      say('تعذّر تفعيل التحقق بخطوتين: ' + (e.message || e), 'error');
    }
  }

  async function verify(factorId) {
    const c = sb();
    const input = el('ma-2fa-code');
    if (!c || !input) return;
    const code = (input.value || '').replace(/\D/g, '');
    if (code.length !== 6) { say('الكود ٦ أرقام', 'error'); return; }
    try {
      const ch = await c.auth.mfa.challenge({ factorId: factorId });
      if (ch.error) throw ch.error;
      const v = await c.auth.mfa.verify({
        factorId: factorId, challengeId: ch.data.id, code: code,
      });
      if (v.error) throw v.error;
      say('✅ التحقق بخطوتين اتفعّل');
      render();
    } catch (e) {
      say('الكود غلط أو انتهت صلاحيته — جرّب الكود الجديد', 'error');
    }
  }

  async function disable(factorId) {
    const c = sb();
    if (!c) return;
    if (!window.confirm('متأكد إنك عايز تلغي التحقق بخطوتين؟ حسابك هيبقى محمي بكلمة السر بس.')) return;
    try {
      const { error } = await c.auth.mfa.unenroll({ factorId: factorId });
      if (error) throw error;
      say('اتلغى التحقق بخطوتين');
      render();
    } catch (e) {
      say('تعذّر الإلغاء: ' + (e.message || e), 'error');
    }
  }


  /* ══════════════════════════════════════════════════════════════
   *  شاشة الكود عند الدخول
   * ══════════════════════════════════════════════════════════════
   *  التسجيل لوحده مابيحميش: Supabase بتدّي التوكن بمستوى
   *  `aal1` بعد كلمة السر حتى لو العامل مسجّل، والمنع شغل
   *  التطبيق. السيرفر بيرد `mfa_required` (شوف `mfa_incomplete`
   *  في core.py)، والشاشة دي هي اللي بتكمّل الخطوة.
   *
   *  ⚠️ مافيهاش زرار «تخطّي» عن قصد — التخطّي معناه إن الفرض
   *  اختياري، والاختياري مش فرض.
   * ══════════════════════════════════════════════════════════════ */
  let _pending = null;

  async function promptMfaCode() {
    if (_pending) return _pending;               // نداءين متوازيين = شاشة واحدة
    const c = sb();
    if (!c) return;
    _pending = new Promise(function (resolve) {
      (async function () {
        const factors = await listFactors();
        const f = factors.filter(function (x) { return x.status === 'verified'; })[0];
        if (!f) { _pending = null; resolve(); return; }

        const ov = document.createElement('div');
        ov.id = 'mfa-gate';
        ov.style.cssText = 'position:fixed;inset:0;z-index:99999;background:rgba(3,7,18,.92);'
          + 'display:flex;align-items:center;justify-content:center;padding:20px';
        ov.innerHTML =
          '<div style="max-width:360px;width:100%;background:var(--color-card,#111827);'
          + 'border:1px solid var(--color-divider,#1f2937);border-radius:16px;padding:24px;text-align:center">'
          + '<div style="font-size:34px;margin-bottom:6px">🔐</div>'
          + '<div style="font-size:18px;font-weight:800;color:var(--color-text,#e5e7eb);margin-bottom:6px">'
          + 'كود التحقق</div>'
          + '<div style="font-size:13px;color:var(--color-text-muted,#9ca3af);margin-bottom:16px">'
          + 'اكتب الكود من تطبيق المصادقة</div>'
          + '<input id="mfa-gate-code" inputmode="numeric" maxlength="6" placeholder="000000" '
          + 'style="width:160px;padding:10px;border-radius:10px;border:1px solid var(--color-divider,#1f2937);'
          + 'background:var(--color-bg,#0b1020);color:var(--color-text,#e5e7eb);text-align:center;'
          + 'letter-spacing:6px;font-size:18px">'
          + '<div id="mfa-gate-err" style="color:#f87171;font-size:12px;min-height:16px;margin:8px 0"></div>'
          + '<button id="mfa-gate-ok" class="btn btn-primary" style="width:100%">دخول</button>'
          + '<button id="mfa-gate-out" style="margin-top:10px;background:none;border:0;'
          + 'color:var(--color-text-muted,#9ca3af);font-size:12px;cursor:pointer">تسجيل خروج</button>'
          + '</div>';
        document.body.appendChild(ov);
        const input = ov.querySelector('#mfa-gate-code');
        const errBox = ov.querySelector('#mfa-gate-err');
        input.focus();

        async function submit() {
          const code = (input.value || '').replace(/\D/g, '');
          if (code.length !== 6) { errBox.textContent = 'الكود ٦ أرقام'; return; }
          errBox.textContent = '';
          try {
            const ch = await c.auth.mfa.challenge({ factorId: f.id });
            if (ch.error) throw ch.error;
            const v = await c.auth.mfa.verify({
              factorId: f.id, challengeId: ch.data.id, code: code,
            });
            if (v.error) throw v.error;
            ov.remove();
            _pending = null;
            resolve();
            // التوكن اتبدل لمستوى أعلى — إعادة تحميل أنضف من تصليح
            // كل نداء كان فشل قبل كده
            location.reload();
          } catch (e) {
            errBox.textContent = 'الكود غلط أو انتهت صلاحيته';
            input.select();
          }
        }
        ov.querySelector('#mfa-gate-ok').addEventListener('click', submit);
        input.addEventListener('keydown', function (e) { if (e.key === 'Enter') submit(); });
        ov.querySelector('#mfa-gate-out').addEventListener('click', function () {
          try { c.auth.signOut(); } catch (e) { /* برضه هنعيد التحميل */ }
          location.reload();
        });
      })();
    });
    return _pending;
  }

  window.promptMfaCode = promptMfaCode;

  window.renderMfaCard = render;

  // الشاشة بتترسم بعد الدخول، فبنستنى ظهور مكان الكارت
  document.addEventListener('DOMContentLoaded', function () {
    const t = setInterval(function () {
      if (el('ma-2fa') && sb()) { clearInterval(t); render(); }
    }, 1200);
    setTimeout(function () { clearInterval(t); }, 60000);
  });
})();
