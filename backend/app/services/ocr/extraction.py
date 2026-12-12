"""Deterministic OCR suggestions with page evidence and explicit warnings."""
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import re
from unicodedata import normalize
from .tables import extract_items

RULES = {
    "purchase_invoice": ("invoice number", "invoice date", "unit price", "grand total"),
    "shopping_bill": ("shopping bill", "retail receipt", "cashier", "amount paid"),
    "warranty": ("warranty card", "warranty period", "warranty provider", "serial number"),
    "insurance": ("insurance policy", "policy number", "coverage amount", "premium"),
    "electricity": ("electricity bill", "meter reading", "units consumed"),
    "water": ("water bill", "water consumption", "water charges"),
    "internet": ("internet bill", "broadband", "data plan"),
    "mobile": ("mobile bill", "mobile number", "postpaid"),
    "subscription": ("subscription receipt", "recurring payment", "billing cycle"),
    "service_invoice": ("service invoice", "labour charges", "work order"),
    "medical": ("medical bill", "hospital", "patient name"),
    "certificate": ("certificate", "issued to", "awarded to"),
    "identity": ("identity card", "date of birth", "identity number"),
    "bank_statement": ("bank statement", "opening balance", "closing balance"),
    "tax_invoice": ("tax invoice", "gstin", "cgst", "sgst", "igst"),
}

COMMON = {
    "provider": ("provider|supplier|merchant|seller|vendor", "text"),
    "merchant_address": ("merchant address|seller address|address", "text"),
    "reference": ("transaction reference|transaction id|utr", "text"),
    "issue_date": ("invoice date|issue date|date of issue", "date"),
    "purchase_date": ("purchase date", "date"),
    "expiry_date": ("expiry date|valid until|valid through|warranty expiry date", "date"),
    "start_date": ("start date|valid from|warranty start date|coverage start date", "date"),
    "currency": ("currency", "text"),
}
SALES = {
    "invoice_number": ("invoice (?:number|no\\.?|#)|bill (?:number|no\\.?)", "text"),
    "subtotal": ("subtotal|sub total|taxable value", "money"),
    "total": ("grand total|invoice total|total amount|net payable|amount paid|total", "money"),
    "tax": ("tax amount|total tax", "money"),
    "cgst": ("cgst", "money"), "sgst": ("sgst", "money"), "igst": ("igst", "money"),
    "discount": ("discount", "money"), "unit_price": ("unit price", "money"),
    "quantity": ("quantity|qty", "number"),
    "gstin": ("gstin|gst number", "gstin"),
    "payment_method": ("payment method|payment mode", "text"),
}
PRODUCT = {
    "model": ("model(?: number| no\\.)?", "text"),
    "serial": ("serial(?: number| no\\.)?", "text"),
    "brand": ("brand|manufacturer", "text"),
    "product": ("product(?: name)?|item description", "text"),
}
WARRANTY = {
    "warranty_provider": ("warranty provider", "text"),
    "duration": ("warranty (?:duration|period)", "duration"),
    "conditions": ("warranty conditions|conditions", "text"),
    "support": ("customer support|customer care|support", "text"),
}
INSURANCE = {
    "policy_number": ("policy (?:number|no\\.)", "text"),
    "policy_type": ("policy type", "text"),
    "premium": ("premium", "money"), "coverage": ("coverage amount|sum insured", "money"),
    "renewal_date": ("renewal date", "date"),
}
UTILITY = {
    "consumer_number": ("consumer (?:number|no\\.)|account number", "text"),
    "billing_period": ("billing period", "text"),
    "bill_amount": ("bill amount|amount due|total payable", "money"),
    "due_date": ("due date|pay by", "date"),
    "payment_status": ("payment status", "text"),
}
CERTIFICATE = {
    "certificate_title": ("certificate title", "text"),
    "issuer": ("issuing organi[sz]ation|issued by", "text"),
    "recipient": ("recipient(?: name)?|issued to|awarded to", "text"),
    "certificate_id": ("certificate (?:id|number|no\\.)", "text"),
}
SALES_TYPES = {"purchase_invoice", "shopping_bill", "tax_invoice", "service_invoice", "medical", "subscription"}
UTILITY_TYPES = {"electricity", "water", "internet", "mobile"}
REQUIRED = {"tax_invoice": ("invoice_number", "gstin", "total"), "insurance": ("policy_number", "expiry_date"),
            "warranty": ("product",), "certificate": ("recipient",), "purchase_invoice": ("invoice_number", "total")}
