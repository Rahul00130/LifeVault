# LifeVault ? Personal Life Management System

**Secure Your Documents. Simplify Your Life.**

LifeVault provides secure account management, FastAPI operational endpoints and an internal document encryption engine. LifeVault uses native PostgreSQL, private local storage and an APScheduler foundation. Phase 02 adds the database schema and Alembic migrations. Keep development data synthetic.

## Start on Windows

On this configured laptop, use PowerShell in the project root and open [LifeVault](http://127.0.0.1:5173) when ready. See the [local guide](docs/LOCAL_HACKATHON.md) for verification email, administrator setup and the demo walkthrough.

```powershell
.\scripts\start-dev.ps1        # Personal workspace
.\scripts\stop-dev.ps1         # Stop before switching
.\scripts\start-dev.ps1 -Demo  # Separate synthetic workspace
.\scripts\demo-login.ps1       # Copy the demo password for demo@example.invalid
```

- Welcome screen [http://127.0.0.1:5173](http://127.0.0.1:5173)
- API [http://127.0.0.1:8000/api/v1/health](http://127.0.0.1:8000/api/v1/health)
- Swagger UI [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

Use `scripts/test.ps1` for static checks and API tests and `scripts/check-health.ps1` for live probes. See [Development setup](docs/DEVELOPMENT_SETUP.md) for separate server commands, browser tests, execution policy and optional Compose.

Read [AGENTS.md](AGENTS.md) before contributing. See the [current status](docs/PROJECT_STATUS.md), [roadmap](docs/DEVELOPMENT_ROADMAP.md), and [security policy](SECURITY.md).

## Phase 02.6 local baseline

The permanent native PostgreSQL database is activated. The API loads .env and migration tools load .env.migration. Start from the Windows owner account. Both files and the private storage directory are excluded from Git or live outside the workspace.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start-dev.ps1
```

Baseline commit subject: `chore: establish verified LifeVault Phase 02.6 baseline`. See the [verification record](docs/PROJECT_STATUS.md) and [local security procedure](SECURITY.md).

## Phase 03

See [Authentication architecture](docs/AUTHENTICATION_ARCHITECTURE.md) for account setup, [development setup](docs/DEVELOPMENT_SETUP.md) for Windows key initialization, and [project status](docs/PROJECT_STATUS.md) for verification.

## Phase 04

See [Document encryption architecture](docs/DOCUMENT_ENCRYPTION_ARCHITECTURE.md) for the internal encryption engine and [Key management](docs/KEY_MANAGEMENT.md) for explicit Windows setup.

## Phase 05

The authenticated workspace now links to All documents, Folders, Favourites, Recent and Recycle bin. See [secure upload setup](docs/SECURE_UPLOAD_PIPELINE.md) and [malware scanning](docs/MALWARE_SCANNING_SETUP.md) before enabling live uploads.

## Phase 05.5

Normal uploads require a verified recovery receipt, a configured local scanner with current signatures, and explicit activation. See [backup and recovery](docs/KEY_BACKUP_AND_RECOVERY.md) and [native scanner setup](docs/MALWARE_SCANNING_SETUP.md).
# Local document understanding

Vault document details link to the OCR workspace. Run `.\scripts\start-ocr-worker.ps1` alongside the UI and API to process queued documents. Read the [Windows OCR setup](docs/OCR_ENGINE_SETUP.md) for local recognition prerequisites and limits.



## Running native OCR development

PowerShell `.\scripts\start-dev.ps1 -Ocr` starts the frontend, API and OCR worker together after database activation. Use isolated synthetic fixtures while the malware and executable provenance gates are pending. [OCR setup](docs/OCR_ENGINE_SETUP.md)


## Asset lifecycle workspace

After signing in, open /app/assets to register or browse assets. Warranties, claims, service, maintenance and recorded costs are available from the same account navigation. Confirmed OCR results can populate a reviewable draft. See the [asset architecture](docs/ASSET_MANAGEMENT_ARCHITECTURE.md) and [test report](docs/ASSET_TEST_REPORT.md).

## Personal finance

The authenticated `/app/finance` workspace covers insurance, bills, subscriptions, expenses and budgets. Read the [finance architecture](docs/FINANCIAL_ARCHITECTURE.md) and [development setup](docs/DEVELOPMENT_SETUP.md).

The finance calendar offers month and agenda views, and the subscriptions workspace estimates hypothetical savings. The local finance schema uses revision `20261213_07`.

The reminder calendar and notification centre are available after Phase 09 schema activation. Run `./scripts/start-dev.ps1 -Reminders` to start the native scheduler and delivery worker alongside the application.

## Central command centre

The authenticated `/app` overview shows owner-scoped documents, asset and warranty information, insurance, finance, reminders, notifications, activity and organization completeness. Customize your layout in the dashboard or open quick navigation with Ctrl+K.

The finance card supports daily, monthly and annual net spending, category totals and actual versus expected commitments. Upcoming responsibilities offer custom dates, source, lifecycle and reminder-priority filters. Expiry, coverage and other source insights can be dismissed and restored. [Dashboard verification and known limits](docs/DASHBOARD_TEST_REPORT.md)
