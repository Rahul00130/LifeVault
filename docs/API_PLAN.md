> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# API plan

| Route | Phase | Contract |
| --- | --- | --- |
| GET /api/v1/health | 01 | 200 with status, service name and current UTC timestamp |
| GET /api/v1/ready | 01.5 | Native HTTP 200 requires PostgreSQL and private storage probes. Required dependencies marked down or unconfigured yield HTTP 503. The optional deployment profile probes PostgreSQL, Redis and S3. |
| /api/v1/auth, /users | 02 | Verification, recovery, session lifecycle, factors and user management |
| /api/v1/vaults, /documents | 03+ | Upload lifecycle, versions, authorized downloads, processing status and search |
| /api/v1/assets, /warranties, /policies, /service-records, /bills, /subscriptions | 05 | Ownership-scoped tracking and payment records |
| /api/v1/reminders, /notifications, /calendar, /analytics | 06 | Scheduling, delivery status and real aggregate queries |
| /api/v1/shares, /emergency-access, /security, /admin | 07+ | Explicit grants, audit history and scoped operations |

Phase 01 OpenAPI is available from the native backend at /docs and /openapi.json. Responses carry X-Request-ID. Planned writes use typed inputs, constrained pagination, consistent safe errors, and authorization and idempotency where appropriate.

## Phase 03

FastAPI OpenAPI now includes account and current-user operations. See [authentication API](AUTHENTICATION_API.md) for browser authentication requirements.
# Phase 06 document recognition endpoints

The authenticated vault now exposes local OCR status, queue, results, review, retries, reprocessing and correction history under `/api/v1/vault/ocr`. See [OCR API](OCR_API.md).



## Phase 07 endpoints

The owned lifecycle workspace is implemented under /api/v1/assets. Asset, warranty, claim, service and maintenance routes share the existing session boundary. Confirmed OCR drafts, lookup, financial and reminder candidate contracts are documented in [Asset API](ASSET_MANAGEMENT_API.md).

## Finance

`/api/v1/finance` supports recorded obligations, confirmed cash transactions and owner-scoped reports. See [finance API](FINANCIAL_API.md) and generated OpenAPI for the route contract.

Phase 08.5 extends finance with subscription insights, custom deadline CRUD and reminder candidate aggregation. See the [reminder integration contract](REMINDER_INTEGRATION_CONTRACT.md).

Phase 09 adds reminder, occurrence and notification resources. See [Reminder and notification API](REMINDER_NOTIFICATION_API.md).

The Phase 10 command centre uses `/api/v1/dashboard`. See [Dashboard API](DASHBOARD_API.md) for read models, ranges and the CSRF-protected layout operation.

Phase 10.5 adds two owner-scoped insight operations for reading and updating dismissal state. Agenda keeps the same bounded date-range contract with a 90-day maximum interval.
