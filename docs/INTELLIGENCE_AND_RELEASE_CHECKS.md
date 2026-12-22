> **19 December 2026** The earlier single-image and recovery limits below describe the previous milestone. Multi-page PDF export, TXT and OCR pattern checks, category hints, reminder suggestions and coordinated streaming backup are now implemented. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

# Intelligence and release checks

## Phase 13

Open an asset, expand a warranty and review the claim assistant above the
claim form. The asset detail endpoint adds claim_steps to each warranty.
It uses existing owner-scoped evidence, recorded status, follow-up dates,
service history and recent claims. The existing detail query returns at most
100 claims and 100 linked documents. Guidance may omit older items.
Provider eligibility and deadlines must be confirmed independently.
Saving a draft uses the existing encrypted claim workflow.

Open File details in the vault to review document health. The document
detail endpoint adds insights with completeness, recommendations and
sensitive_fields. Category, issue date, issuer and organization each contribute
25 points. A folder or tag satisfies organization. Expiry advice uses the
UTC date. Email, PAN-like and long-number patterns inspect the title, issuer
and description. Suggested text may contain other private information and
should be reviewed before use. Neither the original file nor OCR is changed.
The score measures metadata completeness only.

Both features run locally on authenticated detail reads with no new storage,
data retention or migration. Existing source data remains sensitive. No
suggestions leave the application or trigger outbound messages. The claim
assistant and asset lifecycle tests passed, as did the metadata and encrypted
vault HTTP tests. TypeScript, Vite production build and ESLint passed. The
asset guidance still needs functional browser coverage. File-level detection,
multi-page redaction, broader recommendations, personalized automation and
dashboard, finance and reminder integration remain open.

### Redact a single preview page

In the vault open an image or PDF with an available preview, then expand
Redact preview. Move the four edge sliders to cover private details.
Add another mask retains the current area. Undo last mask returns to the
previous one. Review the entire preview, including margins, before downloading.
Export fetches the authorized version again and replaces selected pixels in a
fresh canvas before encoding a PNG. A PDF export includes page one only,
with no source text layer. The downloaded copy is outside the encrypted
vault. The original remains unchanged. The Edge test adjusted the mask by
keyboard and verified hidden and preserved pixels in the downloaded file.

## Phase 14

The [ClamAV setup record](MALWARE_SCANNING_SETUP.md) describes the local
installation. Tesseract returned UnknownError from Get-AuthenticodeSignature.
Live OCR remains disabled. The virtual environment passed pip check. This
does not establish vulnerability status. A current dependency audit,
accessibility and performance review, security sign-off and real scanner
detection checks remain outstanding.

## Phase 15

The Windows drill in backend/tests/test_coordinated_restore.py passed once
on PostgreSQL 19 at revision 20261218_11. It created an 8192-byte synthetic
document, wrapped its data key, rotated the key registry and exported the
registry to a passphrase-protected backup. It encrypted a custom-format
pg_dump of the lifevault schema with a fresh AES-256-GCM key. It then used
pg_restore into a separate empty database, restored a separate DPAPI key
registry, copied the encrypted object into independent storage, unwrapped
the historical key and authenticated the recovered bytes against the input.

To repeat, prepare an empty migrated lifevault_test_drill_ source and a
distinct lifevault_test_restore_ target with no lifevault schema. Use only
127.0.0.1 port 55432 or 55434. The migrator owns the source schema and needs
CREATE on the disposable destination database. Use test-only connection
settings, APP_ENV=test, LIFEVAULT_RESTORE_DRILL=1, MIGRATION_DATABASE_URL
for the source, LIFEVAULT_DRILL_TARGET for the target and LIFEVAULT_DRILL_BIN
for the absolute PostgreSQL tools directory. Run from backend with a new
private temporary directory and the project interpreter.

```powershell
python -m pytest -q tests/test_coordinated_restore.py
```

This drill keeps the database backup key and registry passphrase in memory
for one test. It is intentionally limited to a tiny synthetic dataset.
It does not implement production backup custody, streaming large snapshots,
role reconstruction, scheduled backups, independent-host recovery, recovery
time objectives, service supervision or final deployment acceptance.
