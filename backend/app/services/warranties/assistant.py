"""Derive claim preparation steps from the current owner's asset detail."""

from datetime import date


def claim_steps(asset, warranty, today):
    steps = []
    claims = [c for c in asset["claims"] if c["warranty_id"] == warranty["id"]]
    pending = [c for c in claims if c["status"] not in {"cancelled", "closed", "denied"}]
    if any(c["status"] == "information_required" for c in pending):
        steps.append("Review the provider's request for information before opening another claim.")
    if any(c.get("expected_on") and date.fromisoformat(c["expected_on"]) <= today
           for c in pending if c["status"] != "draft"):
        steps.append("A follow-up is due. Contact the provider and record the response.")
    if any(c["status"] == "draft" for c in pending):
        steps.append("Review the existing draft in Warranty claims before starting another.")
    status = warranty["status"]
    if status in {"expired", "cancelled", "upcoming"}:
        steps.append("Compare the incident date with the coverage dates and confirm eligibility with the provider.")
    elif status == "expiring_soon":
        remaining = warranty["days_remaining"]
        timing = "today" if remaining == 0 else f"in {remaining} day{'s' if remaining != 1 else ''}"
        steps.append(f"Recorded coverage ends {timing}. Ask the provider about the filing deadline.")
    elif status == "unknown_expiry":
        steps.append("Confirm the coverage end date with the provider.")
    if not asset.get("purchased_on"):
        steps.append("Record the purchase date from the original receipt.")
    evidence = {d["kind"] for d in asset["documents"] if d["available"]}
    if not evidence.intersection({"invoice", "receipt"}):
        steps.append("Locate a purchase receipt or invoice and link it to this asset.")
    if not warranty.get("document_id") and "warranty" not in evidence:
        steps.append("Locate the warranty terms and check exclusions for this issue.")
    if asset["services"]:
        steps.append("Check the service history for related repairs and include relevant dates.")
    if not pending:
        steps.append("Record the issue and incident date in a draft. Review it before contacting the provider.")
    return steps
