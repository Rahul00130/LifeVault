# Versioned OCR API

Routes are under `/api/v1/vault/ocr`. They use the existing verified account session, private responses and mutation CSRF checks. OCR mutations also use the existing per-account and per-network limiter.

| Method | Path | Behavior |
|---|---|---|
| GET | /providers | Native PDF capability, configured Tesseract languages and page limit |
| POST | /jobs | Queue a version with `version_id` and `language`. Returns the same job for repeat requests |
| GET | /jobs | Owner-scoped queue with optional `version_id` and `offset` |
| GET | /jobs/{id} | State, page counts, error code, pages, rule evidence and reviewed values |
| POST | /jobs/{id}/cancel | Cancel an active job and prevent result publication |
| POST | /jobs/{id}/retry | Requeue within the attempt limit using the current session |
| POST | /jobs/{id}/reprocess | Start a new run linked to a terminal run. Optional `language` query |
| POST | /jobs/{id}/review | Submit a classification, corrections, selected confirmations and a verified or rejected decision |
| GET | /jobs/{id}/corrections | Read encrypted review history through the owner-scoped API |

Missing and unauthorized jobs use the same 404. The exact encrypted version is selected before reading and availability is checked again before publishing. A completed recognition run is shown as awaiting review until the user records a decision.


## Phase 06.5 extensions

GET /stats returns owner-scoped counts by stored execution state. GET job responses include actual queue, start, completion and retry timestamps. Review submissions optionally carry line_items keyed by existing row index and known column. The locked review transaction rejects stale submissions and stores encrypted field and row corrections. Completed verified reviews include a versioned handoff of confirmed, validated fields and their provenance. No downstream records are created.

The authenticated vault preview accepts a bounded page query parameter. Images accept page 1. PDF responses rasterize one page within existing Windows limits. Localized source positions are normalized against that original page surface.
