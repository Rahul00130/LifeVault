"""Private, opaque object storage. Callers own authorization and encryption."""

import os
import stat
from pathlib import Path
from uuid import UUID, uuid4


def is_redirected(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


class LocalObjectStore:
    def __init__(self, root: Path) -> None:
        if not root.is_absolute() or ".." in root.parts:
            raise ValueError("Storage root must be absolute and normalized")
        self.root = root

    def _checked_root(self, *, create: bool = False) -> Path:
        for path in (*reversed(self.root.parents), self.root):
            try:
                info = path.lstat()
            except FileNotFoundError:
                if not create:
                    raise
                path.mkdir(mode=0o700, exist_ok=True)
                info = path.lstat()
            if is_redirected(info) or not stat.S_ISDIR(info.st_mode):
                raise ValueError("Storage path must use ordinary directories")
        return self.root

    def prepare(self) -> None:
        self._checked_root(create=True)

    def _object_path(self, object_id: UUID) -> Path:
        if not isinstance(object_id, UUID) or object_id.version != 4:
            raise ValueError("Invalid storage object identifier")
        return self._checked_root() / object_id.hex

    def put(self, payload: bytes) -> UUID:
        object_id = uuid4()
        path = self._object_path(object_id)
        with path.open("xb") as target:
            try:
                target.write(payload)
                target.flush()
            except BaseException:
                target.close()
                path.unlink(missing_ok=True)
                raise
        return object_id

    def _existing_object(self, object_id: UUID) -> Path:
        path = self._object_path(object_id)
        info = path.lstat()
        if is_redirected(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Object must be a regular private file")
        return path

    def read(self, object_id: UUID) -> bytes:
        return self._existing_object(object_id).read_bytes()

    def delete(self, object_id: UUID) -> None:
        self._existing_object(object_id).unlink()

    def probe(self) -> None:
        payload = b"LifeVault storage probe"
        object_id = self.put(payload)
        try:
            if self.read(object_id) != payload:
                raise OSError("Storage probe content mismatch")
        finally:
            self.delete(object_id)
