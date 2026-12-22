"""One owner-only supervisor for local LifeVault and the independent demo."""
import importlib.util
import json
import msvcrt
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
from urllib.request import build_opener, ProxyHandler

from local_workspace import (BASE, BACKEND, CONTROL, DEMO, ORIGIN, PROJECT, PYTHON,
                             clean_env, environment, private, setup_demo, stop_demo)

STATUS = CONTROL / "status"
STOP = CONTROL / "stop"
LOCK = CONTROL / "runner.lock"
HTTP = build_opener(ProxyHandler({}))


def status_io(operation):
    # Windows readers and antivirus can briefly block the status file rename.
    for attempt in range(60):
        try:
            return operation()
        except (FileNotFoundError, PermissionError):
            if attempt == 59:
                raise
            time.sleep(0.05)


def report(message):
    tmp = CONTROL / "pending"
    tmp.write_text(message, encoding="utf8")
    status_io(lambda: tmp.replace(STATUS))


def active():
    with LOCK.open("a+b") as lock:
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            return True
        msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
        return False


def verify_prerequisites():
    for name in ("fastapi","uvicorn","sqlalchemy","psycopg","alembic","cryptography","apscheduler","PIL","pypdf","cv2","argon2","jwt","pyotp","httpx"):
        if importlib.util.find_spec(name) is None:
            raise RuntimeError("Missing dependency " + name)
    if not shutil.which("node") or not (PROJECT / "frontend/node_modules/vite/bin/vite.js").is_file():
        raise RuntimeError("Missing Node.js or Vite")
    for port in (5173,8000):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
            sock.bind(("127.0.0.1",port))


def ready(url):
    try:
        with HTTP.open(url,timeout=18) as response:
            return json.load(response).get("status") == "ready"
    except (OSError,ValueError):
        return False


def frontend_ready():
    if not ready(ORIGIN + "/api/v1/ready"):
        return False
    try:
        with HTTP.open(ORIGIN + "/api/v1/auth/csrf", timeout=15) as response:
            if len(json.load(response).get("csrf", "")) != 43:
                return False
        with HTTP.open(ORIGIN + "/login", timeout=15) as page:
            return page.status == 200 and b'id="root"' in page.read()
    except (OSError, ValueError):
        return False


def run(demo):
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError
    from app.core.database import postgres_engine, check_database
    from app.core.settings import Settings
    from app.core.auth_settings import AuthSettings
    from app.services.auth.security import Crypto
    from app.services.encryption.keys import WindowsKeys
    from app.services.encryption.recovery import recovery_verified

    children = []
    phase = "checking dependencies and loopback ports"
    failure = None
    with LOCK.open("a+b") as lock:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            STOP.unlink(missing_ok=True)
            report(phase)
            try:
                verify_prerequisites()
            except OSError:
                phase = "binding 5173 or 8000. A different process is using an application port"
                raise
            if demo:
                phase = "preparing the isolated demo database and sample files"
                report(phase)
                setup_demo()
            env = environment(demo)
            os.environ.update(env)
            phase = "checking local PostgreSQL, authentication and storage"
            report(phase)
            cfg = Settings()
            auth = AuthSettings()
            if auth.smtp_host or auth.web_origin != ORIGIN or auth.mail_directory != (DEMO / "auth-mail" if demo else CONTROL / "mail"):
                raise RuntimeError("Local mail required")
            Crypto(auth)
            private(auth.mail_directory)
            if not demo and not recovery_verified(WindowsKeys(cfg.document_key_root)):
                raise RuntimeError("Local registry recovery verification required")
            url = cfg.database_url.get_secret_value()
            check_database(url, verify_native_role=True)
            engine = postgres_engine(url, pooled=True, statement_timeout_ms=15000)
            with engine.connect() as db:
                if not db.scalar(text("select row_security_active('lifevault.user_roles') and exists (select 1 from lifevault.notification_channels where code='in_app')")):
                    raise RuntimeError("Database policy or references unavailable")
            phase = "starting API on 127.0.0.1:8000"
            report(phase)
            def wait_until(label, probe):
                nonlocal phase
                phase = label
                report(label)
                deadline = time.monotonic() + 135
                while not STOP.exists():
                    for name, child in children:
                        if child.poll() is not None:
                            phase = f"{name} exited with code {child.returncode}"
                            raise RuntimeError(phase)
                    try:
                        if probe():
                            return
                    except OperationalError as exc:
                        code = getattr(exc.orig, "sqlstate", None)
                        if code and not (code.startswith("08") or code in ("57014","57P03","53300")):
                            raise
                        report(label + " (retrying transient PostgreSQL connection)")
                    if time.monotonic() >= deadline:
                        raise TimeoutError(label)
                    time.sleep(2)
                raise InterruptedError()

            def worker_ready(group, key):
                with engine.connect() as db:
                    return db.scalar(text("""SELECT EXISTS (SELECT 1 FROM pg_locks
                        WHERE database=(SELECT oid FROM pg_database WHERE datname=current_database())
                        AND locktype='advisory' AND granted AND classid=:grp AND objid=:key
                        AND objsubid=:kind)"""), {"grp": group, "key": key, "kind": 2 if group else 1})
            def spawn(name,cmd,cwd,variables):
                children.append((name,subprocess.Popen(cmd,cwd=cwd,env=variables,
                    creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)))
            spawn("API",[PYTHON,"-m","uvicorn","app.main:app","--host","127.0.0.1","--port","8000",
                         "--no-proxy-headers","--no-access-log","--no-server-header"],BACKEND,env)
            wait_until("checking backend readiness",lambda: ready("http://127.0.0.1:8000/api/v1/ready"))
            for mode in ("schedule","delivery"):
                spawn(mode,[PYTHON,"-m","app.workers.reminders",mode],BACKEND,env)
                wait_until("starting reminder " + mode, lambda: worker_ready(202609, 9 if mode == "schedule" else 10))
            if demo:
                spawn("PDF worker",[PYTHON,"-m","app.workers.ocr"],BACKEND,env)
                wait_until("starting the PDF text worker",lambda: worker_ready(0,607127))
            engine.dispose()
            front = PROJECT/"frontend"
            spawn("Vite",["node",front/"node_modules/vite/bin/vite.js","--host","127.0.0.1","--strictPort","--port","5173"],
                  front,clean_env() | {"VITE_LIFEVAULT_MODE":cfg.local_mode,"LIFEVAULT_BACKEND_ORIGIN":"http://127.0.0.1:8000"})
            wait_until("checking Vite, login page and authentication proxy", frontend_ready)
            report("Ready: " + cfg.local_mode + " " + ORIGIN)
            while not STOP.exists():
                for name,child in children:
                    if child.poll() is not None:
                        phase = name + " exited"
                        raise RuntimeError(phase)
                time.sleep(1)
        except InterruptedError:
            pass
        except Exception as exc:
            failure = "Stopped while " + phase + " (" + type(exc).__name__ + ")"
        finally:
            report("Stopping services")
            for _,child in children:
                if child.poll() is None:
                    try:
                        child.send_signal(signal.CTRL_BREAK_EVENT)
                    except OSError:
                        child.terminate()
            for _,child in children:
                try:
                    child.wait(20)
                except subprocess.TimeoutExpired:
                    child.terminate()
                    child.wait(10)
            if demo and phase != "checking dependencies and loopback ports":
                try:
                    stop_demo()
                except Exception:
                    failure = "Stopped with demo cluster shutdown error"
            report(failure or "Stopped")
    return int(bool(failure))


