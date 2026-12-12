# Architecture

LifeVault uses a modular monolith. The React SPA handles UI and preferences. FastAPI owns business authorization and orchestration. SQLAlchemy connects to native PostgreSQL, which is the transactional source of truth. Alembic owns changes to the LifeVault schema. API startup never applies DDL. The schema owner uses a separate migration identity.

The frontend probes liveness over explicit loopback CORS. Native readiness requires PostgreSQL SELECT 1, a restricted application role, and a successful write/read/delete probe of private local storage. The default storage root is .lifevault/storage, outside the frontend and ignored by Git. The internal object-store contract uses generated UUIDs and opaque bytes. A separate encryption service will provide ciphertext before personal documents are allowed. A future S3 adapter can implement the same contract.

Native dependencies exclude Redis, Celery and S3 clients. The optional deployment profile retains PostgreSQL, Redis and S3 probes and preserves Compose and Nginx. An eventual cloud migration can use managed PostgreSQL, a private S3 adapter, a managed key provider, and independently hosted scheduler and worker processes.

## Background execution

Phase 01.5 includes an APScheduler 3.11 factory for a PostgreSQL SQLAlchemy job store. Its serialized job table is provisioned by the initial migration with application-role access disabled. The factory is called only by a future dedicated scheduler entry point. API workers do not initialize or run the scheduler.

- Start one scheduler process per database. Before starting it, acquire a PostgreSQL session advisory lock on a dedicated non-pooled connection. Monitor that session and stop dispatching on lock loss. During graceful shutdown stop accepting dispatches, finish or release active claims, then close the lock connection.
- Use stable schedule IDs and coalescing, store instants in UTC, and retain the original IANA time zone for recurring wall-clock tasks and DST handling. Choose a per-job misfire and catch-up policy.
- Persist intent in the same transaction as related business updates using an outbox. A separate job ledger will track pending, running, retry, failed and completed states, attempts, error codes and lease expiry. Unique execution keys and atomic claims protect duplicate side effects even after restarts. Expired claims become eligible for bounded retries with backoff.
- APScheduler's SQLAlchemy job store serializes trusted application jobs. Keep write access restricted to the scheduler identity and store opaque identifiers in payloads. Track durable business outcomes in the separate ledger.
- Future scheduler work covers reminders, warranties, insurance renewals, bills and recurring tasks. CPU-intensive OCR will run in isolated worker processes with limits and durable status updates. Keep it off the asynchronous API event loop.
- Reminder and notification delivery requires the relevant scheduler, delivery worker, PostgreSQL and configured delivery services to be running. When offline, persistent states support catch-up according to policy.

Feature paths remain API ? service ? repository ? database. Existing reserved directories retain their planned module boundaries.

## Phase 02 database access

Transactions use SQLAlchemy session scopes with rollback on exceptions. The runtime pool is configured for three persistent connections and one overflow connection per process, with pre-ping, recycling and bounded waits. Readiness and migrations use one-shot connections. Business workers should use explicit session lifetimes and lean process counts on the current Windows host.

Owner-scoped reads filter by owner UUID, exclude soft-deleted rows by default and use descending created-at/UUID keyset pagination. Access to related details is explicit. Document version relationships reject implicit lazy loads; use select-in eager loading for batches. Composite foreign keys enforce matching owners where records are linked. Permissions are still checked in services. The current HTTP API exposes system probes only.

## Phase 03

Authentication runs inside the FastAPI modular monolith. The browser uses same-origin API forwarding. PostgreSQL stores account, session, security activity, and throttling state. See [authentication architecture](AUTHENTICATION_ARCHITECTURE.md).

## Phase 04

The private document engine combines owner-scoped database access, a versioned key provider, encrypted file publication, and protected plaintext staging. See [Document encryption architecture](DOCUMENT_ENCRYPTION_ARCHITECTURE.md).

## Phase 05

The Vault HTTP boundary combines the existing account session and encrypted document services with scoped catalogue, search, upload, versioning and recycle-bin operations.
