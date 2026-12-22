"""Private atomic ciphertext publication and verified plaintext staging."""
import os
import tempfile
import stat
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID

from app.services.storage.local import LocalObjectStore, is_redirected
from .keys import private_directories


class EncryptedStore:
    def __init__(self, root: Path):
        self.objects = LocalObjectStore(root / "encrypted")
        self.staging = root / "encryption-stage"
        self.plaintext = root / "verified-plaintext"
        self.incoming = root / "incoming-plaintext"

    def prepare(self):
        paths = (self.objects.root, self.staging, self.plaintext, self.incoming)
        private_directories([(path, not path.exists()) for path in paths])

    @contextmanager
    def create(self, object_id: UUID):
        self.objects._object_path(object_id)
        descriptor, raw = tempfile.mkstemp(prefix="cipher-", dir=LocalObjectStore(self.staging)._checked_root())
        staged = Path(raw)
        try:
            with os.fdopen(descriptor, "wb") as file:
                yield file, staged
        finally:
            staged.unlink(missing_ok=True)

    def publish(self, object_id: UUID, staged: Path):
        destination = self.objects._object_path(object_id)
        if staged.parent != self.staging or not staged.name.startswith("cipher-"):
            raise ValueError("Invalid ciphertext staging source")
        info = staged.lstat()
        if is_redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Invalid ciphertext staging source")
        # The private directories share a filesystem. Windows rename has no-replace semantics.
        os.rename(staged, destination)

    def open(self, object_id: UUID):
        return self.objects._existing_object(object_id).open("rb")

    def stage_plaintext(self):
        root = LocalObjectStore(self.plaintext)._checked_root()
        return tempfile.TemporaryFile(dir=root, mode="w+b", prefix="verified-")
