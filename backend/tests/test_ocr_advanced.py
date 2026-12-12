"""Phase 06.5 source mapping and invoice understanding regressions."""
import io

from PIL import Image

from app.services.ocr.extraction import extract
from app.services.ocr.provider import Page, positioned_layout, prepare_image


def test_hindi_fields_preserve_source_and_normalize_indian_numbers():
    text = (
        "\u091a\u093e\u0932\u093e\u0928 \u0938\u0902\u0916\u094d\u092f\u093e: LV-61\n"
        "\u091a\u093e\u0932\u093e\u0928 \u0926\u093f\u0928\u093e\u0902\u0915: \u0966\u096b/\u0966\u096c/\u0968\u0966\u0968\u096c\n"
        "\u0915\u0941\u0932 \u0930\u093e\u0936\u093f: \u20b9 \u0967,\u0968\u0966,\u0966\u0966\u0966.\u0966\u0966"
    )
    result = extract([Page(1, text, "tesseract")])
    assert result["classification"] == "purchase_invoice"
    assert result["fields"]["invoice_number"]["value"] == "LV-61"
    assert result["fields"]["total"]["normalized"] == "120000.00"
    assert "\u0967" in result["fields"]["total"]["evidence"]
    assert result["fields"]["issue_date"]["validation"] == "ambiguous_date"


def test_positioned_invoice_table_preserves_rows_and_warns_on_mismatch():
    columns = [20, 250, 350, 500]
    rows = [
        ["Description", "Qty", "Unit price", "Total"],
        ["Synthetic mug", "2", "80.00", "160.00"],
        ["Synthetic pen", "3", "25.00", "76.00"],
    ]
    positions = [(x, 60 + row * 30, len(value) * 7, 16, value)
                 for row, values in enumerate(rows) for x, value in zip(columns, values)]
    layout = positioned_layout(positions)
    result = extract([Page(2, "Invoice number: LV-62\nGrand total: INR 236.00", "native", layout=layout)])
    items = result["line_items"]
    assert len(items) == 2
    assert items[0]["values"]["description"] == "Synthetic mug"
    assert items[0]["warnings"] == []
    assert items[1]["warnings"] == ["line_total_mismatch"]
    assert items[1]["page"] == 2


def test_image_coordinates_are_normalized_after_resize_and_quality_is_reported():
    target = io.BytesIO()
    Image.new("L", (3600, 600), 235).save(target, "PNG")
    png, quality, locate, warnings = prepare_image(target.getvalue())
    with Image.open(io.BytesIO(png)) as image:
        assert image.size == (1800, 300)
    assert locate((180, 30, 540, 90)) == (.1, .1, .3, .3)
    assert locate((-1, 0, 30, 100)) is None
    assert quality == "low"
    assert {"blur", "low_contrast"} <= set(warnings)
