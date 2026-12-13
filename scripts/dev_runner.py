"""Run native development processes from a single Windows terminal."""

import os
from argparse import ArgumentParser
import signal
import subprocess
import sys
from pathlib import Path
from time import sleep

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--ocr", action="store_true", help="Start the OCR worker with the frontend and API")
    parser.add_argument("--reminders", action="store_true", help="Start the reminder scheduler and email worker")
    args = parser.parse_args()
    signal.signal(signal.SIGBREAK, signal.default_int_handler)
    frontend = ROOT / "frontend"
    vite = frontend / "node_modules" / "vite" / "bin" / "vite.js"
    if not vite.is_file():
        print("Run scripts/setup.ps1 to install frontend dependencies.", file=sys.stderr)
        return 1

    backend = ROOT / "backend"
    commands = (
        ([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
          "--port", "8000", "--no-proxy-headers", "--no-access-log", "--no-server-header"], backend),
        (["node", str(vite), "--strictPort"], frontend),
    )
    if args.ocr:
        commands += (([sys.executable, "-m", "app.workers.ocr"], backend),)
    if args.reminders:
        commands += tuple(([sys.executable, "-m", "app.workers.reminders", mode], backend)
                          for mode in ("schedule", "delivery"))
    runtime_env = {key: value for key, value in os.environ.items()
                   if key.upper() != "MIGRATION_DATABASE_URL"}
    runtime_env["SERVICE_PROFILE"] = "native"
    children = []
    try:
        for command, directory in commands:
            children.append(subprocess.Popen(
                command, cwd=directory, env=runtime_env,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            ))
        print("Frontend: http://127.0.0.1:5173 | Backend: http://127.0.0.1:8000", flush=True)
        while all(child.poll() is None for child in children):
            sleep(0.25)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for child in children:
            if child.poll() is None:
                try:
                    child.send_signal(signal.CTRL_BREAK_EVENT)
                except OSError:
                    child.terminate()
        for child in children:
            try:
                child.wait(timeout=25 if args.ocr or args.reminders else 5)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait()


if __name__ == "__main__":
    sys.exit(main())
