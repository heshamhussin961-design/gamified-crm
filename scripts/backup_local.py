"""نسخ احتياطي للتخزين المحلي (Dual-DB mode) — AlSaeb CRM.

يعمل نسخة احتياطية كاملة في أرشيف واحد timestamped:
  1. ملفات التخزين المحلي  (FILE_STORAGE_PATH — documents/avatars/listings/...)
  2. قاعدة بيانات PostgreSQL المحلية (pg_dump من LOCAL_PG_DSN)

ده البديل المناسب بعد التحوّل من Supabase Storage للتخزين المحلي على الـ VPS.
سكربت `backup_storage.py` القديم بيغطّي Supabase Storage بس؛ ده بيغطّي الإعداد المحلي.

الاستخدام:
    python scripts/backup_local.py
    python scripts/backup_local.py --out /var/backups/alsaeb
    python scripts/backup_local.py --keep 14          # امسح النسخ الأقدم من 14 يوم
    python scripts/backup_local.py --no-db            # ملفات بس (من غير pg_dump)
    python scripts/backup_local.py --no-files         # DB بس

متغيرات البيئة (من .env):
    FILE_STORAGE_PATH   مسار الملفات المحلية   (default: uploads)
    LOCAL_PG_DSN        وصلة PostgreSQL المحلية  (مطلوبة للـ DB dump)
    BACKUP_OUTPUT_DIR   مجلد الإخراج            (default: ./backups)

مثال cron (يومياً 3 صباحاً مع الاحتفاظ بـ 14 نسخة):
    0 3 * * * cd /opt/alsaeb && /opt/alsaeb/.venv/bin/python scripts/backup_local.py --keep 14 >> /var/log/alsaeb-backup.log 2>&1
"""

from __future__ import annotations

import argparse
import datetime as dt
import logging
import os
import pathlib
import shutil
import subprocess
import sys
import tarfile

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("backup_local")

FILE_STORAGE_PATH = os.getenv("FILE_STORAGE_PATH", "uploads")
LOCAL_PG_DSN = os.getenv("LOCAL_PG_DSN", "")
DEFAULT_OUT = os.getenv("BACKUP_OUTPUT_DIR", "./backups")


def _stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def dump_database(work_dir: pathlib.Path) -> pathlib.Path | None:
    """يشغّل pg_dump على الـ DSN المحلي ويحفظ الناتج. بيرجع المسار أو None."""
    if not LOCAL_PG_DSN:
        log.warning("LOCAL_PG_DSN غير مضبوط — بيتم تخطّي نسخ قاعدة البيانات.")
        return None
    if not shutil.which("pg_dump"):
        log.error("pg_dump غير متوفّر في الـ PATH — ثبّت postgresql-client أو استخدم --no-db.")
        return None

    out_sql = work_dir / "database.sql"
    log.info("جاري عمل pg_dump لقاعدة البيانات...")
    try:
        with open(out_sql, "wb") as fh:
            subprocess.run(
                ["pg_dump", "--no-owner", "--no-privileges", "--clean", "--if-exists", LOCAL_PG_DSN],
                stdout=fh,
                stderr=subprocess.PIPE,
                check=True,
            )
    except subprocess.CalledProcessError as e:
        log.error("فشل pg_dump: %s", (e.stderr or b"").decode(errors="replace")[:500])
        return None
    log.info("تم نسخ قاعدة البيانات (%.1f KB).", out_sql.stat().st_size / 1024)
    return out_sql


def collect_files(work_dir: pathlib.Path) -> pathlib.Path | None:
    """ينسخ شجرة ملفات التخزين المحلي داخل مجلّد العمل. بيرجع المسار أو None."""
    src = pathlib.Path(FILE_STORAGE_PATH)
    if not src.exists():
        log.warning("مجلد التخزين غير موجود: %s — بيتم تخطّي الملفات.", src)
        return None
    dest = work_dir / "files"
    log.info("جاري نسخ الملفات من %s ...", src)
    shutil.copytree(src, dest, dirs_exist_ok=True)
    count = sum(1 for _ in dest.rglob("*") if _.is_file())
    log.info("تم تجميع %d ملف.", count)
    return dest


def rotate(out_dir: pathlib.Path, keep_days: int) -> None:
    """يمسح أرشيفات backup الأقدم من keep_days."""
    if keep_days <= 0:
        return
    cutoff = dt.datetime.now() - dt.timedelta(days=keep_days)
    removed = 0
    for f in out_dir.glob("alsaeb_backup_*.tar.gz"):
        if dt.datetime.fromtimestamp(f.stat().st_mtime) < cutoff:
            f.unlink()
            removed += 1
    if removed:
        log.info("تم حذف %d نسخة قديمة (أقدم من %d يوم).", removed, keep_days)


def main() -> int:
    ap = argparse.ArgumentParser(description="نسخ احتياطي للتخزين المحلي + PostgreSQL")
    ap.add_argument("--out", default=DEFAULT_OUT, help="مجلد الإخراج")
    ap.add_argument("--keep", type=int, default=0, help="احتفظ بالنسخ لآخر N يوم (0 = بدون حذف)")
    ap.add_argument("--no-db", action="store_true", help="تخطّي نسخ قاعدة البيانات")
    ap.add_argument("--no-files", action="store_true", help="تخطّي نسخ الملفات")
    args = ap.parse_args()

    out_dir = pathlib.Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    stamp = _stamp()
    work_dir = out_dir / f"_staging_{stamp}"
    work_dir.mkdir(parents=True, exist_ok=True)

    have_something = False
    try:
        if not args.no_db:
            if dump_database(work_dir):
                have_something = True
        if not args.no_files:
            if collect_files(work_dir):
                have_something = True

        if not have_something:
            log.error("مفيش حاجة اتنسخت — اتأكد من LOCAL_PG_DSN و FILE_STORAGE_PATH.")
            return 1

        archive = out_dir / f"alsaeb_backup_{stamp}.tar.gz"
        log.info("جاري ضغط الأرشيف...")
        with tarfile.open(archive, "w:gz") as tar:
            for item in work_dir.iterdir():
                tar.add(item, arcname=item.name)
        log.info("✅ تمّ النسخ الاحتياطي: %s (%.1f MB)", archive, archive.stat().st_size / 1024 / 1024)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    rotate(out_dir, args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
