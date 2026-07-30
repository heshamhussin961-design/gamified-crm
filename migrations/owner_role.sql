-- ═══════════════════════════════════════════════════════════════════
--  دور owner — أعلى من admin
-- ═══════════════════════════════════════════════════════════════════
--  `employees.role` نوعه enum اسمه user_role، مش نص. فمحاولة
--  UPDATE ... SET role = 'owner' بترجع:
--      ERROR: invalid input value for enum user_role: "owner"
--  لازم القيمة تتضاف للنوع الأول.
--
--  ليه دور منفصل مش مجرد أدمن؟ عشان `wa.investigate` (قراءة
--  محادثات الموظفين وتصديرها كدليل) **ماتتدّيش لكل أدمن**. لو
--  اتحطت على دور admin، أي أدمن في النظام يقرا كلام أي حد.
--
--  الجانب البرمجي: core.ROLE_ALIASES بيخلّي owner يعدّي من أي
--  @check_role(['admin']) — فالترقية مابتقفلش عليك المسارات
--  الإدارية. من غيره كنت هتبقى "owner" ومحروم من نص النظام.
--
--  آمن لإعادة التشغيل.

-- ── ١. ضيف القيمة للـenum ────────────────────────────────────────
DO $$ BEGIN
  BEGIN
    ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'owner';
  EXCEPTION WHEN OTHERS THEN NULL;
  END;
EXCEPTION WHEN OTHERS THEN NULL; END $$;

-- ── ٢. الصلاحيات ─────────────────────────────────────────────────
-- owner بياخد كل صلاحيات admin
INSERT INTO role_permissions (role, permission)
SELECT 'owner', permission FROM role_permissions WHERE role = 'admin'
ON CONFLICT DO NOTHING;

-- زائد الصلاحيات الحساسة اللي admin **مالوش** فيها
INSERT INTO role_permissions (role, permission)
VALUES ('owner', 'wa.investigate'), ('owner', 'wa.hold.manage')
ON CONFLICT DO NOTHING;

-- ── ٣. رقّي حسابك ────────────────────────────────────────────────
-- ⚠️ غيّر الإيميل لو مختلف
UPDATE employees SET role = 'owner'
 WHERE email = 'hussein@al-saeb-crm.online';

-- ── ٤. تحقق ──────────────────────────────────────────────────────
-- لازم تشوف صفك بدور owner، والصلاحيتين الحساستين لـowner بس.
SELECT email, role FROM employees WHERE role = 'owner';
SELECT role, permission FROM role_permissions
 WHERE permission IN ('wa.investigate', 'wa.hold.manage') ORDER BY role;
