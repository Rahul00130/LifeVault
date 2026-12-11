"""Command-line checks using the same native configuration as FastAPI."""

import sys

from app.core.database import check_database
from app.core.settings import Settings
from app.services.storage.local import LocalObjectStore


def main() -> int:
    try:
        settings = Settings()
        if settings.service_profile != "native":
            raise ValueError("Expected native profile")
        if sys.argv[1:] == ["storage"]:
            storage = LocalObjectStore(settings.local_storage_root)
            storage.prepare()
            storage.probe()
            print("Private local storage is writable and readable.")
        elif sys.argv[1:] == ["database"]:
            if settings.database_url is None:
                print("DATABASE_URL is missing. See docs/DEVELOPMENT_SETUP.md.", file=sys.stderr)
                return 1
            check_database(settings.database_url.get_secret_value(), verify_native_role=True)
            print("PostgreSQL SELECT 1 and application role checks passed.")
        else:
            raise ValueError("Expected storage or database check")
    except Exception as exc:
        print(f"Native check failed ({type(exc).__name__}). See docs/DEVELOPMENT_SETUP.md.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
