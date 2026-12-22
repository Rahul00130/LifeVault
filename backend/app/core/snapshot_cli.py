"""Interactive maintenance only. Do not load the API's dotenv files."""
import argparse
import getpass
import os
from pathlib import Path
import sys

from sqlalchemy import make_url

from app.core.settings import PROJECT_ROOT
from app.services.encryption.snapshot import backup, restore, verify


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("backup", "verify", "restore-staging"))
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--storage", type=Path)
    parser.add_argument("--keys", type=Path)
    parser.add_argument("--bin", type=Path)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Use a private interactive terminal")
    for path in (args.snapshot, args.storage, args.keys):
        if path and (not path.is_absolute() or path.resolve().is_relative_to(PROJECT_ROOT)):
            parser.error("Use absolute private locations outside the workspace")
    if args.operation != "verify" and not all((args.storage, args.keys, args.bin)):
        parser.error("Supply --storage, --keys and --bin")
    password = getpass.getpass("Database backup passphrase: ")
    if args.operation == "verify":
        _, manifest = verify(args.snapshot, password)
        print(f"Authenticated snapshot with {len(manifest['objects'])} encrypted objects.")
        return
    key_password = getpass.getpass("Separate key recovery passphrase: ")
    if args.operation == "backup":
        if (password != getpass.getpass("Repeat database passphrase: ") or
                key_password != getpass.getpass("Repeat key passphrase: ")):
            raise ValueError("Passphrases differ")
        url = make_url(os.environ["LIFEVAULT_BACKUP_URL"])
        operation = backup
    else:
        url = make_url(os.environ["LIFEVAULT_RESTORE_URL"])
        operation = restore
    count = operation(url, args.bin, args.snapshot, args.storage, args.keys, password, key_password)
    print(f"Completed {args.operation} with {count} encrypted objects.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(f"Snapshot operation failed ({type(exc).__name__}). Quarantine incomplete outputs.")
