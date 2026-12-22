from datetime import date

from app.services.warranties.assistant import claim_steps


def test_guidance_distinguishes_available_evidence_and_unrelated_claims():
    asset = {"documents": [{"kind": "invoice", "available": False}], "services": [],
             "claims": [{"status": "draft", "warranty_id": 2}]}
    warranty = {"id": 1, "status": "expiring_soon", "days_remaining": 0}
    steps = claim_steps(asset, warranty, date(2026, 12, 18))
    assert "today" in steps[0]
    assert any("invoice" in step for step in steps)
    assert all("existing draft" not in step for step in steps)
    asset["documents"][0]["available"] = True
    asset["claims"].append({"status": "information_required", "warranty_id": 1,
                            "expected_on": "2026-12-18"})
    steps = claim_steps(asset, warranty, date(2026, 12, 18))
    assert "information" in steps[0] and "follow-up" in steps[1]
    assert all("invoice" not in step for step in steps)
