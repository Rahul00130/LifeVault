# Local document understanding

A verified session queues recognition for an exact owned document version. A dedicated APScheduler process polls PostgreSQL every three seconds. The poll trigger is disposable and the queue, review state and execution ledger are persistent. PostgreSQL row locks, a database-wide advisory lock and attempt fencing limit recognition to one document and prevent a stale attempt from publishing. An interrupted run can be reclaimed after the lock is released. Cancellation prevents publication and is observed between bounded page operations.

The worker authenticates the initiating session, checks the current document and scan provenance, and opens the existing authenticated encryption boundary. A Windows Job Object contains PDF parsing and rasterization. Each page with sufficient native text is read directly. Other pages are rasterized and sent through bounded OpenCV/Pillow preprocessing and a local Tesseract child. Progress counts completed pages. There is no network recognition provider.

Rules produce classification candidates, structured fields and warnings with page and text evidence. The review workspace reads the exact version and offers an authorized first-page PDF preview, page text, editable fields and correction history. User approval records a review decision and selected value confirmations. It does not write financial, asset, policy or reminder records.

Alembic revision `20261212_05` adds session context and page progress to `ocr_jobs`. Existing `background_jobs` and `job_execution_ledger` record attempts. OCR records and their dependent attempt history follow the existing permanent document purge lifecycle. OCR results remain available for earlier and reprocessed runs while their document exists.


## Phase 06.5 source coordinates

PDFium searches for unambiguous native lines and maps actual glyph bounds through its page-to-device transform. Tesseract's line and bounded word evidence are mapped through inverse deskew and normalized against the displayed, EXIF-oriented page. Secure preview uses the same PDFium page orientation or EXIF correction. Ambiguous, clipped or unavailable mappings present text evidence only. Previously saved extracts can be reprocessed on their exact version to obtain new evidence.

The worker holds a lifetime PostgreSQL advisory lock and the job executor retains its separate lock. On shutdown the scheduler drains its current attempt. Interrupted jobs retain execution history.
