"""Extraction tests: rule-based extractor on a known invoice (Task 2)."""
from app.extraction import extract_invoice
from tests.conftest import SAMPLE_TEXT


def test_extract_all_fields():
    ext = extract_invoice(SAMPLE_TEXT)
    assert ext["invoice_number"] == "INV-2026-001"
    assert ext["invoice_date"] == "2026-11-15"
    assert ext["supplier_name"] == "Acme Supplies Ltd"
    assert ext["customer_name"] == "Globex Corp"
    assert ext["subtotal"] == 350.00
    assert ext["tax"] == 35.00
    assert ext["total"] == 385.00
    assert ext["currency"] == "USD"
    assert len(ext["line_items"]) == 2
    assert ext["line_items"][0]["description"] == "Widget A"
    assert ext["confidence"] > 0.8


def test_missing_fields_are_null_not_invented():
    ext = extract_invoice("INVOICE\nSupplier: Only Supplier\nTotal: $10.00\n")
    assert ext["invoice_number"] is None
    assert ext["invoice_date"] is None
    assert ext["subtotal"] is None
    assert ext["total"] == 10.00
    assert ext["field_confidences"]["invoice_number"] == 0.0


def test_empty_text_returns_all_null():
    ext = extract_invoice("")
    assert ext["invoice_number"] is None
    assert ext["total"] is None
    assert ext["line_items"] == []
    assert ext["confidence"] == 0.0
