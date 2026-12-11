import os
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.settings import Settings
from app.services.storage.local import LocalObjectStore


def test_synthetic_object_round_trip(tmp_path):
    storage = LocalObjectStore(tmp_path)
    payload = b"synthetic-object\x00"
    identifier = storage.put(payload)
    assert identifier.version == 4
    assert storage.read(identifier) == payload
    assert list(tmp_path.iterdir()) == [tmp_path / identifier.hex]
    storage.delete(identifier)
    with pytest.raises(FileNotFoundError):
        storage.read(identifier)
    storage.probe()
    assert list(tmp_path.iterdir()) == []


def test_traversal_rejection(tmp_path):
    storage = LocalObjectStore(tmp_path)
    for invalid in ("../outside", "..\\outside", str(tmp_path)):
        with pytest.raises(ValueError):
            storage.read(invalid)
        with pytest.raises(ValueError):
            storage.delete(invalid)


def test_hardlink_rejection(tmp_path):
    original = tmp_path / "synthetic"
    original.write_bytes(b"synthetic")
    identifier = uuid4()
    os.link(original, tmp_path / identifier.hex)
    store = LocalObjectStore(tmp_path)
    with pytest.raises(ValueError):
        store.read(identifier)
    with pytest.raises(ValueError):
        store.delete(identifier)
    assert original.read_bytes() == b"synthetic"


def test_public_storage_location_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, local_storage_root="frontend/public")
