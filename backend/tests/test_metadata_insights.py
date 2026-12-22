from datetime import date

from app.services.documents.insights import category_hint, metadata_insights, sensitive_counts


def test_health_and_suggestions_without_mutating_input():
    today = date(2026, 12, 18)
    item = dict(title="ABCDE1234F", issuer=" ", description="test@example.invalid 1234 5678 9012",
                expires_on=today, document_date=None, category_id=None, tags=[], folder_id=None)
    result = metadata_insights(item, today)
    assert result["completeness"] == 0
    assert "today" in result["recommendations"][0]
    assert [field["suggestion"] for field in result["sensitive_fields"]] == ["[masked]", "[masked] [masked]"]
    assert item["title"] == "ABCDE1234F"
    item.update(title="Receipt", issuer="Shop", description="", expires_on=None,
                document_date=today, category_id="category", tags=["tag"])
    assert metadata_insights(item, today) == {
        "completeness": 100, "recommendations": [], "sensitive_fields": [], "category_hint": None,
    }


def test_sensitive_content_and_ambiguous_category():
    counts = sensitive_counts("ABCDE1234F a@example.invalid ABCD0123456 1234 5678 9012")
    assert {match["kind"] for match in counts} == {"email", "PAN-like identifier", "bank code", "long number"}
    assert all(match["count"] == 1 for match in counts)
    assert category_hint("Invoice-2026.pdf") == "invoice"
    assert category_hint("Warranty invoice") is None
    assert category_hint("वाहन बीमा") == "insurance"