BASE36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
HINDI_LABELS = {
    "invoice_number": ("चालान संख्या", "बिल संख्या", "बीजक संख्या"),
    "issue_date": ("चालान दिनांक", "चालान तारीख", "दिनांक", "तारीख"),
    "product": ("उत्पाद", "वस्तु", "उत्पाद का नाम"),
    "quantity": ("मात्रा",), "unit_price": ("इकाई मूल्य", "प्रति इकाई मूल्य", "कीमत"),
    "total": ("कुल राशि", "कुल रकम", "देय राशि"), "tax": ("कर राशि", "कुल कर", "कर"),
    "payment_method": ("भुगतान का तरीका", "भुगतान विधि", "भुगतान"),
    "duration": ("वारंटी अवधि",), "expiry_date": ("समाप्ति तिथि", "समाप्ति दिनांक", "वारंटी समाप्ति"),
    "consumer_number": ("उपभोक्ता संख्या", "ग्राहक संख्या"),
    "due_date": ("देय तिथि", "अंतिम तिथि", "भुगतान की अंतिम तिथि"),
    "policy_number": ("बीमा पॉलिसी संख्या", "पॉलिसी संख्या"),
    "policy_type": ("पॉलिसी प्रकार",), "premium": ("प्रीमियम", "बीमा प्रीमियम"),
    "bill_amount": ("बिल राशि", "देय राशि"), "subtotal": ("उप-कुल", "उपयोग राशि"),
}
HINDI_SIGNALS = {
    "purchase_invoice": ("चालान", "बीजक", "इकाई मूल्य", "कुल राशि"),
    "tax_invoice": ("कर चालान", "कर राशि", "जीएसटी"),
    "warranty": ("वारंटी कार्ड", "वारंटी अवधि", "वारंटी समाप्ति"),
    "insurance": ("बीमा पॉलिसी", "पॉलिसी संख्या", "प्रीमियम"),
    "electricity": ("बिजली बिल", "विद्युत बिल", "बिजली खपत"),
    "water": ("पानी का बिल", "जल बिल"),
}


