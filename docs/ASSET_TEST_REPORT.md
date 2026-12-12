# Phase 07 verification

Use synthetic inputs only. The focused disposable PostgreSQL run passed three asset tests covering calendar and depreciation formulas, cross-owner denial, encrypted identifiers, warranty and claim creation, service costing, maintenance recurrence, lifecycle changes, and verified OCR idempotency. The migration was upgraded, downgraded to 20261212_05, upgraded again and checked for drift in the disposable database.

The permanent pre-migration archive at %LOCALAPPDATA%\LifeVault\database-backups\phase07-postgresql19.lvpg was restored in a separate PostgreSQL 19 cluster. The verified inventory included 66 application tables, 870 constraints, 266 indexes, baseline 20261212_05 and matching table row counts. The backup was made from a read-only exported snapshot and sealed with CurrentUser DPAPI in the owner-only backup directory.


## Deployment verification

The approved permanent 20261213_06 revision reports 67 application tables, 880 constraints, 270 indexes and 23 protected category choices on PostgreSQL 19.0. Existing record counts and category rows were preserved. The runtime role can read reference categories and insert custom categories, and cannot update the system references or delete the custom category table entries. The live API returned HTTP 200 for health and readiness. The generated OpenAPI contract contains 26 asset operations.

The first full regression exposed a fresh-install versus upgraded label difference for three existing category codes, and the pre-existing empty-account baseline check ran after the new app fixtures. The catalog check now covers each complete supported seed set and the app fixtures run after baseline checks. One concurrent run also timed out at the existing native Tesseract language probe. Serial verification retains the existing OCR timeout.

The serial backend suite passed 84 tests with zero failures and two native ClamAV skips in 166.83 seconds. Native Tesseract was enabled only for isolated fixtures. The initial focused Phase 07 suite passed three tests in 35.22 seconds, including account fixture setup and database operations. These figures describe the test workstation and do not imply API latency at larger record counts.

A separate added integration case passed. It classified and reviewed a synthetic two-product native PDF, refused the unselected aggregate draft, and created separate asset IDs from the confirmed rows with quantities two and three and exact INR totals 160 and 75. The case took 7.82 seconds for the test call, excluding fixture setup.

## Current limits

The corrected real Microsoft Edge suite passed all four workflows in approximately 1.6 minutes. The vault and asset scenario covered confirmed OCR registration, version-linked proof after reload, a calculated warranty, claim creation, zero-cost service, maintenance recurrence, editing, filtered list view and manual registration. TypeScript, ESLint and Vite build passed. The final secret scan covered 251 project files and 13 production bundle files.

The encrypted search and reports are bounded. Recently viewed records are marked explicitly. The warranty page offers expiry month filtering and a chart. Archived records retain their linked documents and history. Depreciation estimates run on demand and are not saved as per-asset preferences. No provider submission, payment integration, reminder delivery, or Phase 08 module is included.
