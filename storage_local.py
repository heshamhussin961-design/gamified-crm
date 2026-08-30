"""
storage_local.py — Local file storage for AlSaeb CRM (replaces Supabase Storage).

Files are stored on the VPS filesystem and served by Nginx (or Flask in dev).
Directory structure:
  FILE_STORAGE_PATH/
    documents/  — contracts, IDs, invoices
    avatars/    — employee profile photos
    listings/   — property images
    brochures/  — sales PDFs
    imports/    — uploaded Excel files (temporary)
    misc/       — everything else

URL pattern: FILE_STORAGE_URL/<category>/<filename>
  e.g. https://al-saeb-crm.online/files/documents/abc123.pdf
"""

import logging
import os
import re
import uuid
from pathlib import Path
from dotenv import load_dotenv

# Ensure environment variables are loaded
load_dotenv()

from werkzeug.utils import secure_filename

log = logging.getLogger(__name__)

FILE_STORAGE_PATH = os.getenv('FILE_STORAGE_PATH', 'uploads')
FILE_STORAGE_URL = os.getenv('FILE_STORAGE_URL', '/files')

CATEGORIES = ['documents', 'avatars', 'listings', 'brochures', 'imports', 'misc', 'chat_voice', 'chat_files']

# Max file sizes per category (bytes)
#
# ⚠️ الأرقام دي **مقيّدة بـ`MAX_CONTENT_LENGTH`** في app.py (١٠ ميجا).
# فلاسك بيرفض الطلب عند السقف ده قبل ما الكود يشوفه أصلاً.
#
# قبل كده كان مكتوب هنا ٢٠ ميجا للبروشورات و٥٠ للاستيراد — أرقام
# **مستحيل توصلها**، فالإعداد كان بيكدب على اللي بيقراه: حد مايرفع
# إكسل ١٥ ميجا وياخد رفض عام من غير ما يفهم إن السبب سقف تاني
# مكتوب في ملف تاني.
#
# لو احتجت ترفع واحدة منهم، لازم ترفع `MAX_CONTENT_LENGTH` معاها —
# وخلّي بالك إن ده بيوسّع سطح الحرمان من الخدمة على **كل** المسارات
# مش الرفع بس، لأن السقف ده عام.
MAX_SIZES = {
    'documents': 10 * 1024 * 1024,   # 10MB
    'avatars': 2 * 1024 * 1024,       # 2MB
    'listings': 10 * 1024 * 1024,     # 10MB
    'brochures': 10 * 1024 * 1024,    # 10MB (كان 20 — غير قابل للوصول)
    'imports': 10 * 1024 * 1024,      # 10MB (كان 50 — غير قابل للوصول)
    'misc': 10 * 1024 * 1024,         # 10MB
    'chat_voice': 8 * 1024 * 1024,    # 8MB — فويس نوت قصيرة، مش ملف صوتي كامل
    'chat_files': 10 * 1024 * 1024,   # 10MB — صور/ملفات الشات الداخلي
}

# ─────────────────────────────────────────────────────────────
#  الامتدادات المسموحة لكل فئة
# ─────────────────────────────────────────────────────────────
#  من غير القايمة دي أي موظف يقدر يرفع .html أو .svg — والملف
#  بيتقدّم من نفس دومين النظام، يعني XSS مخزّن بيسرق جلسات كل
#  اللي يفتحوه. الـ.svg خطر بالذات لأنه بيقبل <script> جوّاه
#  وبيتقدّم كصورة.
#
#  الفلترة هنا عن قصد — دي النقطة الوحيدة اللي كل الرفع بيعدّي
#  منها، فمستحيل مسار جديد ينسى الفحص.

_DOCS = {'.pdf', '.doc', '.docx', '.xls', '.xlsx', '.xlsm', '.csv',
         '.txt', '.ppt', '.pptx', '.zip', '.rar'}
_IMAGES = {'.jpg', '.jpeg', '.png', '.webp', '.gif', '.heic'}
_AUDIO = {'.webm', '.ogg', '.oga', '.mp3', '.wav', '.m4a', '.aac'}

ALLOWED_EXTENSIONS = {
    'documents': _DOCS | _IMAGES,
    'avatars':   _IMAGES,
    'listings':  _IMAGES | {'.pdf'},
    'brochures': {'.pdf'} | _IMAGES,
    'imports':   {'.xlsx', '.xlsm', '.xls', '.csv'},
    'misc':      _DOCS | _IMAGES,
    'chat_voice': _AUDIO,
    'chat_files': _DOCS | _IMAGES,
}

# ممنوعة في كل الفئات مهما كانت الإعدادات — تنفيذ كود أو HTML
BLOCKED_EXTENSIONS = {
    '.html', '.htm', '.xhtml', '.svg', '.xml', '.js', '.mjs', '.php',
    '.phtml', '.py', '.rb', '.sh', '.bash', '.exe', '.dll', '.bat',
    '.cmd', '.com', '.jar', '.jsp', '.asp', '.aspx', '.cgi', '.pl',
    '.htaccess', '.swf',
}


