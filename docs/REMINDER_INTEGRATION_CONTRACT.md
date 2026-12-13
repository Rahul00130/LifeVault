# Reminder integration contract

The authenticated finance reminder endpoint returns bounded candidates for the selected date interval. Data includes owner ID, source module and record UUID, event kind, local date, IANA timezone, priority, eligibility and a deterministic owner-scoped UUID. Asset candidates use the established asset identifiers. Consumers must re-read candidates before scheduling or dispatching.

Rescheduling changes the date and candidate identity. Completing or canceling a one-time custom deadline, paying a bill or canceling a subscription removes its obsolete candidate from current results. A recurring deadline closes the current occurrence and advances its next date. A late bill uses the same due-date identity through its overdue transition. Threshold identities are based on budget scope, period and warning level and remain stable across repeated reads. A future scheduler can retain an occurrence against this identity and invalidate it if eligibility is lost.

The API returns a truncation flag at its bounded candidate limits. It performs no delivery or persistent threshold dispatch. Financial deadlines use civil dates in the profile timezone. Operational stored schedule anchors use local noon persisted as timezone-aware timestamps. No payment is initiated by a reminder.

Phase 09 consumes finance and asset candidates alongside available documents with explicitly stored expiry dates. Source eligibility and encrypted rule overrides are checked again before publication and external claims. Candidate truncation prevents destructive invalidation of records beyond a sampled range. Stable source identities keep recurrent scans idempotent. Calendar links are limited to owner-authorized app routes.
