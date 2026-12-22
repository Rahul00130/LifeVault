> **19 December 2026** Multi-page mask validation and raster export tests passed. See the new acceptance results. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

# Document vault test report

Testing uses disposable PostgreSQL, Windows DPAPI registry copies, a synthetic-only scanner and synthetic image, PDF and text fixtures. Permanent validation is limited to forward migrations and read-only operational probes. Live key backup and scanner setup remain required for sensitive files.

## Measured verification

| Check | Result |
| --- | --- |
| Backend on disposable PostgreSQL | 59 passed, zero failed, zero skipped |
| Edge account, vault and welcome workflows | 4 passed, zero failed, zero skipped |
| Frontend lint, TypeScript and Vite production build | Passed. Existing Zod Rollup warnings remain. |
| Permanent database | Forward migration 20261212_04 and Alembic consistency check passed. |
| Live API | Health 200 and readiness 200 with PostgreSQL, storage and document keys up. |
| Dependency checks | pip check passed. npm and the reviewed installed Python packages reported zero active advisories. |
| Secret checks | Live credential and key scans found zero matches in source and production frontend artifacts. |

The first regression run exposed an outdated readiness assertion, a TOTP test crossing a clock boundary, and the extra Windows virtual-environment launcher conflicting with the PDF job process limit. The final suite passed after updating the fixtures and launching the bounded worker through the base interpreter with only the required package path.

## Synthetic HTTP timings

The disposable TestClient benchmark includes multipart parsing, owner ACL verification, temporary storage, database work and encryption. A synthetic scanner was used. Values are single observed request timings and are not live scanner or capacity measurements.

| Payload | Upload | Download |
| --- | ---: | ---: |
| 1 KiB | 2166.0 ms | 125.9 ms |
| 1 MiB | 1892.2 ms | 112.3 ms |
| 10 MiB | 3777.6 ms | 235.9 ms |

The downloaded bytes matched their originals for all samples. Browser screenshots are stored under the ignored frontend/test-results directory for the synthetic vault workflow.

## Phase 05.5

Phase 05.5 adds mocked scanner timeout and missing-signature tests, authenticated recovery correspondence and usability checks, and gated optional native ClamAV clean-file and official EICAR fixture tests. Native tests are skipped when the scanner configuration is unavailable.

The later full backend rerun reported 57 passed, one failed, one setup error and two native scanner skips. The setup error was a Windows ACL verification timeout. The failing vault version upload returned a safe HTTP 503. The earlier complete backend run and the four Edge workflows passed. A serial rerun targets the two affected vault workflows.
The serial rerun of the two affected vault workflows passed both tests in 113.67 seconds.

Post-recovery regression: 67 backend tests passed on disposable PostgreSQL, with two native ClamAV tests skipped and zero failures. All four Edge workflows passed using synthetic fixtures. The authorized synthetic download matched its fixture. Native scanner verification remains deferred.
