"""
حارس الصلاحيات على مستوى المسار.

**المشكلة اللي بيحلها:**
الحماية كلها في كود التطبيق — مفيش RLS في قاعدة البيانات. يعني لو مسار
جديد على ليد اتكتب ونسي فحص الصلاحية، **مفيش شبكة أمان تحته**: أي موظف
يقدر يقرا أو يعدّل ليد مش بتاعه. والليد فيه تليفون العميل وميزانيته.

RLS كان هيمسك ده، بس تركيبه هنا مش migration — ده تغيير معماري (PostgREST
شغّال بدور مالك الجداول، والمالك بيتخطّى RLS تلقائياً؛ ومفيش هوية مستخدم
بتوصل لقاعدة البيانات أصلاً). الاختبار ده بيمسك **نفس الخطر** بتكلفة
أقل بكتير، ومن غير ما يلمس النظام الشغّال.

**ليه الفحص مش مجرد `grep lead_guard`:**
أول نسخة من الفحص ده طلّعت ٦ مسارات كأنها مكشوفة — وكلها كانت محمية
فعلاً، بس بفحص مكتوب بالإيد جوّه الدالة بدل `lead_guard`. فحص بينبّه
غلط بيتقفل بعد أسبوع، وساعتها بيبقى كأنه مش موجود. عشان كده الاختبار
بيقبل **أي** شكل معروف من أشكال الفحص، واللي مش داخل تحتهم لازم يتكتب
في `_ALLOWLIST` **بسبب مكتوب** — يعني حد بني آدم بصّ وقرّر.
"""

import ast
import glob

# مسارات مالهاش فحص صلاحية في فلاسك — كل واحدة ومعاها السبب.
# ⚠️ ماتضيفش هنا عشان الاختبار يعدّي. ضيف بس لو الحماية فعلاً موجودة
# في مكان تاني، واكتب فين.
_ALLOWLIST = {
    'unlock_lead':
        'الحماية في الـRPC: release_lead_lock بيعمل '
        'WHERE locked_by = p_employee_id، ولو مش صاحب القفل بيرجّع '
        'not_lock_holder. فحص في قاعدة البيانات أقوى من فحص في فلاسك.',
}

# علامات الفحص المقبولة داخل جسم الدالة
_INLINE_SIGNS = ('lead_guard(', 'assigned_to', '_partner_can_access_lead')

# ديكوريترز بتعمل فحص صلاحية
_DECORATORS = ('check_role', 'require_permission')


def _lead_routes():
    """كل مسار في المشروع بياخد lead_id من العنوان."""
    found = []
    for path in ['app.py'] + sorted(glob.glob('modules/*.py')):
        tree = ast.parse(open(path, encoding="utf-8").read())
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            urls, decs = [], []
            for d in node.decorator_list:
                src = ast.unparse(d)
                decs.append(src)
                if isinstance(d, ast.Call) and 'route' in ast.unparse(d.func):
                    if d.args and isinstance(d.args[0], ast.Constant):
                        urls.append(d.args[0].value)
            if any('<lead_id>' in u or '<int:lead_id>' in u for u in urls):
                found.append({
                    'file': path, 'fn': node.name, 'urls': urls,
                    'decs': decs, 'body': ast.unparse(node),
                })
    return found


def _is_protected(r):
    if any(any(d in dec for d in _DECORATORS) for dec in r['decs']):
        return True
    return any(sign in r['body'] for sign in _INLINE_SIGNS)


def test_there_are_lead_routes_to_check():
    """
    لو الفحص لقى صفر مسارات يبقى هو نفسه اتكسر (اتغيّر اسم الباراميتر،
    أو الملف اتقسم). اختبار حراسة بيعدّي على الفاضي أخطر من مفيش اختبار.
    """
    assert len(_lead_routes()) >= 10


def test_every_lead_route_checks_authorization():
    """
    كل مسار بياخد lead_id لازم يفحص الصلاحية — بـlead_guard، أو
    check_role/require_permission، أو فحص مكتوب بالإيد على assigned_to.

    لو الاختبار ده وقع على مسار جديد كتبته: **ماتضفهوش للقايمة**.
    ضيف `blocked = lead_guard(lead_id)` في أول الدالة.
    """
    naked = [r for r in _lead_routes()
             if not _is_protected(r) and r['fn'] not in _ALLOWLIST]
    assert not naked, (
        'مسارات على ليد من غير فحص صلاحية:\n' + '\n'.join(
            f"  {r['file']} :: {r['fn']} {r['urls']}" for r in naked))


def test_allowlist_entries_still_exist():
    """
    لو مسار اتشال أو اتغيّر اسمه، سطره في القايمة لازم يتشال معاه.
    قايمة استثناءات فيها أسماء ميتة بتخلّي الحارس يبان أضعف مما هو.
    """
    names = {r['fn'] for r in _lead_routes()}
    dead = [fn for fn in _ALLOWLIST if fn not in names]
    assert not dead, f'استثناءات لمسارات مش موجودة: {dead}'


def test_allowlist_entries_have_a_reason():
    """كل استثناء لازم يقول الحماية فين — مش مجرد اسم."""
    for fn, why in _ALLOWLIST.items():
        assert len(why) > 40, f'{fn}: السبب مش مكتوب كفاية'
