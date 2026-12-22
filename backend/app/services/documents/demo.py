"""Deterministic public, synthetic fixtures. No arbitrary files pass this admission check."""
from functools import lru_cache
from io import BytesIO

from fastapi import APIRouter, Response
from PIL import Image, ImageDraw, ImageFont

from app.services.auth.store import AuthError
from app.services.documents.upload import Verdict


def invoice(number, product, total):
    lines = ["LIFEVault    /    SYNTHETIC DEMO", "Orchid Digital Store",
             "Invoice No: LV-" + number, "Invoice Date: 15/09/2026",
             "Customer: Mira Example", "Email: mira@example.invalid",
             product, "Total Amount: INR " + total, "Warranty: 24 months",
             "Thank you for your purchase. This document is a synthetic demonstration."]
    stream = "0.99 0.93 0.96 rg 0 0 600 820 re f 0.38 0.08 0.27 rg BT 44 746 Td "
    for i, line in enumerate(lines):
        stream += f"/F {22 if i == 1 else 12} Tf ({line}) Tj 0 -51 Td "
    stream += "ET\n"
    parts = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
             "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 820] /Resources << /Font << /F 4 0 R >> >> /Contents 5 0 R >>",
             "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
             f"<< /Length {len(stream)} >>\nstream\n{stream}endstream"]
    pdf = "%PDF-1.4\n"
    offsets = []
    for i, part in enumerate(parts, 1):
        offsets.append(len(pdf))
        pdf += f"{i} 0 obj\n{part}\nendobj\n"
    pos = len(pdf)
    pdf += "xref\n0 6\n0000000000 65535 f \n" + "".join(f"{n:010} 00000 n \n" for n in offsets)
    return (pdf + f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n").encode("ascii")


@lru_cache(maxsize=1)
def samples():
    card = Image.new("RGB", (980, 540), "#fff0f6")
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((30, 30, 950, 510), radius=34, fill="#581c87")
    for y, size, line in [(85, 23, "ORCHID CARE    /    DEMO ONLY"), (165, 48, "Extended warranty"),
                          (275, 28, "Mira Example    |    mira@example.invalid"),
                          (370, 28, "Device LV-1806    /    Valid to 15 Sep 2028")]:
        draw.text((84, y), line, font=ImageFont.load_default(size=size), fill="#fff0f6")
    data = BytesIO()
    card.save(data, format="PNG")
    return {"laptop.pdf": invoice("1806", "Ultralight laptop", "68500.00"),
            "warranty.png": data.getvalue(),
            "headphones.pdf": invoice("2774", "Studio headphones", "4900.00"),
            "camera.pdf": invoice("3815", "Mirrorless camera", "42500.00")}


class DemoAdmission:
    def scan(self, path):
        if path.stat().st_size > 1024 * 1024 or path.read_bytes() not in samples().values():
            raise AuthError(422, "demo_sample_required")
        return Verdict.CLEAN


router = APIRouter()


@router.get("/api/v1/health/sample/{name}")
def sample(name: str):
    if name not in samples():
        raise AuthError(404, "sample_unavailable")
    return Response(samples()[name], media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})
