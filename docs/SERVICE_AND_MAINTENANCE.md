# Service and maintenance

Record repair and service types, original costs, currency, components, notes, follow-up dates and existing invoices. A discrepancy between recorded component costs and total produces a visible warning, while the source total remains available. Zero price is valid.

Maintenance due dates use the account timezone at registration. Scheduled completion or skipping advances from the previously scheduled due date; days, weeks, calendar months and years are supported. Quarterly and half-year intervals are expressed in months. Usage targets and readings are user-entered. Rescheduling or completing requires the expected current occurrence date. A cancellation retains history. Each schedule supports up to 240 recorded actions.

A deterministic reminder candidate ID combines the owned source and due date. Phase 09 can consume the contract idempotently. No notifications are dispatched in Phase 07.