class UnsafeFileType(ValueError):
    """امتداد مرفوض — الرسالة بتتعرض للمستخدم."""


def _safe_name(filename):
    """
    اسم ملف آمن **مع الحفاظ على الامتداد**.

    ⚠️ `secure_filename` لوحدها بتمسح الحروف غير اللاتينية، فاسم زي
    `الهوية.pdf` بيبقى `pdf` — من غير نقطة ولا امتداد. والملف بعد
    كده بيتقدّم من غير نوع، فالمتصفح بيفتح صفحة بيضا بدل ما يعرضه.
    عشان كده بنفصل الامتداد ونركّبه تاني بعد التنظيف.
    """
    name = filename or 'unnamed'
    ext = ''
    if '.' in name:
        base, _, ext = name.rpartition('.')
        ext = '.' + re.sub(r'[^A-Za-z0-9]', '', ext).lower()[:10]
    else:
        base = name

    clean = secure_filename(base)
    # الاسم كله عربي؟ التنظيف بيرجّع فاضي — نستخدم بديل مفهوم
    if not clean:
        clean = 'file'
    return (clean[:80] + ext) if ext else clean[:80]


def _check_extension(filename, category):
    """
    بيرمي UnsafeFileType لو الامتداد مرفوض.

    بيفحص **كل** الامتدادات مش الأخير بس: ملف اسمه
    `x.php.jpg` ممكن يتنفّذ على بعض إعدادات الخوادم.
    """
    name = (filename or '').lower()
    parts = ['.' + p for p in name.split('.')[1:]]
    if not parts:
        raise UnsafeFileType('الملف لازم يكون ليه امتداد')
    for p in parts:
        if p in BLOCKED_EXTENSIONS:
            raise UnsafeFileType(f'نوع الملف {p} ممنوع لأسباب أمنية')
    allowed = ALLOWED_EXTENSIONS.get(category, _DOCS | _IMAGES)
    if parts[-1] not in allowed:
        raise UnsafeFileType(
            f'نوع الملف {parts[-1]} غير مسموح هنا. المسموح: '
            + '، '.join(sorted(allowed))
        )


def init_storage():
    """Create storage directories if they don't exist."""
    base = Path(FILE_STORAGE_PATH)
    base.mkdir(parents=True, exist_ok=True)
    for cat in CATEGORIES:
        (base / cat).mkdir(exist_ok=True)
    log.info('File storage initialized at %s', base.resolve())


def save_file(file_obj, category: str = 'misc', custom_name: str = None) -> dict:
    """
    Save an uploaded file (werkzeug FileStorage) to local disk.

    Returns:
      {
        'file_url': '/files/documents/abc123_contract.pdf',
        'file_name': 'contract.pdf',
        'file_size': 12345,
        'mime_type': 'application/pdf',
        'storage_path': 'documents/abc123_contract.pdf'
      }
    """
    if category not in CATEGORIES:
        category = 'misc'

    # الفحص قبل أي كتابة على القرص
    _check_extension(file_obj.filename, category)

    original_name = _safe_name(file_obj.filename or 'unnamed')
    if custom_name:
        _check_extension(custom_name, category)
        original_name = _safe_name(custom_name)

    # Prefix with UUID to avoid collisions
    unique_name = f"{uuid.uuid4().hex[:12]}_{original_name}"
    rel_path = f"{category}/{unique_name}"
    # الاسم متنضّف خلاص فمفيش `..` ممكنة هنا — بس بيعدّي على نفس
    # الفحص عشان قاعدة الاحتواء تبقى واحدة لكل كتابة على القرص.
    abs_path = _resolve_inside(rel_path)

    # ⚠️ الحجم كان بيتفحص **بعد** الكتابة: الملف بيتكتب كامل على
    # القرص، بعدين بيتقاس، بعدين بيتمسح لو كبير. يعني رفعة ٥٠ ميجا
    # مرفوضة كانت بتكتب ٥٠ ميجا على القرص الأول — وده مصرف I/O
    # ومساحة مؤقتة على حاجة إحنا رافضينها أصلاً.
    #
    # `seek/tell` بيقيس من غير قراية المحتوى، وقبل أي كتابة.
    max_size = MAX_SIZES.get(category, 10 * 1024 * 1024)
    file_size = None
    try:
        stream = file_obj.stream
        pos = stream.tell()
        stream.seek(0, os.SEEK_END)
        file_size = stream.tell() - pos
        stream.seek(pos)
    except (AttributeError, OSError, ValueError):
        # مجرى مش قابل للتنقّل — بنقع على الفحص بعد الكتابة تحت
        file_size = None

    if file_size is not None and file_size > max_size:
        raise ValueError(f'File too large ({file_size} bytes, max {max_size})')

    # Save
    file_obj.save(str(abs_path))
    file_size = abs_path.stat().st_size

    # شبكة أمان للمجاري اللي مقدرناش نقيسها قبل الكتابة
    if file_size > max_size:
        abs_path.unlink(missing_ok=True)
        raise ValueError(f'File too large ({file_size} bytes, max {max_size})')

    url = f"{FILE_STORAGE_URL}/{rel_path}"

    return {
        'file_url': url,
        'file_name': original_name,
        'file_size': file_size,
        'mime_type': file_obj.content_type or 'application/octet-stream',
        'storage_path': rel_path,
    }


