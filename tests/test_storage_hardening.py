"""
`storage_local` — فحص الامتداد واحتواء المسار.

⚠️ عيبين:

١. `save_bytes` كانت **بتتخطى فحص الامتداد بالكامل**.
   التعليق فوق `_check_extension` بيقول «دي النقطة الوحيدة اللي كل
   الرفع بيعدّي منها، فمستحيل مسار جديد ينسى الفحص» — بس كان فيه
   نقطة تانية مابتفحصش. `.html`/`.svg` بيتقدّموا من نفس دومين
   النظام = XSS مخزّن بيسرق جلسات.

٢. `delete_file` و`get_abs_path` كانوا بيعملوا
   `Path(FILE_STORAGE_PATH) / storage_path` من غير أي فحص.
   مفيش نداء عليهم دلوقتي — بس دالة اسمها `delete_file` بتمسح أي
   حاجة على القرص هي فخ لأول مسار يستخدمها بمُدخل من المستخدم.

وكمان: فحص التقديم في وضع التطوير كان مقارنة نصية
(`str(target).startswith(str(base))`) — وده بيعدّي `/app/uploads-evil`
لأنه بيبدأ بـ`/app/uploads`.
"""

import pytest

import storage_local


@pytest.fixture
def store(tmp_path, monkeypatch):
    """مجلد تخزين معزول لكل اختبار."""
    monkeypatch.setattr(storage_local, 'FILE_STORAGE_PATH', str(tmp_path))
    for cat in storage_local.CATEGORIES:
        (tmp_path / cat).mkdir(parents=True, exist_ok=True)
    return tmp_path


# ─── فحص الامتداد في save_bytes ──────────────────────────────────

@pytest.mark.parametrize('bad', [
    'x.html', 'x.htm', 'x.svg', 'x.js', 'x.php', 'x.exe', 'x.xhtml',
])
def test_save_bytes_rejects_executable_types(store, bad):
    """الانحدار الأساسي: الأنواع دي مرفوضة في كل الفئات."""
    with pytest.raises(storage_local.UnsafeFileType):
        storage_local.save_bytes(b'<script>alert(1)</script>', bad,
                                 category='documents')


def test_save_bytes_rejects_double_extension(store):
    """`x.php.jpg` بيتنفّذ على بعض إعدادات الخوادم."""
    with pytest.raises(storage_local.UnsafeFileType):
        storage_local.save_bytes(b'x', 'x.php.jpg', category='documents')


def test_save_bytes_accepts_allowed_type(store):
    out = storage_local.save_bytes(b'%PDF-1.4', 'عقد.pdf',
                                   category='documents')
    assert out['storage_path'].startswith('documents/')
    assert out['file_size'] == 8


def test_save_bytes_keeps_the_extension_for_arabic_names(store):
    """
    `secure_filename` لوحدها بتمسح غير اللاتيني، فـ`الهوية.pdf`
    كان بيبقى `pdf` من غير امتداد — والمتصفح بيفتح صفحة بيضا.
    """
    out = storage_local.save_bytes(b'%PDF-1.4', 'الهوية.pdf',
                                   category='documents')
    assert out['file_name'].endswith('.pdf'), (
        f"ضاع الامتداد: {out['file_name']!r}"
    )


def test_save_bytes_enforces_per_category_allowlist(store):
    """الأفاتار صور بس — الـPDF مرفوض هناك حتى لو مسموح في غيرها."""
    with pytest.raises(storage_local.UnsafeFileType):
        storage_local.save_bytes(b'%PDF', 'x.pdf', category='avatars')


# ─── احتواء المسار ───────────────────────────────────────────────

@pytest.mark.parametrize('escape', [
    '../evil.txt',
    '../../etc/passwd',
    'documents/../../evil.txt',
    'documents/../../../tmp/evil.txt',
])
def test_get_abs_path_refuses_to_escape(store, escape):
    with pytest.raises(storage_local.UnsafePath):
        storage_local.get_abs_path(escape)


@pytest.mark.parametrize('escape', ['../evil.txt', '../../etc/passwd'])
def test_delete_file_refuses_to_escape(store, escape):
    """دي كانت هتمسح ملفات بره المجلد لو حد ندّاها بمُدخل مستخدم."""
    with pytest.raises(storage_local.UnsafePath):
        storage_local.delete_file(escape)


def test_delete_file_still_works_inside(store):
    out = storage_local.save_bytes(b'x', 'a.pdf', category='documents')
    assert storage_local.delete_file(out['storage_path']) is True
    assert storage_local.delete_file(out['storage_path']) is False


def test_sibling_directory_is_not_treated_as_inside(tmp_path, monkeypatch):
    """
    ⚠️ الفحص القديم كان `startswith` نصي.

    `/base-evil` بيبدأ بـ`/base` حرفياً، فكان بيعدّي. المقارنة
    بأجزاء المسار بترفضه.
    """
    base = tmp_path / 'store'
    base.mkdir()
    (tmp_path / 'store-evil').mkdir()
    monkeypatch.setattr(storage_local, 'FILE_STORAGE_PATH', str(base))
    with pytest.raises(storage_local.UnsafePath):
        storage_local.get_abs_path('../store-evil/x.txt')


# ─── حارس ضد الرجوع ──────────────────────────────────────────────

def test_every_disk_write_goes_through_the_containment_helper():
    """
    مفيش أي `Path(FILE_STORAGE_PATH) / ...` مباشر فاضل.

    ده اللي بيمنع نقطة كتابة تالتة تتكتب بكرة من غير فحص — وهي
    بالظبط الطريقة اللي `save_bytes` فاتت بيها أول مرة.
    """
    import re
    from pathlib import Path as _P
    src = (_P(__file__).resolve().parent.parent
           / 'storage_local.py').read_text(encoding='utf-8')
    # بندوّر على **الضم** تحديداً: `Path(FILE_STORAGE_PATH) / x`.
    # `Path(FILE_STORAGE_PATH)` لوحدها (زي اللي في `init_storage`)
    # مالهاش مُدخل مستخدم أصلاً — المشكلة في الضم مش في البناء.
    join_re = re.compile(r'Path\(FILE_STORAGE_PATH\)\s*(?:\.resolve\(\))?\s*/')
    offenders = [
        f'{num}: {line.strip()}'
        for num, line in enumerate(src.splitlines(), 1)
        if join_re.search(line)
        and not line.strip().startswith('#')
    ]
    assert not offenders, (
        'فيه بناء مسار مباشر من غير `_resolve_inside`:\n  '
        + '\n  '.join(offenders)
    )
