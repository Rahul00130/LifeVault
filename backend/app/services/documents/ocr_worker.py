"""Windows Job Object child. Native recognizer inherits the resource boundary."""
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdf_worker import wait_for_job


def main():
    wait_for_job(sys.argv[3])
    executable = Path(sys.argv[4])
    arguments = sys.argv[5:]
    environment = {name: os.environ[name] for name in ("SYSTEMROOT", "WINDIR") if name in os.environ}
    environment["OMP_THREAD_LIMIT"] = "1"
    process = subprocess.Popen(
        [str(executable), *arguments], stdin=sys.stdin.buffer, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, cwd=executable.parent, env=environment,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    output = process.stdout.read(800001)
    if len(output) > 800000:
        process.kill()
        process.wait()
        raise SystemExit(1)
    if process.wait():
        raise SystemExit(1)
    sys.stdout.buffer.write(output)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError):
        raise SystemExit(1) from None
