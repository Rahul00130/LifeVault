from pathlib import Path
import runpy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.services.encryption.backup import RecoveryPassphraseError, export_keys, passphrase_bytes

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "document-keys.py"


@pytest.fixture
def cli(monkeypatch):
    functions = runpy.run_path(str(SCRIPT))
    module = functions["password"].__globals__
    monkeypatch.setattr(module["sys"], "stdin", SimpleNamespace(isatty=lambda: True))
    return module


@pytest.mark.parametrize("length", [0, 23, 257])
def test_invalid_length_stops_before_reading_keys_or_writing(cli, monkeypatch, tmp_path, length):
    phrase = "s" * length
    prompt = Mock(return_value=phrase)
    monkeypatch.setitem(cli, "getpass", prompt)
    with pytest.raises(RecoveryPassphraseError, match="24 to 256 characters"):
        cli["password"](confirm=True)
    assert prompt.call_count == 1

    provider = Mock()
    target = tmp_path / "synthetic.lvkey"
    with pytest.raises(RecoveryPassphraseError, match="24 to 256 characters"):
        export_keys(provider, target, phrase)
    provider.check.assert_not_called()
    assert not target.exists()


def test_confirmation_requires_exact_match(cli, monkeypatch):
    phrase = "synthetic passphrase for tests"
    monkeypatch.setitem(cli, "getpass", Mock(side_effect=[phrase, phrase + " "]))
    with pytest.raises(cli["RecoveryInputError"], match="did not match exactly") as caught:
        cli["password"](confirm=True)
    assert phrase not in str(caught.value)
    monkeypatch.setitem(cli, "getpass", Mock(side_effect=[phrase, phrase]))
    assert cli["password"](confirm=True) == phrase


def test_passphrase_boundaries_and_encoding():
    for length in (24, 256):
        assert passphrase_bytes(chr(233) * length) == (chr(233) * length).encode("utf-8")
    with pytest.raises(RecoveryPassphraseError, match="cannot be encoded as UTF-8"):
        passphrase_bytes(chr(0xD800) * 24)


def test_windows_surrogate_pair_input(cli, monkeypatch):
    prefix = "s" * 23
    typed = prefix + chr(0xD83D) + chr(0xDD12)
    monkeypatch.setitem(cli, "getpass", Mock(side_effect=[typed, typed]))
    assert cli["password"](confirm=True) == prefix + chr(0x1F512)
    monkeypatch.setitem(cli, "getpass", Mock(return_value=prefix + chr(0xD83D)))
    with pytest.raises(cli["RecoveryInputError"], match="incomplete Unicode character"):
        cli["password"]()


def test_hidden_input_refuses_echo_fallback(cli, monkeypatch):
    def echo_fallback(prompt):
        cli["warnings"].warn("synthetic fallback", cli["GetPassWarning"])

    monkeypatch.setitem(cli, "getpass", echo_fallback)
    with pytest.raises(cli["RecoveryInputError"], match="Hidden passphrase input is unavailable"):
        cli["password"](confirm=True)


def test_backup_destination_validation(cli, tmp_path):
    provider = SimpleNamespace(root=tmp_path / "registry")
    storage = tmp_path / "storage"
    target = tmp_path / "synthetic.lvkey"
    assert cli["backup_destination"](target, provider, storage) == target.resolve()
    target.write_bytes(b"original synthetic backup")
    with pytest.raises(cli["RecoveryInputError"], match="already exists"):
        cli["backup_destination"](target, provider, storage)
    assert target.read_bytes() == b"original synthetic backup"
    with pytest.raises(cli["RecoveryInputError"], match="folder does not exist"):
        cli["backup_destination"](tmp_path / "missing" / target.name, provider, storage)
    for root in (provider.root, storage):
        with pytest.raises(cli["RecoveryInputError"], match="separate from"):
            cli["backup_destination"](root / target.name, provider, storage)
