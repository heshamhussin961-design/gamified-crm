"""Run one copy of the original company worker for this local installation."""
import errno
import logging
import msvcrt
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root))
if __name__ == "__main__":
    with (root / ".local-crm/worker.lock").open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            logging.info("Local construction worker lock is already held")
            sys.exit(0)
        from company_worker_service import main
        main()
