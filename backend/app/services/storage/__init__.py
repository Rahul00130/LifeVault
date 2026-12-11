"""Backend-neutral storage contract for opaque, authorized objects."""

from typing import Protocol
from uuid import UUID


class ObjectStore(Protocol):
    def put(self, payload: bytes) -> UUID: ...
    def read(self, object_id: UUID) -> bytes: ...
    def delete(self, object_id: UUID) -> None: ...
