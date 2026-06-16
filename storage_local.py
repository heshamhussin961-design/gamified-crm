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

    original_name = secure_filename(file_obj.filename or 'unnamed')
    if custom_name:
        original_name = secure_filename(custom_name)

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
