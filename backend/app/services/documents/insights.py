"""Local, explainable metadata and extracted text checks."""

import re

PATTERNS = (
    ("email", re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,189}\.[a-zA-Z]{2,63}\b")),
    ("PAN-like identifier", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.I)),
    # A bank code can end in digits immediately before a separate account number.
    ("bank code", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.I)),
    ("long number", re.compile(r"(?<!\d)\+?\d(?:[ ()-]{0,3}\d){9,18}(?!\d)")),
    ("payment address", re.compile(r"(?<![\w.-])[\w.-]{2,64}@[a-zA-Z]{2,30}\b(?!\.)")),
)

CATEGORIES = {
    "invoice": ("invoice", "receipt", "tax bill", "रसीद"),
    "insurance": ("insurance", "policy schedule", "बीमा"),
    "warranty": ("warranty", "guarantee card"),
    "identity": ("aadhaar", "passport", "pan card", "आधार"),
    "medical": ("prescription", "medical report", "lab report"),
    "finance": ("bank statement", "credit card statement"),
    "education": ("marksheet", "transcript", "degree certificate"),
}


def category_hint(title):
    words = " " + re.sub(r"[._/-]+", " ", title.casefold()).strip() + " "
    matches = [code for code, terms in CATEGORIES.items() if any(f" {term} " in words for term in terms)]
    return matches[0] if len(matches) == 1 else None


def sensitive_counts(text):
    # Return labels and counts only. Avoid double-counting overlapping matches.
    counts = []
    for label, pattern in PATTERNS:
        text, count = pattern.subn(" ", text)
        if count:
            counts.append({"kind": label, "count": count})
    return counts


def metadata_insights(item, today):
    checks = (
        (item["category_id"], "Choose a category for easier filtering."),
        (item["document_date"], "Add the issue date from the document."),
        (item["issuer"].strip(), "Record who issued this document."),
        (item["folder_id"] or item["tags"], "Add a tag or file this document in a folder."),
    )
    missing = [message for present, message in checks if not present]
    expiry = item["expires_on"]
    days = (expiry - today).days if expiry else None
    advice = []
    if days is not None and days < 0:
        advice.append("The recorded expiry date has passed. Check for a renewed copy.")
    elif days is not None and days <= 30:
        when = "today" if days == 0 else f"in {days} day{'s' if days != 1 else ''}"
        advice.append(f"Expires {when}. Review renewal steps and set a reminder.")
    suggestions = []
    for field in ("title", "issuer", "description"):
        value = item[field]
        kinds = []
        for kind, pattern in PATTERNS:
            value, count = pattern.subn("[masked]", value)
            if count:
                kinds.append(kind)
        if kinds:
            suggestions.append({"field": field, "kinds": kinds, "suggestion": value})
    return {
        "category_hint": None if item["category_id"] else category_hint(item["title"]),
        "completeness": 100 - 25 * len(missing),
        "recommendations": advice + missing,
        "sensitive_fields": suggestions,
    }
