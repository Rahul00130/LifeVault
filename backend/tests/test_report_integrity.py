
from decimal import Decimal
from io import BytesIO
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from pypdf import PdfReader

from app.services import report_files


NS = {
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
}


def test_professional_workbook_structure():
    content = report_files.workbook([
        ("Report", "Section", "Start", "End", "Metric", "Currency", "Value"),
        ("Synthetic report", "finance", "2026-01-01", "2026-12-31", "Net", "INR", Decimal("1234.5678")),
    ])

    with ZipFile(BytesIO(content)) as archive:
        assert archive.testzip() is None
        assert "xl/styles.xml" in archive.namelist()

        sheet = ET.fromstring(
            archive.read("xl/worksheets/sheet1.xml")
        )

        styles = ET.fromstring(
            archive.read("xl/styles.xml")
        )

        pane = sheet.find(".//s:pane", NS)
        assert pane is not None
        assert pane.get("state") == "frozen"
        assert pane.get("ySplit") == "1"

        auto_filter = sheet.find("s:autoFilter", NS)
        assert auto_filter is not None
        assert auto_filter.get("ref") == "A1:G2"

        header = sheet.find(".//s:c[@r='A1']", NS)
        assert header is not None
        assert header.get("s") == "1"

        number = sheet.find(".//s:c[@r='G2']", NS)
        assert number is not None
        assert number.find("s:v", NS).text == "1234.5678"

        assert styles.find("s:cellXfs", NS).get("count") == "5"


def test_workbook_formula_and_precision_safety():
    exact = Decimal("123456789012345.6789")

    content = report_files.workbook([
        ("Metric", "Value"),
        ("=1+1", exact),
        ("+SUM(A1:A2)", Decimal("10.25")),
        ("@SUM(A1:A2)", "-1+1"),
    ])

    with ZipFile(BytesIO(content)) as archive:
        sheet = ET.fromstring(
            archive.read("xl/worksheets/sheet1.xml")
        )

        assert not sheet.findall(".//s:f", NS)

        precision = sheet.find(".//s:c[@r='B2']", NS)
        assert precision.get("t") == "inlineStr"
        assert precision.find("s:is/s:t", NS).text == str(exact)

        for address in ("A2", "A3", "A4", "B4"):
            cell = sheet.find(f".//s:c[@r='{address}']", NS)
            assert cell.get("t") == "inlineStr"


def test_pdf_multipage_integrity():
    rows = [
        (f"Synthetic metric {index}", "INR", Decimal("1234.5678"))
        for index in range(70)
    ]

    content = report_files.pdf(
        "Synthetic financial report",
        "finance",
        "2026-01-01",
        "2026-12-31",
        rows,
    )

    reader = PdfReader(BytesIO(content))

    assert len(reader.pages) == 3


def test_pdf_rejects_oversized_report(monkeypatch):
    monkeypatch.setattr(report_files, "MAX_PDF_PAGES", 1)

    rows = [
        (f"Synthetic metric {index}", "INR", index)
        for index in range(70)
    ]

    with pytest.raises(report_files.ReportTooLarge):
        report_files.pdf(
            "Synthetic oversized report",
            "finance",
            "2026-01-01",
            "2026-12-31",
            rows,
        )


def test_pdf_wrapping_preserves_long_values():
    font = report_files._load_font(13)
    original = "1234567890" * 10

    lines = report_files.wrap_pixels(
        original,
        font,
        175,
    )

    assert len(lines) > 1
    assert "".join(lines) == original

    assert all(
        font.getlength(line) <= 175
        for line in lines
    )
