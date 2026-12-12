# Encryption verification

Use the disposable PostgreSQL and Edge harness for synthetic account and document data. The permanent service is reserved for forward migration, safe catalogue checks and readiness. Test output and benchmarks are recorded in the Phase 04 project status checkpoint.

## Synthetic benchmark

Measured with 256 KiB I/O blocks and Python tracemalloc on the Windows development host. Times include temporary-file I/O. Python allocation peak excludes native allocations and the Windows filesystem cache.

| Plaintext | Encrypt ms | Decrypt and verify ms | Overhead bytes | Python peak MiB |
| --- | ---: | ---: | ---: | ---: |
| 1 KiB | 4.5 | 4.5 | 41 | 0.14 |
| 1 MiB | 17.3 | 8.1 | 41 | 1.13 |
| 10 MiB | 157.7 | 317.3 | 41 | 1.13 |
| 50 MiB | 984.7 | 714.9 | 41 | 1.13 |
| 100 MiB | 1131.9 | 1036.0 | 41 | 1.13 |

## Regression results

Disposable PostgreSQL and Windows tests finished with 54 passed, zero failed and zero skipped. The final database-backed lifecycle rerun passed. The earlier ACL test run exposed an unavailable Windows auditing privilege. The initializer now uses the directory DACL-only API and the rerun verified DPAPI wrapping, isolated portable recovery, staged file access and rotation. Edge reported 3 passed. Permanent checks used only the forward migration and read-only validation. Live readiness with the saved configuration returned HTTP 200.

The expanded final lifecycle test passed after limiting its simulated publication error to one operation. The rerun checked rollback after a flushed version, reporting an orphan without deleting it, interrupted rewrap, live/historical usage counts and persisted security events.
