# OCR security and privacy

The worker accepts available encrypted versions with clean scan provenance only while the live activation checks pass. Synthetic provenance is allowed solely through the existing guarded disposable database configuration. The existing normal upload gate continues to require native malware scanner verification. A revoked or expired request session prevents publication. Live keys use the existing DPAPI-backed registry and the protected runtime connection uses the application role.

Page text, fields, validation evidence, classification and corrections are encrypted separately using the existing AES-256-GCM metadata protection with owner, record and purpose binding. Job status, attempts, language and operation timestamps remain operational metadata. The worker emits safe machine codes and exception class names. It omits recognized text, corrections, evidence and subprocess diagnostics from logs. User-facing OCR responses use authenticated vault routes and private no-store headers.

PDF workers have CPU, memory, child process and elapsed-time bounds. Tesseract runs inside a Windows Job Object with fixed language allowlists and reduced inherited environment. Input stays in the existing protected temporary staging mechanism or in memory. Original ciphertext is preserved. No external recognition or training provider receives document contents. A configured executable and language files must be supplied from a trusted local installation.

OCR limits applicable to this build include page and pixel caps, bounded retries and one concurrent worker. Review previews are limited to the existing authorized raster. Review by a person is required before relying on suggestions.


## Phase 06.5 live gate

OCR_LIVE_PROCESSING defaults to false. A clean version additionally requires the existing recovery and malware activation checks even if the OCR gate is approved in the future. Synthetic testing still requires an isolated database and explicit test scanner settings. Saved word and field source evidence, line items, corrections and verified handoff stay encrypted. The local Tesseract build remains restricted to synthetic processing while independent signature verification is unresolved.
