-- ═══════════════════════════════════════════════════════════════
--  صلاحيات الدورين الجداد
-- ═══════════════════════════════════════════════════════════════
--
-- ⚠️ لازم يتشغّل في **جلسة منفصلة** بعد `roles_targets.sql` —
-- القيم الجديدة في الـenum مش شايفاها نفس الـtransaction اللي
-- زوّدها.
--
-- المحاسب: الفلوس + الليدز **للقراءة بس** (يفتح الصفقة يشوف اسم
-- العميل والمبلغ من غير ما يعدّل). مافيش `leads.edit` ولا
-- `deals.close` ولا `leads.assign`.
--
-- التيلي سيلز: بيكلّم ويحجز ميتنج ويحوّل — **مافيش `deals.close`**.
-- القفل شغل المندوب الميداني، والفصل ده هو كل الفكرة من الدور.

INSERT INTO role_permissions (role, permission)
SELECT r.role, p.perm FROM (VALUES
    ('accountant', 'billing.view'),
    ('accountant', 'billing.manage'),
    ('accountant', 'leads.view'),
    ('accountant', 'team.view'),
    ('telesales',  'leads.view'),
    ('telesales',  'leads.edit'),
    ('telesales',  'actions.log'),
    ('telesales',  'store.buy')
) AS r(role, perm)
CROSS JOIN LATERAL (SELECT r.perm AS perm) p
WHERE NOT EXISTS (
    SELECT 1 FROM role_permissions rp
    WHERE rp.role = r.role AND rp.permission = r.perm
);
