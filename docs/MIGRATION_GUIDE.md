# PostgreSQL migrations and credentials

The existing Windows PostgreSQL service can host LifeVault. Use the version path reported by your installation. The command below is for the observed PostgreSQL 19 service. Administrator password sirf terminal ke hidden prompt mein enter karein.

```powershell
& 'C:\Program Files\PostgreSQL\19\bin\psql.exe' -X -W -h 127.0.0.1 -p 5432 -U postgres -d postgres
```

## Existing activated workspaces

Phase 02.5 verified revision 20261211_01 and all tables on the permanent Windows PostgreSQL 19 service. Keep existing role credentials in separate protected files and check the current revision before applying a future forward migration. Do not repeat the fresh provisioning commands on the activated database.

Use check-postgres.ps1 and check-health.ps1 to verify the configured workspace. Keep destructive schema tests reserved for a disposable database and keep the root .env Git-ignored with access limited to trusted Windows identities.

## Provision a fresh LifeVault database

Check for existing resources first. Run these provisioning commands only for missing resources. If an identically named role is already used elsewhere, verify ownership and intended scope before making changes.

```sql
SELECT datname FROM pg_database WHERE datname = 'lifevault';
SELECT rolname FROM pg_roles WHERE rolname IN ('lifevault_app', 'lifevault_migrator');
```

For an empty installation, use the following in psql. Dono LifeVault role passwords alag aur strong rakhein. The backslash password commands prompt locally.

```sql
\set ON_ERROR_STOP on
CREATE ROLE lifevault_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE lifevault_migrator LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
\password lifevault_app
\password lifevault_migrator
CREATE DATABASE lifevault OWNER postgres;
REVOKE ALL ON DATABASE lifevault FROM PUBLIC;
GRANT CONNECT ON DATABASE lifevault TO lifevault_app, lifevault_migrator;
\connect lifevault
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE SCHEMA lifevault AUTHORIZATION lifevault_migrator;
GRANT USAGE ON SCHEMA lifevault TO lifevault_app;
\quit
```

For the empty Phase 01.5 schema, connect to the existing `lifevault` database, check `\dt lifevault.*`, provision the migration login if missing, then use `ALTER SCHEMA lifevault OWNER TO lifevault_migrator` and the same CONNECT/USAGE grants. If any tables exist, stop and review their ownership, contents and migration history before applying the initial revision. Keep the application login separate from both the database owner and migration login. Avoid sharing the migration login with the web process in deployed environments. Retain the database-level removal of PUBLIC CONNECT and TEMP on the dedicated database.

## Configure local credentials and apply

Repo root se ye commands chalayein. Helper dono role passwords locally prompt karta hai, special characters encode karta hai, credentials verify karta hai, aur ignored `.env` (runtime) aur `.env.migration` (migration) update karta hai. Use the runtime role password for DATABASE_URL and the migration role password for MIGRATION_DATABASE_URL.

```powershell
.\.venv\Scripts\python.exe .\scripts\configure-db-env.py
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini current
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini check
Push-Location backend
..\.venv\Scripts\python.exe -m app.core.seed_reference
Pop-Location
.\scripts\check-postgres.ps1
```

The initial immutable revision is `20261211_01`. The schema and version table are isolated in `lifevault`. Alembic reads the dedicated migration URL only; its startup role check enforces schema ownership and restricted cluster privileges. Migrations use transactional DDL, a bounded lock wait and a PostgreSQL transaction advisory lock. App runtime gets no rights over Alembic state or scheduler serialized jobs. Reference data inserts use conflict-safe stable codes. Apply a future migration before using the corresponding new data access.

Review generated SQL and the schema diff. Compare Alembic state with `current`, `history` and `check`. Autogenerate is a starting point. Review constraint and index changes independently because API comparisons may omit some constraint diffs. Base version DDL is frozen in source and independent of future model edits. Future migrations should use a new revision, with incremental and reversible operations wherever practical. Before a live schema change take an encrypted backup and verify recovery in a staging database.

`alembic downgrade base` drops the initial tables. Both the initial revision and CLI guard limit rollback to disposable database names beginning with `lifevault_test_`. Use a freshly created isolated cluster or database for the destructive test and leave the permanent service alone. Reapply with `upgrade head` and verify with `check`.

A live role check can succeed before the schema is migrated because readiness checks access to the configured native service and filesystem. Check `alembic current` separately to establish schema deployment status.

Phase 02.6 separates the local files. The runtime settings loader sees .env only. Migration tools read .env.migration, while disposable automation can supply an explicit MIGRATION_DATABASE_URL in its local process environment. Use configure-db-env.py --split-existing from the owner terminal to migrate a workspace that predates this separation.

## Phase 03

Review the Phase 03 forward migration `20261212_02` and its runtime grants before an owner-authorized permanent upgrade. Use a disposable `lifevault_test_*` database for rollback checks and any synthetic authentication data.


## Phase 06.5 verified PostgreSQL 19 backup and upgrade

The protected archive is at `%LOCALAPPDATA%\LifeVault\database-backups\phase065-postgresql19.lvpg`. A read-only exported snapshot supplied a PostgreSQL custom-format dump of the complete LifeVault schema. The archive is wrapped with CurrentUser DPAPI and kept in an owner-only directory outside the repository. Its encrypted SHA-256 is `64a18776f7700554e3b2806d8c9caa6d2394d9b9d83fcd6374ee3030bd366c8a`.

After authenticating the archive and listing its contents, PostgreSQL 19 pg_restore loaded it into a fresh disposable database in a separate loopback-only cluster. All 66 application tables and the version table, all table row counts, 868 constraints and 266 indexes matched revision 20261212_04. Comparison normalized equivalent array casts in PostgreSQL-deparsed CHECK and partial index expressions. The owner then approved transactionally applying only 20261212_05 through the restricted migration role. The permanent post-upgrade inventory preserved all table counts, the OCR cascade was validated, and Alembic reported no drift.

For recovery, keep the permanent database in place while inspecting the failed transaction or creating an isolated recovery target. Restore and verify a fresh disposable database first. The current local DPAPI archive depends on the Windows owner profile. Keep independent offline database, document key and encrypted document storage backups as separate recovery inputs.


## Phase 07 forward migration

A custom-format archive of the complete LifeVault schema at revision 20261212_05 was sealed with CurrentUser DPAPI at `%LOCALAPPDATA%\LifeVault\database-backups\phase07-postgresql19.lvpg`. Its encrypted SHA-256 is `df63163468aa00ab3a3182d0fdb8ea58a6afd0c73d5c1091f3790f532f49a8c2`. A separate PostgreSQL 19 restore matched all row counts, 870 constraints and 266 indexes. The permanent 20261213_06 forward migration was explicitly approved and passed Alembic consistency and restricted-role checks. Verify recovery in a disposable database, retaining the permanent database in place.
