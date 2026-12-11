# Native PostgreSQL verification

The Windows service check is informational. The application account can connect to a native PostgreSQL process even when no Windows service is registered. Run `scripts/check-postgres.ps1` with the database configured. It uses the same SQLAlchemy PostgreSQL driver as readiness, executes SELECT 1, and verifies schema usage plus absence of elevated role privileges, database ownership and schema CREATE.

For a live automated run with frontend and backend ports free, use `scripts/test.ps1 -Browser -Postgres`. The backend integration test checks both required dependency statuses and HTTP 200. Standard pytest runs exercise missing configuration, connection failure and actual local storage probes. A live test reads database metadata only.

An HTTP 200 from /api/v1/health means the API process can serve requests. Check /api/v1/ready for PostgreSQL and private storage. Repair the database URL, service, schema grants or storage permissions when readiness returns HTTP 503. Probe logs report the service and error category without credentials.
