-- ═══════════════════════════════════════════════════════════════════
--  ٣ حاجات في ترحيل واحد — كلهم آمنين لإعادة التشغيل
-- ═══════════════════════════════════════════════════════════════════
--   ١. app_settings      — مفاتيح إعدادات عامة (منها وضع الوكيل)
--   ٢. account_devices   — أجهزة كل حساب (٤ لكل حساب)
--   ٣. employees_lead_report() — تقرير الليدز بتجميع SQL بدل سحب
--      ١٠ آلاف صف للتطبيق كل ٥ ثواني
-- ═══════════════════════════════════════════════════════════════════


-- ─────────────────────────────────────────────────────────────
--  ١. إعدادات عامة
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS app_settings (
  key         TEXT PRIMARY KEY,
  value       JSONB NOT NULL DEFAULT '{}'::jsonb,
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_by  UUID
);

COMMENT ON TABLE app_settings IS
  'مفاتيح إعدادات على مستوى النظام. القيمة JSONB عشان المفتاح الواحد ياخد أكتر من حقل من غير ترحيل جديد.';

-- وضع الوكيل. `active` = بيوزّع ويسحب. `observe` = بيتفرّج ويتعلّم بس.
--
-- ⚠️ الافتراضي `observe` عن قصد: التوزيع والسحب التلقائي بيحرّكوا
-- ليدز من تحت إيد الموظف وهو شغّال عليها. السلوك ده لازم يبقى قرار
-- صريح، مش حاجة بتشتغل لوحدها بعد الترحيل.
INSERT INTO app_settings (key, value)
VALUES ('agent_mode', '{"mode":"observe"}'::jsonb)
ON CONFLICT (key) DO NOTHING;


-- ─────────────────────────────────────────────────────────────
--  ٢. أجهزة الحساب — ٤ لكل حساب
-- ─────────────────────────────────────────────────────────────
--  الحساب بيفتح من الموبايل والكمبيوتر والتابلت في نفس الوقت.
--  الجدول ده **مابيمنعش** الدخول — بيتتبّع الأجهزة عشان:
--    • حدود المعدّل تتحسب لكل جهاز مش للحساب كله (جهازين على نفس
--      الحساب كانوا بياكلوا حصة بعض ويرجّعوا 429 = الشاشة بتقف)
--    • الأدمن يشوف الموظف فاتح من فين
--  الجهاز الخامس بيزقّ أقدم واحد بره (LRU) — الحد ٤، والدخول
--  مابيتمنعش أبدًا.
CREATE TABLE IF NOT EXISTS account_devices (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  employee_id  UUID NOT NULL,
  device_id    TEXT NOT NULL,
  label        TEXT,
  user_agent   TEXT,
  first_seen   TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (employee_id, device_id)
);

CREATE INDEX IF NOT EXISTS idx_account_devices_emp
  ON account_devices (employee_id, last_seen DESC);

COMMENT ON TABLE account_devices IS
  'أجهزة كل حساب — ٤ كحد أقصى (LRU). مابيمنعش الدخول، بيفصل حدود المعدّل بين الأجهزة.';


-- تسجيل جهاز + تشذيب اللي زاد عن ٤. نداء واحد بدل ٣.
CREATE OR REPLACE FUNCTION touch_account_device(
  p_employee UUID,
  p_device   TEXT,
  p_ua       TEXT DEFAULT NULL,
  p_max      INT  DEFAULT 4
) RETURNS INT AS $$
DECLARE
  n INT;
BEGIN
  INSERT INTO account_devices (employee_id, device_id, user_agent)
  VALUES (p_employee, p_device, left(coalesce(p_ua, ''), 300))
  ON CONFLICT (employee_id, device_id)
  DO UPDATE SET last_seen = now(),
                user_agent = coalesce(left(p_ua, 300), account_devices.user_agent);

  -- الأقدم استخدامًا بيتشال. الجهاز اللي بيشتغل دلوقتي عمره ما
  -- هيتشال لأنه لسه اتحدّث last_seen فوق.
  DELETE FROM account_devices
   WHERE employee_id = p_employee
     AND id NOT IN (
       SELECT id FROM account_devices
        WHERE employee_id = p_employee
        ORDER BY last_seen DESC
        LIMIT p_max);

  SELECT count(*) INTO n FROM account_devices WHERE employee_id = p_employee;
  RETURN n;
END;
$$ LANGUAGE plpgsql;


-- ─────────────────────────────────────────────────────────────
--  ٣. تقرير ليدز الموظفين — تجميع في القاعدة
-- ─────────────────────────────────────────────────────────────
--  المسار `/api/admin/employees/report` كان بيسحب **كل** صفوف
--  `leads` (صفحتين × ١٠٠٠٠ صف) ويعدّهم في بايثون. والشريط الجانبي
--  في شاشة الليدز بينده المسار ده **كل ٥ ثواني** لكل أدمن/مدير
--  فاتح النظام — يعني القاعدة بتطلّع ٢٠ ألف صف على الشبكة كل ٥
--  ثواني لكل مستخدم. ده كان أكبر مصدر بطء في النظام كله.
--
--  التجميع هنا بيرجّع صف لكل (موظف، حالة) — عشرات الصفوف مش عشرات
--  الآلاف. الفهرس تحت بيخلّيها مسح فهرس واحد.
CREATE INDEX IF NOT EXISTS idx_leads_assigned_status_active
  ON leads (assigned_to, status) WHERE is_active;

CREATE OR REPLACE FUNCTION employees_lead_report()
RETURNS TABLE (assigned_to UUID, status TEXT, n BIGINT) AS $$
  SELECT l.assigned_to, l.status::text, count(*)
    FROM leads l
   WHERE l.is_active
   GROUP BY 1, 2;
$$ LANGUAGE sql STABLE;

COMMENT ON FUNCTION employees_lead_report() IS
  'عدد الليدز لكل (موظف، حالة). بديل سحب ١٠ آلاف صف للتطبيق في /api/admin/employees/report.';
