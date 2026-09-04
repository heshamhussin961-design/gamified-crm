-- ═══════════════════════════════════════════════════════════════
--  صلاحيات المندوب — الاسم كان غلط في الداتابيز
-- ═══════════════════════════════════════════════════════════════
--
--  `role_permissions` كان متسجّل فيه دور اسمه `agent`، والنظام كله
--  بيستخدم `sales_agent` (`VALID_ROLES` في core.py). النتيجة إن كل
--  مندوب مبيعات عنده **صفر صلاحيات**:
--
--      select has_permission('sales_agent','leads.edit');  →  f
--      select has_permission('agent',      'leads.edit');  →  t
--
--  مصدر الغلط بذرة `schema_complete.sql` (كانت بتكتب `agent`)، و
--  ميجريشن `roles_targets_perms.sql` زوّد `telesales` و`accountant`
--  بعدها وماصلّحش الاسم القديم.
--
--  الميجريشن ده بينقل نفس الصلاحيات للاسم الصح وبيشيل الاسم القديم.
--  آمن يتشغّل أكتر من مرة.

BEGIN;

-- ١) نفس صلاحيات `agent` بالاسم الصح
INSERT INTO role_permissions (role, permission)
SELECT 'sales_agent', permission
FROM role_permissions
WHERE role = 'agent'
  AND NOT EXISTS (
      SELECT 1 FROM role_permissions rp
      WHERE rp.role = 'sales_agent' AND rp.permission = role_permissions.permission
  );

-- ٢) شبكة أمان لو صف `agent` نفسه اتمسح قبل كده
INSERT INTO role_permissions (role, permission)
SELECT 'sales_agent', p.perm FROM (VALUES
    ('leads.view'), ('leads.edit'), ('actions.log'),
    ('deals.close'), ('store.buy'),  ('team.view')
) AS p(perm)
WHERE NOT EXISTS (
    SELECT 1 FROM role_permissions rp
    WHERE rp.role = 'sales_agent' AND rp.permission = p.perm
);

-- ٣) `agent` مش دور صالح — اتأكدنا إن مفيش ولا موظف عليه قبل المسح
DELETE FROM role_permissions
WHERE role = 'agent'
  AND NOT EXISTS (SELECT 1 FROM employees WHERE role::text = 'agent');

COMMIT;

-- التأكيد: المفروض t و f
SELECT has_permission('sales_agent', 'leads.edit') AS sales_agent_ok,
       has_permission('agent',       'leads.edit') AS old_name_gone;
