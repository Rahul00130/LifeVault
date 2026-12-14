# Dashboard API

`GET /api/v1/dashboard/summary`, `documents`, `assets`, `finance`, `agenda`, `activity`, and `layout` return authorized private responses. Finance and agenda accept date ranges. Activity accepts bounded offset and module selectors. `PUT /api/v1/dashboard/layout` requires CSRF, a rate-limited session, and a validated widget layout.

Agenda distinguishes source commitments from scheduled reminder occurrences and excludes recorded cash postings from commitments. It also returns the count of submitted claims awaiting a decision and recorded premium expenditure by currency for the requested dates.

Agenda accepts at most 90 days between its bounds. `GET /api/v1/dashboard/insights` returns the owner's dismissed source-condition identifiers. `PUT /api/v1/dashboard/insights/{key}` sets or clears an identifier with a boolean `dismissed` field. Both require a verified session. The write uses CSRF, a rate limit and an owner-scoped transaction lock.

`GET /api/v1/dashboard/organization` returns additional evidence counts, source-condition insights and a truncation flag. It follows the same owner and no-store boundary. The finance response includes per-currency expected commitments, a truncation flag, period subscription ledger amounts and reference category labels.
