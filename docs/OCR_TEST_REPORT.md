# Phase 06 OCR verification

## Verified synthetic workflows

- Windows 10, Python 3.14.7, 2 logical CPUs and 7.83 GiB RAM. Tesseract v5.5.3.20260724 with verified tessdata_fast 4.1.0 English and Hindi models.
- The fictional digital tax invoice uses invoice `LVT-100`, a checksum-valid synthetic GSTIN with an all-zero PAN serial, and a normalized total of `141599.00`. Validation flagged the ambiguous issue date and the discrepancy between the stated and calculated total.
- Four controlled classification fixtures matched the expected categories and expected extracted fields. Covers tax, utility, insurance and warranty examples.
- The final isolated PostgreSQL suite with native OCR enabled passed 78 tests with zero failures. Two native ClamAV integration tests were skipped because the scanner and signatures are deferred. The focused OCR run passed 10 tests without the separate database scenario.
- Edge ran four workflows. The vault workflow included encrypted PDF upload on a disposable database, actual queue execution, owner-only result review, correction and history.
- The permanent API returned HTTP 200 for health and readiness with PostgreSQL, storage and document keys healthy. PostgreSQL 19.0 reported 66 application tables and one Alembic tracking table at `20261212_04`. Disposable databases migrated to `20261212_05` and Alembic found no model drift.
- Normal vault uploads remain disabled through the existing `scanner_unavailable` state.

## Measurements

| Synthetic sample | Elapsed | CER | WER |
| --- | ---: | ---: | ---: |
| Two-page digital PDF | 1.04 s | Exact expected lines | Exact expected lines |
| English invoice scan | 1.03 s | 0% | 0% |
| Two-page native and scanned PDF | 3.36 s | Not scored | Not scored |
| Two-page fully scanned PDF | 10.80 s | Both expected identifiers found | Not scored |
| Receipt rotated five degrees | 0.92 s | 0% | 0% |
| Gaussian-blurred receipt | 1.12 s | 0% | 0% |
| Low-contrast warranty card | 1.02 s | 0% | 0% |
| English-Hindi invoice | Not timed separately | 0% | 0% |

Peak observed Windows Job Object memory was 51.11 MiB across the measured PDF and Tesseract subprocess groups. This reading excludes the Python scheduler and OpenCV preprocessing. CER and WER use whitespace-normalized edit distance on individual synthetic fixtures.

Scanned line bounding boxes were verified in processed-page coordinates. Live preview overlays, complex tables, difficult photographs, handwriting, broader language normalization and production-scale accuracy remain unverified. Native ClamAV cases require separately configured scanner binaries and signatures.

## Reproducing the checks

After setting the local Tesseract variables in [OCR setup](OCR_ENGINE_SETUP.md), run the provider and benchmark checks from PowerShell:

```powershell
Push-Location .\backend
..\.venv\Scripts\python.exe -m pytest -q -s tests/test_ocr.py -k 'not authorized'
Pop-Location
```

For database integration, follow the [isolated test setup](TESTING_STRATEGY.md), migrate the disposable database to head, and run the whole backend suite. Use separate synthetic keys and test settings for Edge. The complete vault browser flow requires the disposable database, `LIFEVAULT_VAULT_E2E=1`, `LIFEVAULT_OCR_E2E=1` and a worker connected to that same database. Build the frontend before running Edge.


## Phase 06.5 verification scope

Tests cover backward-compatible encrypted OCR results, Hindi normalization, invoice column extraction and Decimal mismatch detection, page-relative evidence, preview zoom, and the approved PostgreSQL 19 backup restore and migration. Development fixtures remain synthetic. Phase 06 fixture timings above describe that earlier run.

The Phase 06.5 invoice benchmark recovered both declared line items on a native PDF in 3.04 s and on a scan in 2.27 s. The scanned rows matched the expected descriptions, quantities and amounts. A separate synthetic discrepancy test flagged a one-rupee mismatch. A real two-page PDF verified source geometry and page-two rendering. Resized image coordinates were checked against known normalized positions.

The synthetic Python benchmark process recorded a peak working set of 119.60 MiB before OpenCV, 141.88 MiB after preprocessing, and 144.38 MiB after the full scan. These are cumulative Python process peaks and exclude the isolated native child. A separate native scan run observed an isolated Job Object peak of 51.13 MiB.


A Hindi-only crop of the synthetic fixture took 2.60 s and the bilingual fixture took 2.33 s. Both produced 0% CER and WER for those inputs. This is a small workstation benchmark. The isolated PostgreSQL suite passed 81 tests with two native ClamAV skips. The standalone worker started successfully, rejected a second worker for the same permanent database and exited cleanly after Ctrl+Break without an OCR job in flight.

The Edge suite passed all four tests, including actual source highlighting, zoom and encrypted correction in the synthetic vault flow. One transient worker polling database error appeared during the browser run. Subsequent polling completed the OCR job and the test passed. TypeScript, ESLint, Vite production build, PostgreSQL readiness and the working-tree and frontend-bundle secret scans passed.

The Windows PowerShell 5.1 combined launcher started the frontend, backend and OCR worker. The frontend and readiness endpoint returned HTTP 200. The automated Ctrl+Break smoke test closed both listening ports. PowerShell displayed its debugger prompt during that signal. The standalone worker shutdown test exited cleanly.
