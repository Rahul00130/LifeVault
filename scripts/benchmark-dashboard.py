"""Measure the dashboard against a freshly provisioned Windows test database."""
import argparse
import ctypes
import os
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, make_url, select
from sqlalchemy.exc import ArgumentError


def peak_working_set():
    if os.name != "nt":
        return None

    class MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_ulong), ("page_faults", ctypes.c_ulong),
            ("peak", ctypes.c_size_t), ("working_set", ctypes.c_size_t),
            ("pool", ctypes.c_size_t * 4), ("pagefile", ctypes.c_size_t * 2),
        ]

    counters = MemoryCounters()
    counters.size = ctypes.sizeof(counters)
    current_process = ctypes.windll.kernel32.GetCurrentProcess
    current_process.restype = ctypes.c_void_p
    if ctypes.windll.psapi.GetProcessMemoryInfo(
        ctypes.c_void_p(current_process()), ctypes.byref(counters), counters.size,
    ):
        return round(counters.peak / (1024 * 1024), 1)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, choices=range(3, 21), default=3)
    options = parser.parse_args()
    raw_url = os.environ.get("DATABASE_URL")
    if os.environ.get("LIFEVAULT_TEST_POSTGRES") != "1" or not raw_url:
        parser.error("Set a disposable DATABASE_URL and LIFEVAULT_TEST_POSTGRES=1 first.")
    try:
        url = make_url(raw_url)
    except (ArgumentError, ValueError):
        parser.error("Use a valid disposable PostgreSQL URL.")
    if url.host != "127.0.0.1" or not (url.database or "").startswith("lifevault_test_") or url.port in (None, 5432):
        parser.error("Use a loopback lifevault_test_ database on a dedicated test port.")
    root = Path(__file__).resolve().parents[1] / "backend"
    sys.path[:0] = [str(root), str(root / "tests")]
    from app.core.settings import Settings
    from app.main import create_app
    from app.models.finance import Expense, ExpenseCategory
    from app.services.encryption.keys import WindowsKeys
    from test_z_authentication import config
    from test_zzz_vault import browser
    from test_zzzz_asset_lifecycle import created, request

    end = date(2026, 12, 13)
    span = "?start=2026-01-01&end=2026-12-31"
    with TemporaryDirectory(prefix="lifevault-dashboard-benchmark-") as temp:
        private = Path(temp)
        keys = WindowsKeys(private / "keys")
        keys.initialize()
        settings = Settings(
            app_env="test", document_key_root=keys.root, local_storage_root=private / "storage",
            vault_live_uploads=False, ocr_live_processing=False, reminder_smtp_enabled=False,
        )
        auth = config(private / "mail")
        app = create_app(settings, auth)
        with TestClient(app):
            client = browser(app, auth.mail_directory)
            identity = created(request(client, "GET", "/auth/me"))
            runtime = app.app.app.state.auth_runtime
            sql = []

            @event.listens_for(runtime.engine, "before_cursor_execute")
            def count_query(*_):
                sql.append(None)

            for size in (0, 3000):
                if size:
                    with runtime.db.begin() as db:
                        category = db.scalar(select(ExpenseCategory.id).limit(1))
                        db.add_all([
                            Expense(id=uuid4(), posting_key=uuid4(), owner_id=UUID(identity["id"]),
                                category_id=category, amount=Decimal(index % 250 + 1),
                                currency=("INR", "USD")[index % 2], occurred_on=end-timedelta(days=index % 300))
                            for index in range(size)
                        ])
                for endpoint in ("summary", "documents", "assets", "finance" + span, "layout"):
                    samples = []
                    for _ in range(options.samples):
                        sql.clear()
                        started = perf_counter()
                        reply = request(client, "GET", "/dashboard/" + endpoint)
                        assert reply.status_code == 200
                        samples.append(((perf_counter() - started) * 1000, len(sql), len(reply.content)))
                    latencies, statements, payloads = zip(*samples)
                    print(size, endpoint.split("?")[0], "first_ms", round(latencies[0], 1),
                          "median_ms", round(median(latencies), 1), "max_ms", round(max(latencies), 1),
                          "statements", median(statements), "bytes", median(payloads), flush=True)
    print("Peak Python working set MiB", peak_working_set())


if __name__ == "__main__":
    main()
