import io
import os
from pathlib import Path
import secrets
from tempfile import TemporaryFile
from time import perf_counter
from uuid import UUID, uuid4

import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import select

from app.main import create_app
from app.models.documents import DocumentVersion, OCRCorrection, OCRResult
from app.models.reminders import BackgroundJob, JobExecution
from app.services.ocr.extraction import extract, gstin_valid, normalized
from app.services.ocr.provider import OCRFailure, Page, Tesseract, pages, preprocess
from app.workers.ocr import build
from test_zzz_vault import browser, call, environment, upload

LINES = (
    "SYNTHETIC LIFEVAULT INVOICE",
    "Tax invoice",
    "Invoice number: LVT-100",
    "Invoice date: 05/06/2026",
    "GSTIN: 27ZZZPZ0000Z1ZA",
    "Subtotal: INR 1,20,000.00",
    "CGST: INR 10,800.00",
    "SGST: INR 10,800.00",
    "Grand total: INR 1,41,599.00",
)


def pdf_bytes(*page_lines, protected=False):
    writer = PdfWriter()
    for lines in page_lines:
        page = writer.add_blank_page(612, 792)
        font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                 NameObject("/Subtype"): NameObject("/Type1"),
                                 NameObject("/BaseFont"): NameObject("/Helvetica")})
        page[NameObject("/Resources")] = DictionaryObject({
            NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
        })
        stream = DecodedStreamObject()
        stream.set_data(("BT /F1 14 Tf 22 TL 40 740 Td " + " T* ".join(f"({line}) Tj" for line in lines) + " ET").encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    if protected:
        writer.encrypt(secrets.token_hex(12))
    target = io.BytesIO()
    writer.write(target)
    return target.getvalue()


@pytest.mark.parametrize(("text", "category", "field", "expected"), [
    ("\n".join(LINES), "tax_invoice", "total", "141599.00"),
    ("Electricity bill\nMeter reading\nConsumer number: LAB-543\nDue date: 23 August 2026", "electricity", "due_date", "2026-08-23"),
    ("Insurance policy\nPolicy number: LAB-667\nCoverage amount: 2,00,000.00", "insurance", "coverage", "200000.00"),
    ("Warranty card\nWarranty period: 8 months\nProduct name: Synthetic Blender", "warranty", "duration", "8 months"),
])
def test_classification_and_indian_fields(text, category, field, expected):
    extraction = extract([Page(2, text, "native")])
    assert extraction["classification"] == category
    assert extraction["fields"][field]["normalized"] == expected
    assert extraction["fields"][field]["page"] == 2


def test_conflicting_values_and_missing_data():
    result = extract([Page(1, "\n".join(LINES) + "\nGrand total: INR 6\n", "native")])
    assert {warning["code"] for warning in result["warnings"]} == {"ambiguous_date", "total_mismatch", "conflicting_values"}
    assert gstin_valid("27ZZZPZ0000Z1ZA")
    assert not gstin_valid("27ZZZPZ0000Z1ZB")
    assert normalized("31/02/2026", "date") == (None, "invalid_date")
    assert normalized("0", "number") == (None, "invalid_quantity")
    assert "expiry_date" not in extract([Page(1, "Warranty card\nWarranty period: 4 years", "native")])["fields"]


@pytest.mark.skipif(os.name != "nt", reason="Native PDF parser is contained by a Windows Job Object")
def test_real_native_pdf_progress_limits_and_protection():
    progress = []
    with TemporaryFile() as source:
        source.write(pdf_bytes(LINES, ("Synthetic second page includes enough characters for native extraction.",)))
        start = perf_counter()
        result = pages(source, "application/pdf", Tesseract(None, None), "eng", 2,
                       lambda done, total: progress.append((done, total)))
        print(f"Native PDF fixture, 2 pages: {perf_counter() - start:.2f} seconds")
        assert [page.method for page in result] == ["native", "native"]
        assert result[0].text.splitlines() == list(LINES)
        assert progress == [(0, 2), (1, 2), (2, 2)]
        with pytest.raises(OCRFailure, match="pdf_invalid_or_page_limit"):
            pages(source, "application/pdf", Tesseract(None, None), "eng", 1, lambda *_: None)
        for invalid, code in [(pdf_bytes(LINES, protected=True), "pdf_password_protected"), (b"not a PDF", "pdf_invalid_or_page_limit")]:
            source.seek(0)
            source.truncate()
            source.write(invalid)
            with pytest.raises(OCRFailure, match=code):
                pages(source, "application/pdf", Tesseract(None, None), "eng", 1, lambda *_: None)


def synthetic_scan(lines=LINES[:6], font_name="arial.ttf"):
    image = Image.new("L", (1080, 400), 255)
    font = ImageFont.truetype("C:/Windows/Fonts/" + font_name, 34)
    drawing = ImageDraw.Draw(image)
    drawing.multiline_text((30, 30), "\n".join(lines), 0, font=font, spacing=10)
    stream = io.BytesIO()
    image.save(stream, "PNG")
    return stream.getvalue()


def recognition_errors(expected, actual):
    def distance(source, target):
        prior = list(range(len(target) + 1))
        for index, left in enumerate(source, 1):
            row = [index]
            for other, right in enumerate(target, 1):
                row.append(min(row[-1] + 1, prior[other] + 1, prior[other - 1] + (left != right)))
            prior = row
        return prior[-1]

    reference, recognized = " ".join(expected.split()), " ".join(actual.split())
    words = reference.split()
    return distance(reference, recognized) / len(reference), distance(words, recognized.split()) / len(words)


def test_preprocessing_bounds_and_quality():
    pytest.importorskip("cv2")
    with pytest.raises(OCRFailure, match="image_invalid"):
        preprocess(b"invalid")
    png, quality = preprocess(synthetic_scan())
    assert Image.open(io.BytesIO(png)).size == (1080, 400)
    assert quality in {"low", "normal"}
    large = io.BytesIO()
    Image.new("L", (4100, 4100)).save(large, "PNG")
    with pytest.raises(OCRFailure, match="image_dimensions"):
        preprocess(large.getvalue())


def test_missing_and_injected_tesseract():
    engine = Tesseract(None, None)
    with pytest.raises(OCRFailure, match="language_unsupported"):
        engine.read(b"", "eng;echo")
    with pytest.raises(OCRFailure, match="tesseract_unavailable"):
        engine.languages()


@pytest.mark.skipif(not os.getenv("OCR_TESSERACT_EXECUTABLE"), reason="Requires a configured real Tesseract executable")
def test_real_scanned_invoice(monkeypatch):
    from app.services.documents import pdf
    from app.services.ocr import provider as providers

    original_worker = pdf.run_private_worker
    peaks = []

    def measured(*args, **kwargs):
        return original_worker(*args, **kwargs, measure_peak_bytes=peaks.append)

    monkeypatch.setattr(pdf, "run_private_worker", measured)
    monkeypatch.setattr(providers, "run_private_worker", measured)

    executable = Path(os.environ["OCR_TESSERACT_EXECUTABLE"])
    variants = Path(os.environ["OCR_TESSDATA_DIRECTORY"]) if os.getenv("OCR_TESSDATA_DIRECTORY") else None
    provider = Tesseract(executable, variants)
    assert "eng" in provider.languages()
    start = perf_counter()
    with io.BytesIO(synthetic_scan()) as source:
        found = pages(source, "image/png", provider, "eng", 1, lambda *_: None)
    elapsed = perf_counter() - start
    cer, wer = recognition_errors(" ".join(LINES[:6]), found[0].text)
    print(f"Scanned invoice fixture: {elapsed:.2f} seconds, CER {cer:.2%}, WER {wer:.2%}")
    assert "LVT-100" in found[0].text
    assert found[0].method == "tesseract"
    proven = extract(found)["fields"]["invoice_number"]
    assert proven["bounding_box"] and proven["bounding_box_space"] == "processed_page"
    assert cer < 0.16
    scan_pdf = io.BytesIO()
    with Image.open(io.BytesIO(synthetic_scan())) as image:
        image.save(scan_pdf, "PDF")
    writer = PdfWriter()
    writer.add_page(PdfReader(io.BytesIO(pdf_bytes(LINES))).pages[0])
    writer.add_page(PdfReader(scan_pdf).pages[0])
    with TemporaryFile() as source:
        writer.write(source)
        start = perf_counter()
        hybrid = pages(source, "application/pdf", provider, "eng", 2, lambda *_: None)
        print(f"Mixed PDF fixture, 2 pages: {perf_counter() - start:.2f} seconds")
    assert [page.method for page in hybrid] == ["native", "tesseract"]
    assert all("LVT-100" in page.text for page in hybrid)
    assert peaks and max(peaks) > 0
    print(f"Peak isolated PDF/Tesseract Windows job memory: {max(peaks) / 1024**2:.2f} MiB")

    variations = (
        ("rotated receipt", ("Shopping bill", "Cashier: Synthetic", "Receipt: LVT-300", "Amount paid: INR 159.00"),
         lambda page: page.rotate(5, Image.Resampling.BICUBIC, expand=True, fillcolor=255), "LVT-300"),
        ("blurred receipt", ("Shopping bill", "Cashier: Synthetic", "Receipt: LVT-400", "Amount paid: INR 129.90"),
         lambda page: page.filter(ImageFilter.GaussianBlur(1.4)), "LVT-400"),
        ("low-contrast warranty", ("Warranty card", "Product name: Synthetic appliance", "Serial number: LVT-500"),
         lambda page: page.point(lambda pixel: 120 + pixel * 0.29), "LVT-500"),
    )
    for name, reference, transform, key in variations:
        fixture = io.BytesIO()
        with Image.open(io.BytesIO(synthetic_scan(reference))) as image:
            transform(image).save(fixture, "PNG")
        fixture.seek(0)
        start = perf_counter()
        page = pages(fixture, "image/png", provider, "eng", 1, lambda *_: None)[0]
        cer, wer = recognition_errors(" ".join(reference), page.text)
        print(f"{name}: {perf_counter() - start:.2f} seconds, CER {cer:.2%}, WER {wer:.2%}")
        assert key in page.text


@pytest.mark.skipif(not os.getenv("OCR_TESSERACT_EXECUTABLE"), reason="Requires a configured real Tesseract executable")
def test_real_mixed_english_hindi_invoice():
    executable = Path(os.environ["OCR_TESSERACT_EXECUTABLE"])
    tessdata = Path(os.environ["OCR_TESSDATA_DIRECTORY"]) if os.getenv("OCR_TESSDATA_DIRECTORY") else None
    provider = Tesseract(executable, tessdata)
    if "hin" not in provider.languages():
        pytest.skip("Requires the Hindi model")
    lines = (
        "\u0928\u092e\u0942\u0928\u093e \u091a\u093e\u0932\u093e\u0928",
        "\u0915\u0941\u0932 \u0930\u093e\u0936\u093f",
        "Invoice number: LVT-200",
        "Grand total: INR 123.00",
    )
    fixture = Path(__file__).with_name("fixtures") / "ocr" / "english-hindi-invoice.png"
    with fixture.open("rb") as source:
        found = pages(source, "image/png", provider, "eng+hin", 1, lambda *_: None)[0]
    assert "LVT-200" in found.text
    assert any("\u0900" <= character <= "\u097f" for character in found.text)
    cer, wer = recognition_errors(" ".join(lines), found.text)
    print(f"Mixed English and Hindi fixture: CER {cer:.2%}, WER {wer:.2%}")


def test_authorized_ocr_review_with_real_pdf(environment, caplog, monkeypatch):
    settings, auth, store = environment
    app = create_app(settings, auth)
    owner, other = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    document = upload(owner, pdf_bytes(LINES), name="synthetic.pdf")
    assert document.status_code == 201
    version = document.json()["version_id"]
    request = {"version_id": version}
    assert call(other, "POST", "/ocr/jobs", json=request).status_code == 404
    assert owner.client.post("/api/v1/vault/ocr/jobs", json=request).status_code == 403
    assert call(owner, "POST", "/ocr/jobs", json={"version_id": str(uuid4())}).status_code == 404
    queued = call(owner, "POST", "/ocr/jobs", json=request)
    assert queued.status_code == 202
    job = queued.json()["id"]
    path = "/ocr/jobs/" + job
    assert call(owner, "POST", "/ocr/jobs", json=request).json()["id"] == job
    assert call(other, "GET", path).status_code == 404
    assert call(other, "POST", path + "/review", json={"decision": "verified"}).status_code == 404
    worker = build(settings)
    try:
        def interrupted(*_):
            raise RuntimeError("synthetic worker interruption")

        with monkeypatch.context() as patch:
            patch.setattr(worker.encryption, "open", interrupted)
            with pytest.raises(RuntimeError, match="synthetic worker interruption"):
                worker.tick()
        assert call(owner, "GET", path).json()["status"] == "running"
        worker.tick()
        finished = call(owner, "GET", path)
        assert finished.headers["cache-control"] == "no-store"
        payload = finished.json()
        assert payload["status"] == "awaiting_review", payload.get("error")
        assert payload["attempts"] == 2
        assert payload["extraction"]["fields"]["invoice_number"]["value"] == "LVT-100"
        assert call(owner, "POST", path + "/review", json={
            "decision": "verified", "classification": "purchase_invoice", "fields": {"invoice_number": "LVT-101"},
        }).status_code == 200
        assert call(owner, "GET", path + "/corrections").json()[0]["fields"]["invoice_number"]["corrected"] == "LVT-101"
        with worker.db() as db:
            result = db.scalar(select(OCRResult).where(OCRResult.job_id == UUID(job)))
            correction = db.scalar(select(OCRCorrection).where(OCRCorrection.result_id == result.id))
            assert b"LVT-100" not in result.extracted_text_ciphertext
            assert b"LVT-100" not in result.structured_data_ciphertext
            assert b"LVT-101" not in correction.revised_data_ciphertext
            assert set(db.scalars(select(JobExecution.status).join_from(JobExecution, BackgroundJob).where(
                BackgroundJob.ocr_job_id == UUID(job)))) == {"completed", "expired"}
        renewed = call(owner, "POST", path + "/reprocess").json()["id"]
        assert renewed != job
        assert call(owner, "POST", "/ocr/jobs/" + renewed + "/cancel").json()["status"] == "cancelled"
        with worker.db.begin() as db:
            db.get(DocumentVersion, UUID(version)).scan_status = "unverified"
        skipped = call(owner, "POST", path + "/reprocess")
        assert skipped.status_code == 409
        with worker.db.begin() as db:
            old_version = db.get(DocumentVersion, UUID(version))
            old_version.scan_status = "synthetic"
            object_id = old_version.storage_object_id
        encrypted = store.objects._existing_object(object_id)
        ciphertext = encrypted.read_bytes()
        encrypted.write_bytes(ciphertext[:-1] + bytes([ciphertext[-1] ^ 1]))
        tampered = call(owner, "POST", "/ocr/jobs/" + renewed + "/reprocess")
        assert tampered.status_code == 202
        worker.tick()
        result = call(owner, "GET", "/ocr/jobs/" + tampered.json()["id"]).json()
        assert result["status"] == "failed" and result["error"] == "ocr_integrity_failed"
        assert "pages" not in result
        assert "LVT-100" not in caplog.text
        assert not list(store.plaintext.iterdir())
    finally:
        identifier = document.json()["id"]
        call(owner, "POST", "/bulk", json={"ids": [identifier], "action": "trash"})
        cleanup = call(owner, "POST", "/bulk", json={"ids": [identifier], "action": "purge", "confirmed": True})
        worker.engine.dispose()
    assert cleanup.json()["results"][0]["ok"]
