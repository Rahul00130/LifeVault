"""Operate on LifeVault document keys without displaying any secret material."""
import argparse
from contextlib import contextmanager
from getpass import GetPassWarning, getpass
import json
import logging
import os
from pathlib import Path
import sys
import warnings

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.database import postgres_engine, runtime_sessions
from app.core.settings import Settings
from app.services.encryption.backup import RecoveryPassphraseError, export_keys, passphrase_bytes, restore_keys
from app.services.encryption.engine import IntegrityError, KeyUnavailable
from app.services.encryption.documents import EncryptedDocuments
from app.services.encryption.keys import WindowsKeys
from app.services.encryption.storage import EncryptedStore
from app.services.encryption.recovery import verify_restore


class RecoveryInputError(ValueError):
    """Fixed, safe-to-display guidance for the recovery commands."""


def hidden_passphrase(prompt: str) -> str:
    value = getpass(prompt)
    # Windows getpass reads UTF-16 code units. Combine valid surrogate pairs
    # without trimming, case folding, or changing Unicode normalization.
    try:
        return value.encode("utf-16-le", errors="surrogatepass").decode("utf-16-le")
    except UnicodeDecodeError:
        raise RecoveryInputError("Recovery passphrase contains an incomplete Unicode character. Re-enter it in the hidden prompt.") from None


def password(confirm=False):
    if not sys.stdin.isatty():
        raise RecoveryInputError("Run this command in an interactive Windows PowerShell terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            value = hidden_passphrase("Recovery passphrase: ")
            passphrase_bytes(value)
            if confirm and value != hidden_passphrase("Confirm recovery passphrase: "):
                raise RecoveryInputError("Passphrase confirmation did not match exactly. Try again.")
        except (GetPassWarning, EOFError):
            raise RecoveryInputError("Hidden passphrase input is unavailable. Use an interactive PowerShell terminal.") from None
    return value


def backup_destination(path, provider, storage):
    try:
        destination = Settings.external_key_path(path.resolve())
    except (OSError, RuntimeError, ValueError):
        raise RecoveryInputError("Choose a valid backup file path outside the LifeVault workspace.") from None
    if any(destination.is_relative_to(root.resolve()) for root in (provider.root, storage)):
        raise RecoveryInputError("Choose a backup location separate from the active key registry and document storage.")
    if not destination.parent.is_dir():
        raise RecoveryInputError("The backup destination folder does not exist or is inaccessible.")
    if destination.exists():
        raise RecoveryInputError("The backup file already exists. Choose a new filename to preserve it.")
    return destination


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
    parser.add_argument("action", choices=("init", "status", "usage", "rotate", "rewrap", "reconcile", "backup", "restore", "verify-recovery"))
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
        destination = backup_destination(args.file, provider, settings.local_storage_root)
        try:
            provider.check()
        except (OSError, ValueError):
            raise RecoveryInputError("The active document key directory is missing, inaccessible, or unsafe.") from None
        phrase = password(confirm=True)
        try:
            with registry_operation(provider):
                export_keys(provider, destination, phrase)
        except FileExistsError:
            raise RecoveryInputError("The backup file already exists. Choose a new filename to preserve it.") from None
        except PermissionError:
            raise RecoveryInputError("Windows denied access to the backup destination or registry lock. Use the LifeVault owner account and a writable protected folder.") from None
        except FileNotFoundError:
            raise RecoveryInputError("The backup destination or key registry became unavailable. Check that both folders are present.") from None
        except OSError:
            raise RecoveryInputError("Windows could not complete the backup. Check disk space, destination access and whether another key operation is running.") from None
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
        print("Encrypted backup authenticated and restored in a separate registry.")
    elif args.action == "verify-recovery":
        if args.file is None or args.restore_directory is None:
            parser.error("verify-recovery requires --file and --restore-directory")
        with registry_operation(provider):
            count = verify_restore(provider, WindowsKeys(args.restore_directory.resolve()), args.file, activate=args.apply)
        print("Verified restored key material and synthetic decryption for", count, "version(s).")
        print("Activation receipt recorded." if args.apply else "Verification only. Activation receipt was not recorded.")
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
    except (RecoveryInputError, RecoveryPassphraseError) as error:
        logging.error("%s", error)
        raise SystemExit(1) from None
    except KeyUnavailable:
        logging.error("The document key registry is unavailable. Use the Windows owner account and check its DPAPI access and directory ACL.")
        raise SystemExit(1) from None
    except IntegrityError:
        logging.error("Recovery integrity verification failed. Check that the selected registry and encrypted backup are correct.")
        raise SystemExit(1) from None
    except KeyboardInterrupt:
        logging.error("Document key operation cancelled.")
        raise SystemExit(130) from None
    except Exception as error:
        logging.error("document_key_operation_failed %s", type(error).__name__)
        raise SystemExit(1) from None
