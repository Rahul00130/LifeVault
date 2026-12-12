"""Conservative invoice table extraction from explicitly separated columns."""
from decimal import Decimal
import re

ALIASES = {
    "description": {"description", "item", "product", "product description"},
    "quantity": {"qty", "quantity"},
    "unit_price": {"unit price", "price", "rate"},
    "discount": {"discount"},
    "tax": {"tax", "gst"},
    "line_total": {"total", "line total", "amount"},
}
HEADERS = {label: key for key, names in ALIASES.items() for label in names}
REQUIRED = {"description", "quantity", "unit_price", "line_total"}


def validate_item(raw, normalize):
    values = {key: normalize(value, "number" if key == "quantity" else "money")
              for key, value in raw.items() if key != "description"}
    warnings = [f"invalid_{key}" for key, (_, status) in values.items() if status != "valid"]
    if not warnings:
        numbers = {key: Decimal(value) for key, (value, _) in values.items()}
        amount = numbers["quantity"] * numbers["unit_price"] - numbers.get("discount", 0) + numbers.get("tax", 0)
        if abs(amount - numbers["line_total"]) > Decimal(".02"):
            warnings.append("line_total_mismatch")
    return warnings


def extract_items(pages, normalize):
    items = []
    for page in pages:
        columns = []
        for source in (page.layout or page.text).splitlines():
            cells = re.split(r"\s{2,}|\s*\|\s*|\t+", source.strip().strip("|").strip())
            headers = [HEADERS.get(cell.casefold()) for cell in cells]
            if REQUIRED <= set(headers) and len(headers) == len(set(headers)) and None not in headers:
                columns = headers
                continue
            if not columns or len(items) >= 30:
                continue
            if len(cells) != len(columns):
                columns = []
                continue
            raw = dict(zip(columns, cells, strict=True))
            warnings = validate_item(raw, normalize)
            if len(warnings) == len(columns) - 1 and all(warning.startswith("invalid_") for warning in warnings):
                columns = []
                continue
            items.append({"page": page.number, "evidence": source.strip()[:300],
                          "values": raw, "warnings": warnings})
    return items
