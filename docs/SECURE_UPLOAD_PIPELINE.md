# Secure upload pipeline

The upload endpoint reads ASGI chunks into a bounded multipart parser and writes the file part only to the owner-private incoming directory. The request never enters framework multipart spooling. The generated staging file is cleaned up on normal completion and exceptions. An interrupted process may leave a staging file, so review that directory while the service is stopped.

The Windows setup prepares the directory with the existing key initializer. One file travels per HTTP request. UI queues accept up to ten files and 100 MiB per selection. By default files are limited to 25 MiB. At most two upload requests are processed concurrently per worker. PDF additionally caps the file at 25 MiB and 100 pages. File names and original MIME headers are never used as storage paths or accepted as type evidence.

A local scan precedes structural validation and encryption. The UI shows measured multipart transfer bytes. After all bytes are sent, it shows a general server processing state until the committed response. Transfer cancellation can race server completion. The same upload UUID makes retry safe for a published result and returns a pending conflict for an interrupted publication. The recovery gate defaults closed for real files.

## Phase 05.5

Upload availability is the backend activation status. After measured transfer, the UI can display actual scanning, validation, and encryption signals through an owner-scoped per-worker status endpoint. Upload completion comes from the final HTTP response. The existing 25 MiB default file limit, 512 MiB ciphertext quota, two in-flight uploads, ten files and 100 MiB frontend queue, and 500 filtered search candidates remain in effect.
