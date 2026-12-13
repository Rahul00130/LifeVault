# Scheduler operations

The authenticated notification operations endpoint reports coordination-lock presence and owner-scoped pending and failed attempt counts. A held lock indicates that a process holds coordination. API readiness and lock presence do not establish successful worker progress.

From the Windows repository root run `./scripts/start-dev.ps1 -Reminders` after schema activation. This starts the API, frontend, scheduler and delivery process. Ctrl+C stops the launched processes. From the backend directory the dedicated entry points are `../.venv/Scripts/python.exe -m app.workers.reminders schedule` and the same command with `delivery`. PostgreSQL advisory locks reject a second worker of the same mode. On restart, queued rows persist and old claimed deliveries recover as unknown. No Windows services or scheduled tasks are installed.
