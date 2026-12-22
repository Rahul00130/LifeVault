> **Local hackathon release** The existing personal database was backed up and upgraded to 20261220_12. The separate synthetic demo is available. Use the [Windows local guide](LOCAL_HACKATHON.md). Earlier deployment holds below refer to the previous public deployment scope. Real uploads and live OCR remain disabled.

> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

# Release evidence · 19 December 2026

> **Activation held.** See the [latest regression and trust evidence](RELEASE_RECHECK.md) and [ordered activation and independent-host drill](ACTIVATION_GATE.md).

Synthetic Windows tests only. Production remains on hold. See the [operator and user guide](RELEASE_ACCEPTANCE.md).

## Follow-up production checks

After the full regression, all four tests in `tests/test_production_controls.py` passed with a fresh Windows temporary directory. Earlier attempts encountered file permissions on the project environment file and shared test directory. Pytest reported a cache warning on the successful run. Offline validation now rejects relative control paths and overlap with the project, key or storage directories before reporting success. The test also verifies that checking a valid path creates no control directory. Startup still verifies directory permissions and live dependencies separately.

## Backend regression

The final isolated PostgreSQL run passed **211 tests with 5 opt-in skips, zero failures and zero errors** in 2,439.52 seconds. The run used a fresh cluster on loopback port 55432, separate runtime and migration roles, a disposable rotation database and temporary private storage. All five skipped cases passed in dedicated runs with their specific prerequisites.

| General suite skip | Separate result |
| --- | --- |
| test_coordinated_restore.py | Passed with independent staging databases and key registries |
| test_live_clamav.py, two cases | Clean synthetic formats and official EICAR detection passed |
| test_ocr.py, two cases | Scanned English and mixed English/Hindi passed |

The first full attempt had 206 passes, five skips, one metadata failure and four Windows private-directory setup errors. A numeric bank code suffix could be merged with the following account number. Checking bank codes first fixed the overlap. The ACL errors did not recur on the full rerun with unchanged security checks and timeouts. Monitor resource pressure during Windows acceptance.

Coverage includes authentication, MFA, sessions, CSRF, encrypted storage, file validation, isolation and revocation, concurrent family acceptance and payment replay, reminders, dashboard, financial records and document intelligence. Production configuration validation and simulated server shutdown passed offline. Actual production startup, SMTP and permanent migrations remain untested and require approval.

## Browser and frontend

TypeScript, Vite production build and ESLint passed. Rollup removed a misplaced annotation in a dependency. The largest observed main bundle was 468.75 kB (146.99 kB gzip). This is a build measurement, not a loading-time benchmark.

The Edge acceptance config uses the isolated backend on 8001 and a same-origin preview on 5174. Run against an empty lifevault_test_browser_* database with the dedicated browser server, seeded reference data, private local mail, isolated test-only scanner and an OCR worker using the same temporary keys, store and database. Keep real scanning, live OCR and external delivery off. The reminder scenario starts its own worker. Browser outputs can contain sensitive synthetic fixtures. Keep results outside the repository.

The first grouped run passed five of six in 10.8 minutes. The version upload was pending at the UI assertion. An explicit POST 201 assertion was added before the existing success check. The next pass found an ambiguous Analytics link. Selecting the exact finance label resolved that conflict. The entire vault test passed in 3.3 minutes on a fresh database. No retries are enabled in the Playwright configuration.

* Account lifecycle, profile, session rotation, recovery and authenticator passed. Responsive checks covered 360, 390, 768, 1024, 1366 and 1920 pixels.
* Search, analytics, reports and privacy mode passed.
* Sharing, family and emergency operations passed with invitation HTTP 200. The extended test exercises image masking, a two-page PDF and category persistence.
* Encrypted upload, organization, download, versions, recycle bin, OCR review, payment, finance analytics, asset, warranty and scheduled reminder operations passed in the targeted run.
* Welcome connectivity, theme persistence, disconnect and retry passed.

These are workflow checks. Full keyboard and screen reader certification, every control on every route, alternate browsers and sustained production load remain open.

## Native controls

* [ClamAV 1.5.5](https://github.com/Cisco-Talos/clamav/releases/tag/clamav-1.5.5) archive SHA-256 matched release data. All 197 installed files compared successfully. Windows reported unsigned executables. The detached signature was rejected under the active SHA-1 policy. No trust override was used. See [ClamAV installation guidance](https://docs.clamav.net/manual/Installing.html).
* The daily freshness check passed. Local sigtool reported Verification OK and exit 0 for main 63, bytecode 339 and daily 28215 (18 December 2026). Repeat after each update. Tool provenance remains a separate release blocker.
* Clean TXT, PDF and PNG checks passed, as did the scanner mapping test covering errors. The [official EICAR fixture](https://www.eicar.org/download-anti-malware-testfile/) was digest checked and never executed. An initial fixture skip and a timeout under load preceded an isolated detection pass in 46.46 seconds with the existing timeout. Capacity testing remains important.
* [Tesseract 5.5.3](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3) package comparison matched all 56 installed files and both [language models](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0) matched upstream. Windows certificate validity remained unresolved. Both scanned English and mixed English/Hindi synthetic tests passed in 34.91 seconds. Obtain independently trusted publisher evidence before live use.
* npm audit reported zero vulnerabilities. Version-specific PyPI data for 72 distributions returned no nonwithdrawn advisories at review time. This is a point-in-time dependency check. Native libraries, operating system, deployment configuration and future advisories need independent review.

## Recovery

The isolated coordinated restore test passed in 389.41 seconds. It recovered two key versions, verified the restored object against synthetic bytes, rejected reuse of restore paths, and detected object and manifest corruption. No permanent database was involved. This does not establish production recovery objectives. Protect both recovery passphrases independently (24–256 characters each).

## Change inventory

* Backend API and schemas in app/api/v1/{auth,vault}.py and app/schemas/vault.py. Services in documents/{vault,insights,pdf,pdf_worker}.py, ocr/jobs.py, reminders/engine.py and encryption/snapshot.py.
* Runtime and maintenance in app/main.py, app/core/{logging,production,snapshot_cli}.py, app/middleware/request_context.py and scripts/{production,snapshot}.ps1.
* Frontend feature changes in vault/{pages,redaction,metadata-review,client}, auth/account, ocr/pages, reminders/suggestions and dashboard/page. Configuration and services in src/config/env.ts, src/services/auth.ts and vite.config.ts.
* Tests in backend/tests/test_{pdf_redaction,metadata_insights,zzzzzz_reminders,coordinated_restore,production_controls}.py, frontend/playwright.acceptance.config.ts and frontend/tests/{sharing,vault,welcome}.spec.ts. Status, roadmap, intelligence, vault, sharing, scanner, OCR and recovery notes link here.
* Existing migration head 20261218_11. No new DDL. Accepted categories and reminder rules use existing records. Sensitive pattern counts are derived on demand. No repository staging, commit or push.