def main():
    private(CONTROL)
    action = sys.argv[1]
    demo = "--demo" in sys.argv
    if action == "run":
        return run(demo)
    if action == "stop":
        if active():
            STOP.touch()
            for _ in range(180):
                if not active():
                    break
                time.sleep(1)
            else:
                raise SystemExit("Shutdown still in progress. Check local-control/status.")
        print("LifeVault stopped.")
        return 0
    if active():
        previous = None
        for _ in range(720):
            state = status_io(STATUS.read_text)
            if state.startswith(("Ready:", "Stop")) or not active():
                break
            if state != previous:
                print(state, flush=True)
                previous = state
            time.sleep(1)
        else:
            raise SystemExit("Startup still pending. Check local-control/status.")
        if not active() or state.startswith("Stop"):
            raise SystemExit("LifeVault stopped or is shutting down. " + state)
        wanted = "demo" if demo else "personal"
        if not state.startswith("Ready: " + wanted + " "):
            print(state)
            raise SystemExit(r"Run .\scripts\stop-dev.ps1 before switching workspaces.")
        if not frontend_ready():
            raise SystemExit("The supervisor is running but the login proxy is not ready. Stop and restart LifeVault.")
        print(state)
        if demo:
            print(r"Demo only. Sign in as demo@example.invalid. Copy password with .\scripts\demo-login.ps1")
        return 0
    report("Starting LifeVault")
    info = subprocess.STARTUPINFO()
    info.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    info.wShowWindow = subprocess.SW_HIDE
    process = subprocess.Popen([PYTHON,Path(__file__).resolve(),"run"]+(["--demo"] if demo else []),
        cwd=PROJECT,env=clean_env(),startupinfo=info,creationflags=subprocess.CREATE_NEW_CONSOLE,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    last = ""
    for _ in range(720):
        message = status_io(STATUS.read_text)
        if message != last:
            print(message,flush=True)
            last = message
        if message.startswith("Ready:"):
            if demo:
                print("Demo only. Sign in as demo@example.invalid. Copy password with .\\scripts\\demo-login.ps1")
            return 0
        if process.poll() is not None:
            return 1
        time.sleep(1)
    raise SystemExit("Startup still pending. Check local-control/status.")


if __name__ == "__main__":
    sys.exit(main())
