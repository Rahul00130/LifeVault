"""Operate on LifeVault document keys without displaying any secret material."""
import argparse
from contextlib import contextmanager
from getpass import getpass
import json
import logging
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.database import postgres_engine, runtime_sessions
from app.core.settings import Settings
from app.services.encryption.backup import export_keys, restore_keys
from app.services.encryption.documents import EncryptedDocuments
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore


def password(confirm=False):
    if not sys.stdin.isatty():
        raise ValueError("Use an interactive terminal for backup and restore")
    value = getpass("Recovery passphrase: ")
    if confirm and value != getpass("Confirm recovery passphrase: "):
        raise ValueError("Passphrases did not match")
    return value


@contextmanager
def registry_operation(provider):
    # Serialize registry activation, backups and rewrap batches across CLI processes.
    import msvcrt
    with (provider.root / ".operation-lock").open("a+b") as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "status", "usage", "rotate", "rewrap", "reconcile", "backup", "restore"))
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--file", type=Path)
    parser.add_argument("--restore-directory", type=Path)
    args = parser.parse_args()
    settings = Settings()
    root = settings.document_key_root or Path(os.environ["LOCALAPPDATA"]) / "LifeVault" / "document-keys"
    provider = WindowsKeys(root)
    store = EncryptedStore(settings.local_storage_root)
    if args.action == "init":
        provider.initialize()
        store.prepare()
        logging.info("document_key_provider_initialized")
        print("Document key registry and storage verified.")
    elif args.action == "status":
        provider.check()
        print("Available registry versions:", len(provider.versions()))
    elif args.action == "rotate":
        provider.check()
        if args.apply:
            logging.info("document_key_rotation_started")
            with registry_operation(provider):
                provider.create_version()
                provider.check()
            logging.info("document_key_rotation_activated")
        print("New KEK activated. Rewrap historical keys explicitly." if args.apply else "Dry run: activate a new version with --apply.")
    elif args.action == "backup":
        if args.file is None:
            parser.error("backup requires --file")
        Settings.external_key_path(args.file.resolve())
        provider.check()
        phrase = password(confirm=True)
        with registry_operation(provider):
            export_keys(provider, args.file, phrase)
        print("Encrypted recovery backup written.")
    elif args.action == "restore":
        if args.file is None or args.restore_directory is None:
            parser.error("restore requires --file and --restore-directory")
        destination = Settings.external_key_path(args.restore_directory.resolve())
        storage = settings.local_storage_root.resolve()
        if destination.is_relative_to(storage) or storage.is_relative_to(destination):
            raise ValueError("Recovery registry must be separate from storage")
        restore_keys(args.file, WindowsKeys(destination), password())
        logging.info("document_key_recovery_verified")
        print("Recovery verified in a new registry.")
    else:
        provider.check()
        if settings.database_url is None:
            raise ValueError("Runtime database settings are required")
        engine = postgres_engine(settings.database_url.get_secret_value())
        try:
            service = EncryptedDocuments(runtime_sessions(engine), provider, store)
            if args.action == "usage":
                print(json.dumps(service.key_usage()))
                return
            operation = service.rewrap if args.action == "rewrap" else service.reconcile
            if args.action == "rewrap":
                with registry_operation(provider):
                    result = operation(apply=args.apply, limit=args.limit)
            else:
                result = operation(apply=args.apply, limit=args.limit)
            print(json.dumps({"applied": args.apply, "result": result}))
        finally:
            engine.dispose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        main()
    except Exception as error:
        logging.error("document_key_operation_failed %s", type(error).__name__)
        raise SystemExit(1) from None
