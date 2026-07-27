"""
فلترة أنواع الملفات المرفوعة.

قبل الفلترة دي أي موظف كان يقدر يرفع .html أو .svg — والملف
بيتقدّم من نفس دومين النظام، يعني XSS مخزّن بيسرق جلسة أي حد
يفتحه. الـ.svg خطر بالذات: بيقبل <script> جوّاه وبيتقدّم كصورة.

الفحص في storage_local.save_file — النقطة الوحيدة اللي كل
مسارات الرفع بتعدّي منها.
"""
import io

import pytest

import storage_local
from storage_local import UnsafeFileType, _check_extension


# ═══════════ المرفوض ═══════════

@pytest.mark.parametrize('name', [
    'evil.html', 'evil.htm', 'logo.svg', 'shell.php', 'x.js',
    'run.sh', 'app.exe', 'page.jsp', 'conf.htaccess', 'x.xml',
])
def test_dangerous_extensions_are_blocked(name):
    with pytest.raises(UnsafeFileType):
        _check_extension(name, 'documents')


def test_double_extension_is_blocked():
    """`x.php.jpg` ممكن يتنفّذ على بعض إعدادات الخوادم."""
    with pytest.raises(UnsafeFileType):
        _check_extension('invoice.php.jpg', 'documents')
    with pytest.raises(UnsafeFileType):
        _check_extension('report.html.pdf', 'documents')


def test_file_without_extension_is_blocked():
    with pytest.raises(UnsafeFileType):
        _check_extension('noextension', 'documents')


def test_category_narrows_what_is_allowed():
    """الأفاتار صور بس — PDF مرفوض حتى لو مسموح في مكان تاني."""
    _check_extension('me.png', 'avatars')
    with pytest.raises(UnsafeFileType):
        _check_extension('cv.pdf', 'avatars')


def test_imports_accepts_spreadsheets_only():
    _check_extension('leads.xlsx', 'imports')
    with pytest.raises(UnsafeFileType):
        _check_extension('photo.jpg', 'imports')


# ═══════════ المسموح ═══════════

@pytest.mark.parametrize('name', [
    'contract.pdf', 'leads.xlsx', 'sheet.xls', 'data.csv',
    'photo.JPG', 'scan.png', 'doc.docx', 'archive.zip',
])
def test_normal_business_files_pass(name):
    _check_extension(name, 'documents')


def test_arabic_filename_passes():
    _check_extension('عقد الإيجار.pdf', 'documents')


# ═══════════ التكامل ═══════════

class _FakeUpload:
    def __init__(self, name):
        self.filename = name
        self.stream = io.BytesIO(b'x')

    def save(self, path):
        open(path, 'wb').write(b'x')


def test_save_file_rejects_before_touching_disk(tmp_path, monkeypatch):
    """الرفض لازم يحصل قبل أي كتابة على القرص."""
    monkeypatch.setattr(storage_local, 'FILE_STORAGE_PATH', str(tmp_path))
    for cat in storage_local.CATEGORIES:
        (tmp_path / cat).mkdir(exist_ok=True)

    with pytest.raises(UnsafeFileType):
        storage_local.save_file(_FakeUpload('payload.svg'), category='documents')

    written = list(tmp_path.rglob('*.svg'))
    assert not written, 'الملف الخطر اتكتب على القرص قبل الرفض'


# ═══════════ الامتداد لازم يفضل ═══════════

def test_arabic_filename_keeps_its_extension():
    """
    `secure_filename` لوحدها بتمسح الحروف العربية، فـ`الهوية.pdf`
    كان بيتحفظ باسم `pdf` — من غير امتداد. والملف بعد كده بيتقدّم
    من غير نوع فالمتصفح بيفتح صفحة بيضا.
    """
    assert storage_local._safe_name('الهوية.pdf').endswith('.pdf')
    assert storage_local._safe_name('جواز سفر.jpg').endswith('.jpg')
    assert storage_local._safe_name('صورة.PNG').endswith('.png')


def test_latin_filename_is_preserved():
    assert storage_local._safe_name('id_card.pdf') == 'id_card.pdf'


def test_extension_is_sanitised():
    """امتداد فيه محارف غريبة يتنضّف مش يتساب."""
    out = storage_local._safe_name('x.p<>df')
    assert out.endswith('.pdf'), out


# ═══════════ خانة "ID المرتبط" ═══════════
#
# الخانة اختيارية وبتتخزّن في عمود UUID. من غير فحص، أي نص عادي
# بيوصل لـPostgreSQL وبيرجّع `22P02: invalid input syntax for type
# uuid` — رسالة مالهاش أي معنى للمستخدم. الباج ده وصل الإنتاج فعلاً.

def test_empty_entity_id_becomes_null():
    """الفاضي لازم يبقى NULL مش '' — النص الفاضي بيكسر عمود UUID."""
    import app
    assert app._clean_uuid('') is None
    assert app._clean_uuid(None) is None
    assert app._clean_uuid('   ') is None


def test_valid_uuid_passes():
    import app
    assert app._clean_uuid('123E4567-E89B-12D3-A456-426614174000') == \
        '123e4567-e89b-12d3-a456-426614174000'


def test_arbitrary_text_is_refused_with_clear_message():
    """كلام عربي أو أي نص تاني: خطأ مفهوم مش رسالة PostgreSQL خام."""
    import app
    import pytest as _pt
    for bad in ('بليبللي', 'ahmed', '123', '123e4567-e89b-12d3-a456'):
        with _pt.raises(ValueError) as e:
            app._clean_uuid(bad)
        assert 'UUID' in str(e.value)
