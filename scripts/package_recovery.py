"""Produce a source-only handoff. User data, credentials and installed tools are excluded."""
from hashlib import sha256
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import stat

ROOT = Path(__file__).resolve().parents[1]


def package():
    files = {
        "backend/requirements.txt", "backend/alembic.ini", "backend/alembic/env.py",
        "scripts/snapshot.ps1", "docs/ACTIVATION_GATE.md", "docs/RECOVERY_HANDOFF.md",
        "docs/OPERATIONS_RELEASE.md", "docs/RELEASE_RECHECK.md", "docs/RELEASE_ACCEPTANCE.md",
        "docs/FINAL_ACCEPTANCE_TESTS.md", "infrastructure/production.env.example",
        "infrastructure/nginx/production.conf.example",
    }
    for folder in ("backend/app", "backend/alembic/versions"):
        files.update(p.relative_to(ROOT).as_posix() for p in (ROOT / folder).rglob("*.py")
                     if "__pycache__" not in p.parts)
    content = {}
    for name in sorted(files):
        path = ROOT / name
        if (not path.is_file() or path.resolve() != path or path.stat().st_nlink != 1
                or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise RuntimeError("Unexpected recovery source")
        content[name] = path.read_bytes()
    manifest = "".join(f"{sha256(data).hexdigest()}  {name}\n" for name, data in content.items())
    destination = ROOT / ".cache" / ("LifeVault-recovery-" + sha256(manifest.encode()).hexdigest()[:16] + ".zip")
    destination.parent.mkdir(exist_ok=True)
    if destination.resolve() != destination:
        raise RuntimeError("Unexpected output path")
    content["SHA256SUMS"] = manifest.encode()
    if not destination.exists():
        with ZipFile(destination, "x", compression=ZIP_DEFLATED) as archive:
            for name, data in content.items():
                archive.writestr(name, data)
    with ZipFile(destination) as archive:
        if archive.namelist() != list(content) or any(archive.read(k) != v for k, v in content.items()):
            raise RuntimeError("Recovery package verification failed")
    print(destination.name, len(content), sha256(destination.read_bytes()).hexdigest())


if __name__ == "__main__":
    package()
