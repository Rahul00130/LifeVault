"""Opt-in checks for an actual installed scanner. No test-scan substitution."""
import io
import os
from pathlib import Path

from PIL import Image
from pypdf import PdfWriter
import pytest

from app.services.documents.upload import ClamAV, Verdict


@pytest.fixture
def native_scanner():
    executable = os.getenv("LIFEVAULT_NATIVE_CLAMSCAN")
    signatures = os.getenv("LIFEVAULT_NATIVE_CLAM_DATABASE")
    if not executable or not signatures:
        pytest.skip("Real ClamAV executable and signatures have not been supplied")
    scanner = ClamAV(Path(executable), Path(signatures))
    assert scanner.configured(), "Real ClamAV and official database files are required"
    return scanner


def test_native_scanner_clean_synthetic_formats(native_scanner, tmp_path):
    pdf = PdfWriter()
    pdf.add_blank_page(width=72, height=72)
    payload = io.BytesIO()
    pdf.write(payload)
    png = io.BytesIO()
    Image.new("RGB", (16, 16), "#FBCFE8").save(png, "PNG")
    for suffix, content in (("txt", b"LifeVault synthetic clean scanner probe"), ("pdf", payload.getvalue()), ("png", png.getvalue())):
        target = tmp_path / ("synthetic-probe." + suffix)
        target.write_bytes(content)
        assert native_scanner.scan(target) is Verdict.CLEAN


def test_native_scanner_official_detection_fixture(native_scanner):
    fixture = os.getenv("LIFEVAULT_OFFICIAL_EICAR_FILE")
    if not fixture or not Path(fixture).is_file():
        pytest.skip("Official harmless EICAR fixture not available to the scanner")
    assert native_scanner.scan(Path(fixture)) is Verdict.DETECTED
