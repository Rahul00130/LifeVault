> **Revision 12 update** See [administrator, sharing and release results](OPERATIONS_RELEASE.md) and the [four-migration plan](ACTIVATION_GATE.md). Earlier revision 11 results below are historical. Activation remains on hold.

> **Activation held.** See the [latest regression and trust evidence](RELEASE_RECHECK.md) and [ordered activation and independent-host drill](ACTIVATION_GATE.md).

> **19 December 2026** English and Hindi synthetic checks passed. The executable trust check remains unresolved. Keep live processing off. See the [release runbook](RELEASE_ACCEPTANCE.md) and [test report](FINAL_ACCEPTANCE_TESTS.md).

# Windows OCR setup

Run these from the LifeVault root in separate PowerShell terminals after bringing the database to the current Alembic revision.

```powershell
.\scripts\setup.ps1
.\scripts\start-backend.ps1
.\scripts\start-frontend.ps1
.\scripts\start-ocr-worker.ps1
```

Native PDF text extraction uses pypdf under the existing Windows resource boundary. Image and scanned-page recognition use OpenCV Headless 5.1.0.95, NumPy 2.5.5, Pillow and a separately installed Tesseract executable.

The approved Tesseract 5.5.3 Windows x64 release matched the publisher's Release API SHA-256. Windows Authenticode separately reported a certificate validity error. The application files were extracted into `%LOCALAPPDATA%\LifeVault\ocr-tesseract-5.5.3` without running the installer. The verified English and Hindi models from tessdata_fast 4.1.0 are in `%LOCALAPPDATA%\LifeVault\ocr-tessdata-4.1.0`. Setup only uses the active Windows profile and makes no global PATH changes. [Tesseract Windows releases](https://github.com/tesseract-ocr/tesseract/releases/tag/5.5.3) · [English and Hindi language models](https://github.com/tesseract-ocr/tessdata_fast/releases/tag/4.1.0)

In the ignored runtime `.env`, set `OCR_TESSERACT_EXECUTABLE` to the absolute executable and optionally `OCR_TESSDATA_DIRECTORY` to the absolute language directory. There is no global PATH requirement. Confirm the executable and installed languages with `--version` and `--list-langs`, then restart both the API and worker. Use `OCR_MAX_PAGES` to configure one to twelve pages per job. Use English, Hindi or both when the actual language files are available.

To set the same values for the current PowerShell session only:

```powershell
$env:OCR_TESSERACT_EXECUTABLE = Join-Path $env:LOCALAPPDATA 'LifeVault\ocr-tesseract-5.5.3\tesseract.exe'
$env:OCR_TESSDATA_DIRECTORY = Join-Path $env:LOCALAPPDATA 'LifeVault\ocr-tessdata-4.1.0'
```

Use synthetic documents and the existing isolated vault harness for workflow verification. Personal uploads still require the independent malware scanning and recovery gates.


## Phase 06.5 integrity review

The installed executable and libraries were compared against the exact upstream archive digest. All 56 installed files matched byte for byte. Both Windows signature checks still report a certificate validity error. The Mannheim signing certificate reports expiry in December 2023, while the signature exposes a timestamp authority named Zeitstempel 2026. The observed status cannot establish a valid Authenticode trust chain. Keep this build confined to synthetic OCR. A matching distribution digest verifies artifact integrity. Publisher identity requires valid independent signing evidence.

Tesseract is designed for printed text. General handwriting stays pending. No handwriting model was downloaded. [Tesseract handwriting guidance](https://tesseract-ocr.github.io/tessdoc/FAQ.html#can-i-use-tesseract-for-handwriting-recognition)
