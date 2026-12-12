# Document vault API

All paths are relative to `/api/v1/vault`. Mutations require the existing CSRF cookie, header and trusted Origin. Normal requests use the existing session. Vault responses use no-store.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /catalog | Owner folders, tags, reference categories and upload availability |
| GET | /statistics | Owner usage, quota, document, folder, version and favourite counts |
| GET | /documents | Paginated list, search, filters, sort and selected view |
| GET, PATCH | /documents/{document_id} | Details and metadata changes |
| POST | /uploads | Multipart file and metadata JSON parts with UUIDv4 upload ID |
| GET | /documents/{document_id}/versions/{version_id}/download | Authorized attachment |
| GET | /documents/{document_id}/versions/{version_id}/preview | Authorized raster preview |
| POST | /documents/{document_id}/versions/{version_id}/restore | Create a new version, with upload_id query argument |
| POST | /bulk | Up to 25 IDs with per-ID outcomes |
| POST | /folders, /tags | Create |
| PATCH, DELETE | /folders/{identifier}, /tags/{identifier} | Edit or remove |

Upload conflicts return safe codes including duplicate_document, upload_pending and vault_change_in_progress. Cross-owner or deleted resources return a uniform unavailable response.
