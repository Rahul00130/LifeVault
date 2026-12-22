import io
import tempfile

import pytest
from pydantic import ValidationError
from pypdf import PdfReader, PdfWriter

from app.schemas.vault import RedactionPlan
from app.services.documents.pdf import process_pdf, redact_pdf
from test_ocr import pdf_bytes
from test_zzz_vault import browser, call, environment, upload
from app.main import create_app


def reviewed(masks):
    return {"reviewed": True, "masks": masks}


FULL = dict(left=0, top=0, right=100, bottom=100)


@pytest.mark.parametrize("pages", [
    [], [reviewed([])], [dict(reviewed=False, masks=[FULL])],
    [reviewed([dict(FULL, right=0)])], [reviewed([dict(FULL, bottom=True)])],
    [reviewed([FULL] * 33)], [reviewed([FULL])] * 101,
])
def test_invalid_plan(pages):
    with pytest.raises(ValidationError):
        RedactionPlan(pages=pages)


def test_redacted_file_contains_only_opaque_page_pixels():
    writer = PdfWriter(clone_from=io.BytesIO(pdf_bytes(("Synthetic secret",), ("Other text",))))
    writer.add_metadata({"/Title": "Synthetic secret"})
    writer.add_attachment("fixture.txt", b"Synthetic secret")
    with tempfile.TemporaryFile() as src:
        writer.write(src)
        assert int(process_pdf(src, "page-count")) == 2
        with pytest.raises(ValueError):
            redact_pdf(src, RedactionPlan(pages=[reviewed([FULL])]))
        output = redact_pdf(src, RedactionPlan(pages=[reviewed([FULL]), reviewed([])]))
    restored = PdfReader(io.BytesIO(output), strict=True)
    assert len(restored.pages) == 2 and not restored.metadata and not restored.attachments
    assert b"Synthetic secret" not in output
    for index, page in enumerate(restored.pages):
        assert not page.extract_text() and "/Annots" not in page
        assert set(page["/Resources"]) == {"/XObject"}
        image = page["/Resources"]["/XObject"]["/PageImage"]
        assert image["/ColorSpace"] == "/DeviceRGB" and "/SMask" not in image
        assert bool(any(image.get_data())) == bool(index)


def test_owner_export_and_text_review(environment):
    settings, auth, _ = environment
    app = create_app(settings, auth)
    owner, stranger = browser(app, auth.mail_directory), browser(app, auth.mail_directory)
    result = upload(owner, pdf_bytes(("Private",), ("Second page",)), name="fixture.pdf", title="Invoice 123")
    assert result.status_code == 201
    doc = result.json()
    root = "/documents/" + doc["id"]
    path = root + "/versions/" + doc["version_id"] + "/redaction"
    plan = {"pages": [reviewed([FULL]), reviewed([])]}
    assert call(stranger, "GET", path).status_code == 404
    assert call(stranger, "POST", path, json=plan).status_code == 404
    assert owner.client.post("/api/v1/vault" + path, json=plan).status_code == 403
    assert call(owner, "GET", path).json() == 2
    assert call(owner, "GET", path + "?page=2").headers["content-type"] == "image/png"
    exported = call(owner, "POST", path, json=plan)
    assert exported.status_code == 200 and "no-store" in exported.headers["cache-control"]
    assert len(PdfReader(io.BytesIO(exported.content)).pages) == 2
    category = root + "/category-suggestion/invoice"
    assert call(stranger, "POST", category).status_code == 404
    assert call(owner, "POST", category).status_code == 200
    assert call(owner, "POST", category).status_code == 409
    assert call(owner, "GET", root).json()["category_id"]
    txt = upload(owner, b"test@example.invalid", name="sample.txt").json()
    check = "/documents/" + txt["id"] + "/versions/" + txt["version_id"] + "/sensitive-text"
    assert call(stranger, "GET", check).status_code == 404
    assert call(owner, "GET", check).json() == {"partial": False, "findings": [{"kind": "email", "count": 1}]}
