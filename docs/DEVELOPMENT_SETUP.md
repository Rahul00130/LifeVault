> **Local hackathon release** The existing personal database was backed up and upgraded to 20261220_12. The separate synthetic demo is available. Use the [Windows local guide](LOCAL_HACKATHON.md). Earlier deployment holds below refer to the previous public deployment scope. Real uploads and live OCR remain disabled.

> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# Native Windows development

Use Windows PowerShell in VS Code, Node.js 22.12+ on the 22 line or Node.js 24+, Python 3.12 or 3.14, and a locally installed supported PostgreSQL version. PostgreSQL 17 is the verified baseline. Python 3.14 works for the current foundation. Keep Python 3.12 alongside it if a later PaddleOCR backend needs it. Git CLI is useful for normal version control. Docker, WSL, Redis, Celery and MinIO are optional deployment tooling.

## Install PostgreSQL on Windows

If an existing PostgreSQL service is running, use it and skip the installer. Use that installation's version directory when locating psql.

1. Open the [official PostgreSQL Windows download page](https://www.postgresql.org/download/windows/) and follow its EDB installer link. Choose the latest PostgreSQL 17 **Windows x86-64** interactive installer. Compare its SHA-256 digest with the vendor's published checksum using `Get-FileHash -Algorithm SHA256 <downloaded-installer>`.
2. Start the installer and approve Windows UAC only if you intend to install the system service. Select **PostgreSQL Server** and **Command Line Tools**. pgAdmin is optional. Keep Stack Builder unchecked unless needed separately.
3. Leave the installation and data directories at their defaults unless you need another approved location. Set a unique administrator password for `postgres`, keep it in your password manager, and choose port **5432** if available. Finish installing. In Windows **Services**, find the PostgreSQL service and check that its status is **Running**.
4. Keep development connectivity restricted to loopback. On this dedicated local instance use `listen_addresses = 'localhost'` in its `postgresql.conf` and loopback-only password rules using `scram-sha-256` in `pg_hba.conf`. If you change those files, restart the service via Windows Services. Use the paths shown under the service installation directory or query them as `postgres` with `SHOW config_file;` and `SHOW hba_file;`.
5. Open **SQL Shell (psql)** from the Start menu or use PowerShell. Supply the admin password only at the password prompt.

```powershell
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -h 127.0.0.1 -p 5432 -U postgres -d postgres -W
```

Follow the [migration guide](MIGRATION_GUIDE.md) to create the dedicated database, restricted application login and migration schema owner. If the Phase 01.5 schema exists, follow the ownership transition procedure there.

## Configure and start

The current workspace's permanent LifeVault database was activated on PostgreSQL 19.0. Existing installations with the runtime and migration URLs in their separate files can start below. Fresh workspaces should use the migration guide before starting.


From the project root, run the reviewed scripts below. The execution policy flag applies to the launched process. Setup installs workspace dependencies, copies the template only if `.env` is absent, and prepares the private storage directory without deleting existing objects. Use `-SkipFrontendInstall` only to reuse an already installed and verified frontend dependency tree.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

Run the [migration guide commands](MIGRATION_GUIDE.md#configure-local-credentials-and-apply) to set both database URLs through local hidden prompts, apply Alembic and seed system reference data.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\check-postgres.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-dev.ps1
```

Open the [welcome screen](http://127.0.0.1:5173) and [Swagger UI](http://127.0.0.1:8000/docs). Ctrl+C stops both application processes launched by start-dev. The PostgreSQL Windows service stays independent. For hot reload in separate terminals, run `start-backend.ps1` and `start-frontend.ps1` individually via the same PowerShell command form.

Run `check-health.ps1` while both servers are running. A fresh workspace can serve liveness and the welcome screen before PostgreSQL is configured. Readiness returns 503 until both PostgreSQL and private storage are available. Keep real documents out of the native object directory.

Run `scripts/test.ps1 -Browser -Postgres` with these ports free and the configured database running. Run setup with `-IncludeBrowser` to install Playwright Chromium, or set `$env:LIFEVAULT_BROWSER_CHANNEL = 'msedge'` to use installed Edge. The PostgreSQL integration flag performs read-only checks using the application role.

## Optional container deployment

The existing Compose stack remains available to teams choosing it. Its backend selects `SERVICE_PROFILE=deployment` and installs `backend/requirements-deployment.txt`. Supply separate development credentials in ignored configuration using `.env.example`. Validate with `docker compose config --quiet`, start with `docker compose up --build --wait`, and use the same-origin API at port 5173. MinIO uses a pinned upstream community source build suitable for synthetic data. [Upstream MinIO release](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z)

## Phase 02.6 protected startup

Native startup uses .env for the runtime role. .env.migration supplies the separate schema-owner URL to Alembic and reference seeding. Both files are ignored and restricted to the Windows owner, SYSTEM and Administrators. Use the normal Windows owner terminal for these commands. A different sandbox identity can no longer read either file.

On a previous workspace with both values in .env, run this migration once from the workspace root:

```powershell
.\.venv\Scripts\python.exe .\scripts\configure-db-env.py --split-existing
```

The helper verifies both connections, writes the separate migration file first, removes the legacy key and verifies both ACLs. The current workstation uses `%LOCALAPPDATA%\LifeVault\storage` as a private owner-controlled directory. The old sandbox-owned directory was empty and was left in place. The root .env selects the storage directory. No document content is kept in the frontend.

If reviewing the Windows PostgreSQL listener, first confirm the expected clients and gain approval for a service-wide change. Preserve SCRAM authentication and take a protected configuration backup before an approved restart.

This workstation applied the approved localhost listener setting on PostgreSQL 19.0. The service was restarted after a protected configuration backup. No HBA or firewall changes were required.

## Phase 03

From the workspace root in the owning Windows account, run `.\.venv\Scripts\python.exe .\scripts\init-auth.py` to create a protected `.env.auth` and private mail capture directory. Apply the reviewed forward migration with `.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head`. Start both services with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-dev.ps1`. The native app is at `http://127.0.0.1:5173` and the API is at `http://127.0.0.1:8000`.

## Phase 04

Follow [Key management](KEY_MANAGEMENT.md) to initialize document keys as the Windows owner. Set DOCUMENT_KEY_ROOT in the protected runtime environment to require registry availability for readiness.

## Phase 05

Rerun the document key initializer to prepare the new incoming storage directory. Use synthetic fixtures for development. Follow the [scanner setup](MALWARE_SCANNING_SETUP.md) when provisioning live uploads.

## Phase 05.5

Use on-demand ClamAV after verification rather than a persistent scanner service. Keep the recovery receipt, backup, restore and scanner configuration outside public assets. Existing native PowerShell launch commands apply.
# Running the local OCR worker

Use a disposable database for synthetic recognition development. For an existing permanent database, follow the recovery steps in the [migration guide](MIGRATION_GUIDE.md) before applying revision `20261212_05` using the dedicated migration role. Start `.\scripts\start-ocr-worker.ps1` in a separate PowerShell terminal alongside the backend and frontend. The worker uses the runtime database role. Follow the [OCR engine setup](OCR_ENGINE_SETUP.md) for the local Tesseract executable and language files.



## Phase 06.5 native launcher

Run `.\scripts\start-dev.ps1 -Ocr` from the repository root to start the backend, frontend and a guarded OCR worker. Ctrl+C requests coordinated shutdown. The original launcher without the switch starts only frontend and backend. Worker startup checks database schema access, singleton ownership and local language availability.


## Phase 07 assets

From the Windows repository root, run `.\scripts\start-dev.ps1`, or `.\scripts\start-dev.ps1 -Ocr` for the optional worker. Open /app/assets after signing in. The schema must include 20261213_06. Use a distinct disposable PostgreSQL database, synthetic scanner and synthetic keys when exercising the optional browser OCR and asset flow. Set LIFEVAULT_ASSET_E2E=1 together with the existing vault and OCR browser flags.

## Phase 08 finance

Finance endpoints require schema revision `20261213_07`. From the repository root run `.\scripts\start-dev.ps1` and open `http://127.0.0.1:5173/app/finance` after signing in. Follow the approval and backup workflow before applying the revision to the permanent database. Use an isolated database and synthetic fixtures for integration and browser tests.

The permanent native database has finance revision `20261213_07`. Start LifeVault with `./scripts/start-dev.ps1` from PowerShell and use `/app/finance`, `/app/deadlines`, and `/app/finance/calendar` after signing in.

To start dedicated reminder processing after applying `20261213_08`, run `./scripts/start-dev.ps1 -Reminders`. Without the switch, the API and frontend start normally. Email delivery defaults to private capture. Keep `REMINDER_SMTP_ENABLED=false` unless external delivery has been explicitly configured and approved.

The local permanent database is now at `20261213_08`. The Windows reminder launcher starts the frontend, API, scheduler and delivery worker. OCR remains opt-in. Use Ctrl+C in the launcher terminal for graceful shutdown. See [scheduler operations](SCHEDULER_OPERATIONS.md) for worker status and coordination details.

The dashboard opens at `/app` after sign-in. Start the native workspace with `./scripts/start-dev.ps1 -Reminders` to include the reminder scheduler and delivery worker. Dashboard security reports real worker coordination state independently of API readiness.

Run disposable PostgreSQL backend and Edge suites serially on the Windows development host. Use a fresh database, unique temporary storage and a separate protected key registry per suite. Keep real upload, OCR and external SMTP activation settings off in permanent development. [Dashboard benchmark instructions](DASHBOARD_PERFORMANCE_REPORT.md)
