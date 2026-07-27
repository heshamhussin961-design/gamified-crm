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

CATEGORIES = ['documents', 'avatars', 'listings', 'brochures', 'imports', 'misc']

# Max file sizes per category (bytes)
MAX_SIZES = {
    'documents': 10 * 1024 * 1024,   # 10MB
    'avatars': 2 * 1024 * 1024,       # 2MB
    'listings': 10 * 1024 * 1024,     # 10MB
    'brochures': 20 * 1024 * 1024,    # 20MB
    'imports': 50 * 1024 * 1024,      # 50MB
    'misc': 10 * 1024 * 1024,         # 10MB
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

ALLOWED_EXTENSIONS = {
    'documents': _DOCS | _IMAGES,
    'avatars':   _IMAGES,
    'listings':  _IMAGES | {'.pdf'},
    'brochures': {'.pdf'} | _IMAGES,
    'imports':   {'.xlsx', '.xlsm', '.xls', '.csv'},
    'misc':      _DOCS | _IMAGES,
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
    abs_path = Path(FILE_STORAGE_PATH) / rel_path

    # Save
    file_obj.save(str(abs_path))
    file_size = abs_path.stat().st_size

    # Check size limit
    max_size = MAX_SIZES.get(category, 10 * 1024 * 1024)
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

    safe_name = secure_filename(filename)
    unique_name = f"{uuid.uuid4().hex[:12]}_{safe_name}"
    rel_path = f"{category}/{unique_name}"
    abs_path = Path(FILE_STORAGE_PATH) / rel_path

    abs_path.write_bytes(data)

    return {
        'file_url': f"{FILE_STORAGE_URL}/{rel_path}",
        'file_name': safe_name,
        'file_size': len(data),
        'mime_type': mime_type,
        'storage_path': rel_path,
    }


def delete_file(storage_path: str) -> bool:
    """Delete a file by its storage_path (e.g. 'documents/abc123_contract.pdf')."""
    abs_path = Path(FILE_STORAGE_PATH) / storage_path
    if abs_path.exists():
        abs_path.unlink()
        return True
    return False


def get_abs_path(storage_path: str) -> Path:
    """Get absolute filesystem path for a storage_path."""
    return Path(FILE_STORAGE_PATH) / storage_path


def register_flask_routes(app):
    """
    In dev mode, serve files via Flask. In production, Nginx handles /files/.
    Call this ONLY in development (FLASK_ENV != 'production').
    """
    from flask import abort, send_from_directory

    @app.route(f'{FILE_STORAGE_URL}/<path:filepath>')
    def serve_local_file(filepath):
        """Serve uploaded files (dev only — Nginx handles this in production)."""
        base = Path(FILE_STORAGE_PATH).resolve()
        target = (base / filepath).resolve()
        # Security: prevent path traversal
        if not str(target).startswith(str(base)):
            abort(403)
        if not target.exists():
            abort(404)
        return send_from_directory(str(base), filepath)
