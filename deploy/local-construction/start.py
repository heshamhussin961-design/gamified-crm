"""Start the installed Windows instance using only its own services and settings."""
import json
import logging
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".local-crm"
BIN = STATE / "bin"
PY = STATE / "venv/Scripts/python.exe"
URL = "http://127.0.0.1:18480"
PEER = "127.0.0.1"
FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def environment(section):
    keep = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP",
            "USERPROFILE", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "COMPUTERNAME",
            "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "HOMEDRIVE", "HOMEPATH")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHON_DOTENV_DISABLED="1",
               NO_PROXY="localhost,127.0.0.1", PGCLIENTENCODING="UTF8")
    return env | json.loads((STATE / "settings.json").read_text(encoding="utf8"))[section]


def start(name, cmd, section, cwd=ROOT):
    with (STATE / "logs" / (name + ".log")).open("ab") as log:
        return subprocess.Popen(cmd, cwd=cwd, env=environment(section), stdin=subprocess.DEVNULL,
                                stdout=log, stderr=log, creationflags=FLAGS, close_fds=True)


def listening(port):
    try:
        with socket.create_connection((PEER, port), timeout=0.4):
            return True
    except OSError as exc:
        logging.debug("Service on port %s not listening yet (%s)", port, type(exc).__name__)
        return False


def wait_for(check, label, process=None, timeout=60):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if check():
            return
        if process and process.poll() is not None:
            raise RuntimeError(label + " exited. See .local-crm/logs")
        time.sleep(0.4)
    raise RuntimeError(label + " is not ready. See .local-crm/logs")


def http_ok(path, *, identity=False):
    try:
        with OPENER.open(URL + path, timeout=3) as result:
            return result.status == 200 and (not identity or json.load(result)["branding"]["company_name"] == "الصائب Construction")
    except (OSError, ValueError, KeyError) as exc:
        logging.debug("Startup check for %s failed (%s)", path, type(exc).__name__)
        return False


def launch():
    pg = BIN / "pgsql/bin/pg_ctl.exe"
    if not listening(18484):
        subprocess.run([pg, "start", "-D", STATE / "pgdata", "-l", STATE / "logs/postgres.log", "-w"],
                       check=True, creationflags=FLAGS, env=environment("base"))
    auth = [BIN / "auth.exe"]
    rest = [BIN / "postgrest.exe"]
    app = [PY, "-m", "waitress", "--listen=127.0.0.1:18481", "--threads=8", "app:app"]
    edge = [BIN / "nginx/nginx.exe", "-p", (BIN / "nginx").as_posix() + "/", "-c", "conf/nginx.conf"]
    for label, port, cmd, section in (("auth", 18482, auth, "auth"), ("postgrest", 18483, rest, "rest"),
                                      ("app", 18481, app, "app"), ("edge", 18480, edge, "base")):
        if not listening(port):
            proc = start(label, cmd, section, BIN / "nginx" if label == "edge" else ROOT)
            wait_for(lambda port=port: listening(port), label, proc)
    wait_for(lambda: http_ok("/api/config", identity=True) and http_ok("/auth/v1/health") and http_ok("/api/health/deep"), "Local CRM")
    # The worker owns an OS file lock; a second launch exits without consuming jobs.
    start("worker", [PY, Path(__file__).with_name("worker.py")], "app")


if __name__ == "__main__":
    import msvcrt
    with (STATE / "startup.lock").open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        launch()
    if "--no-browser" not in sys.argv:
        webbrowser.open(URL + "/app/")