def gstin_valid(value):
    if not re.fullmatch(r"(?:0[1-9]|[1-3][0-9]|97|99)[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value):
        return False
    products = [BASE36.index(character) * (2 if index % 2 else 1) for index, character in enumerate(value[:14])]
    return BASE36[(-sum(number // 36 + number % 36 for number in products)) % 36] == value[-1]


def normalized(value, kind):
    if kind == "text":
        return value, "valid"
    value = value.translate(DEVANAGARI_DIGITS)
    if kind == "gstin":
        compact = re.sub(r"\s+", "", value.upper())
        return compact, "valid" if gstin_valid(compact) else "invalid_gstin"
    if kind == "duration":
        return value, "valid" if re.fullmatch(r"[1-9]\d{0,2}\s+(?:days?|months?|years?)", value, re.I) else "invalid_duration"
    if kind == "date":
        numeric = re.fullmatch(r"(\d{1,2})([/-])(\d{1,2})\2(\d{4})", value)
        if numeric:
            day, month, year = (int(numeric[group]) for group in (1, 3, 4))
            try:
                return date(year, month, day).isoformat(), "ambiguous_date" if day <= 12 and month <= 12 and day != month else "valid"
            except ValueError:
                return None, "invalid_date"
        for pattern in ("%d %B %Y", "%d %b %Y", "%Y-%m-%d", "%d-%b-%Y"):
            try:
                return datetime.strptime(value, pattern).date().isoformat(), "valid"
            except ValueError:
                continue
        return None, "invalid_date"
    stripped = re.sub(r"^(?:INR|RS\.?|\u20b9|रुपये|रु\.?)\s*", "", value, flags=re.I)
    stripped = re.sub(r"\s*(?:INR|रुपये|रु\.?)$", "", stripped, flags=re.I)
    if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?", stripped):
        return None, "invalid_amount" if kind == "money" else "invalid_quantity"
    try:
        amount = Decimal(stripped.replace(",", ""))
        if abs(amount) >= Decimal("100000000000000") or (kind == "number" and amount <= 0):
            return None, "invalid_amount" if kind == "money" else "invalid_quantity"
        return format(amount, "f"), "valid"
    except InvalidOperation:
        return None, "invalid_amount"


def extract(pages):
    text = normalize("NFKC", "\n".join(page.text for page in pages)).casefold()
    candidates = []
    for category, markers in RULES.items():
        found = [marker for marker in (*markers, *HINDI_SIGNALS.get(category, ())) if marker in text]
        if found:
            candidates.append((len(found), category, found))
    candidates.sort(key=lambda item: (-item[0], item[1]))
    chosen = candidates[0][1] if candidates else "unknown"
    alternatives = [{"type": category, "confidence": "high" if score >= 3 else "medium" if score == 2 else "low",
                     "signals": evidence} for score, category, evidence in candidates[:5]]
    patterns = COMMON.copy()
    if chosen in SALES_TYPES:
        patterns.update(SALES | PRODUCT)
    elif chosen == "warranty":
        patterns.update(PRODUCT | WARRANTY)
    elif chosen == "insurance":
        patterns.update(INSURANCE)
    elif chosen in UTILITY_TYPES:
        patterns.update(UTILITY)
    elif chosen == "certificate":
        patterns.update(CERTIFICATE)
    fields = {}
    warnings = []
    for key, (labels, kind) in patterns.items():
        if hindi := HINDI_LABELS.get(key):
            labels += "|" + "|".join(re.escape(label) for label in sorted(hindi, key=len, reverse=True))
        pattern = re.compile(r"^\s*(?:" + labels + r")(?:\s*[:#=]\s*|\s+)(.{1,240}?)\s*$", re.I)
        matches = [(page, index, line, match[1].strip()) for page in pages
                   for index, line in enumerate(normalize("NFKC", page.text).splitlines())
                   if (match := pattern.fullmatch(line))]
        if not matches:
            continue
        page, index, line, value = matches[0]
        standard, status = normalized(value, kind)
        if len({candidate for _, _, _, candidate in matches}) > 1:
            warnings.append({"field": key, "code": "conflicting_values"})
        if status != "valid":
            warnings.append({"field": key, "code": status})
        fields[key] = {"value": value, "normalized": standard, "type": kind,
                       "confidence": "high" if status == "valid" and len(matches) == 1 else "low",
                       "page": page.number, "evidence": line.strip()[:300],
                       "bounding_box": page.boxes[index] if index < len(page.boxes) else None,
                       "bounding_box_space": "processed_page" if page.boxes else None,
                       "source_box": page.source_boxes[index] if index < len(page.source_boxes) else None,
                       "method": "label_rule", "validation": status, "confirmed": False, "corrected": None}
    for key in REQUIRED.get(chosen, ()):
        if key not in fields:
            warnings.append({"field": key, "code": "missing_field"})
    if {"start_date", "expiry_date"} <= fields.keys():
        start, end = fields["start_date"], fields["expiry_date"]
        if start["validation"] == end["validation"] == "valid" and start["normalized"] > end["normalized"]:
            warnings.append({"field": "expiry_date", "code": "reversed_dates"})
    amounts = {key: Decimal(field["normalized"]) for key, field in fields.items()
               if field["type"] == "money" and field["validation"] == "valid"}
    tax_parts = {"cgst", "sgst", "igst"} & amounts.keys()
    if "tax" in amounts and tax_parts and abs(sum(amounts[key] for key in tax_parts) - amounts["tax"]) > Decimal(".02"):
        warnings.append({"field": "tax", "code": "tax_components_mismatch"})
    if {"subtotal", "total"} <= amounts.keys() and ("tax" in amounts or tax_parts):
        tax = amounts.get("tax", sum(amounts[key] for key in tax_parts))
        if abs(amounts["subtotal"] + tax - amounts.get("discount", 0) - amounts["total"]) > Decimal(".02"):
            warnings.append({"field": "total", "code": "total_mismatch"})
    return {"classification": chosen, "alternatives": alternatives, "fields": fields, "warnings": warnings,
            "line_items": extract_items(pages, normalized) if chosen in SALES_TYPES else []}