def save_bytes(data: bytes, filename: str, category: str = 'misc',
               mime_type: str = 'application/octet-stream') -> dict:
    """Save raw bytes to local disk. Returns same dict as save_file()."""
    if category not in CATEGORIES:
        category = 'misc'

    # ⚠️ الدالة دي كانت **بتتخطى فحص الامتداد بالكامل**.
    #
    # `save_file` بتعدّي على `_check_extension` (والتعليق فوقها
    # بيقول «دي النقطة الوحيدة اللي كل الرفع بيعدّي منها، فمستحيل
    # مسار جديد ينسى الفحص») — بس فيه **نقطة تانية**، وهي دي،
    # وماكانتش بتفحص حاجة. يعني `.html` أو `.svg` كانوا بيتكتبوا
    # على القرص عادي، وبيتقدّموا من نفس دومين النظام = XSS مخزّن.
    #
    # مفيش غير نداء واحد دلوقتي (سكربت الهجرة، بأسماء ملفات جاية
    # من Supabase Storage) — بس الفحص هنا هو اللي بيخلّي الادعاء
    # اللي فوق `_check_extension` صحيح فعلاً.
    _check_extension(filename, category)

    # ⚠️ `secure_filename` لوحدها بتمسح الحروف غير اللاتينية، فاسم
    # زي `الهوية.pdf` بيبقى `pdf` من غير امتداد. `_safe_name`
    # بتفصل الامتداد وتركّبه تاني — نفس اللي `save_file` بتعمله.
    safe_name = _safe_name(filename)
    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    rel_path = f"{category}/{unique_name}"
    abs_path = _resolve_inside(rel_path)

    abs_path.write_bytes(data)

    return {
        'file_url': f"{FILE_STORAGE_URL}/{rel_path}",
        'file_name': safe_name,
        'file_size': len(data),
        'mime_type': mime_type,
        'storage_path': rel_path,
    }


# ─────────────────────────────────────────────────────────────
#  احتواء المسار
# ─────────────────────────────────────────────────────────────
#  ⚠️ `delete_file` و`get_abs_path` كانوا بيعملوا
#  `Path(FILE_STORAGE_PATH) / storage_path` من غير أي فحص.
#
#  `Path('/app/uploads') / '../../etc/passwd'` بيطلع بره المجلد.
#  مفيش نداء عليهم دلوقتي، فمفيش ثغرة **حالية** — بس دالة اسمها
#  `delete_file` بتاخد نص وبتمسح أي حاجة على القرص هي فخ منصوب
#  لأول مسار يستخدمها بمُدخل من المستخدم.
#
#  الفحص بعد `resolve()` عشان يشمل الروابط الرمزية كمان، مش بس
#  الـ`..` النصية.

class UnsafePath(ValueError):
    """مسار بيطلع بره مجلد التخزين."""


def _resolve_inside(storage_path: str) -> Path:
    """المسار المطلق، بعد التأكد إنه **جوه** مجلد التخزين."""
    base = Path(FILE_STORAGE_PATH).resolve()
    target = (base / storage_path).resolve()
    if target != base and not target.is_relative_to(base):
        raise UnsafePath(f'مسار خارج مجلد التخزين: {storage_path!r}')
    return target


def delete_file(storage_path: str) -> bool:
    """Delete a file by its storage_path (e.g. 'documents/abc123_contract.pdf')."""
    abs_path = _resolve_inside(storage_path)
    if abs_path.is_file():
        abs_path.unlink()
        return True
    return False


def get_abs_path(storage_path: str) -> Path:
    """Get absolute filesystem path for a storage_path."""
    return _resolve_inside(storage_path)


def register_flask_routes(app):
    """
    In dev mode, serve files via Flask. In production, Nginx handles /files/.
    Call this ONLY in development (FLASK_ENV != 'production').
    """
    from flask import abort, send_from_directory

    @app.route(f'{FILE_STORAGE_URL}/<path:filepath>')
    def serve_local_file(filepath):
        """Serve uploaded files (dev only — Nginx handles this in production)."""
        # ⚠️ كان الفحص `str(target).startswith(str(base))` — والمقارنة
        # النصية دي بتعدّي `/app/uploads-evil` لأنه بيبدأ بـ
        # `/app/uploads`. `_resolve_inside` بتقارن أجزاء المسار مش
        # حروفه، فالمجلد المجاور بيترفض.
        try:
            target = _resolve_inside(filepath)
        except UnsafePath:
            abort(403)
        if not target.is_file():
            abort(404)
        return send_from_directory(str(Path(FILE_STORAGE_PATH).resolve()),
                                   filepath)
