-- ═══════════════════════════════════════════════════════════════
--  دورين جداد + تاريخ التعيين + التارجت الشهري
-- ═══════════════════════════════════════════════════════════════
--
-- ⚠️ `ALTER TYPE ... ADD VALUE` **مايتنفّذش جوّه transaction** مع
-- استخدام القيمة الجديدة في نفس الـtransaction. عشان كده القيم
-- بتتزاد هنا الأول، والصفوف اللي بتستخدمها في بلوك تاني تحت.
--
-- الملف آمن يتعاد تشغيله (IF NOT EXISTS في كل حتة).

ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'accountant';
ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'telesales';

-- ── تاريخ التعيين ──
ALTER TABLE employees ADD COLUMN IF NOT EXISTS hire_date DATE;

-- ── التارجت الشهري ──
--
-- بنستخدم `kpi_targets` الموجود بدل عمود جديد على `employees`:
-- الموظف ممكن يبقى له أكتر من تارجت (ميتنجز + صفقات + مكالمات +
-- عمولة)، وعمود واحد مايشيلش ده. والجدول أصلاً فيه period و
-- start_date/end_date فبنقدر نحتفظ بتاريخ التارجتات القديمة.
--
-- المفتاح الفريد هو اللي بيخلّي الحفظ upsert بدل ما كل حفظ يزوّد
-- صف جديد ويخلّي الجدول يتخم بنسخ من نفس التارجت.
-- ⚠️ الفهرس **مش جزئي** عن قصد.
--
-- النسخة الأولى كانت `WHERE agent_id IS NOT NULL`، و`ON CONFLICT`
-- في بوستجرس مابيستخدمش فهرس جزئي إلا لو الجملة نفسها فيها نفس
-- الشرط — وPostgREST مابيضيفهوش. النتيجة كانت خطأ 42P10 عند كل
-- حفظ تارجت. والصفوف اللي `agent_id` فيها NULL مابتتعارضش أصلاً
-- (NULL مابيساويش NULL في الفهارس الفريدة)، فالشرط مكانش بيعمل حاجة.
DROP INDEX IF EXISTS kpi_targets_agent_metric_period_uniq;

-- تنضيف أي تكرار قديم قبل الفهرس — الأحدث بيفضل
DELETE FROM kpi_targets a USING kpi_targets b
 WHERE a.agent_id IS NOT DISTINCT FROM b.agent_id
   AND a.metric = b.metric AND a.period = b.period
   AND a.ctid < b.ctid;

CREATE UNIQUE INDEX IF NOT EXISTS kpi_targets_agent_metric_period_uniq
    ON kpi_targets (agent_id, metric, period);

CREATE INDEX IF NOT EXISTS employees_hire_date_idx
    ON employees (hire_date) WHERE hire_date IS NOT NULL;
