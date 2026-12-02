"""Validation tests (Task 3)."""
from app.validation import validate_extraction


def _base(**over):
    d = {"invoice_number": "INV-1", "invoice_date": "2026-11-15",
         "supplier_name": "Acme", "customer_name": "Globex",
         "subtotal": 100.0, "tax": 10.0, "total": 110.0, "currency": "USD",
         "line_items": [{"description": "A", "quantity": 1, "unit_price": 100.0, "amount": 100.0}]}
    d.update(over)
    return d


def test_valid_invoice_has_no_errors():
    assert validate_extraction(_base()) == []


def test_missing_required_fields():
    errs = validate_extraction(_base(invoice_number=None, supplier_name=None))
    rules = {e["rule"] for e in errs}
    assert "missing_field" in rules
    assert any(e["field"] == "invoice_number" for e in errs)


def test_total_mismatch():
    errs = validate_extraction(_base(total=999.0))
    assert any(e["rule"] == "total_mismatch" for e in errs)


def test_total_within_tolerance_passes():
    assert validate_extraction(_base(total=110.005)) == []


def test_line_item_sum_mismatch():
    errs = validate_extraction(_base(line_items=[{"description": "A", "quantity": 1, "unit_price": 50.0, "amount": 50.0}]))
    assert any(e["rule"] == "line_item_sum_mismatch" for e in errs)


def test_negative_amount():
    errs = validate_extraction(_base(total=-5.0, subtotal=100.0, tax=10.0))
    assert any(e["rule"] == "negative_amount" for e in errs)


def test_future_date_is_warning():
    errs = validate_extraction(_base(invoice_date="2999-01-01"))
    assert any(e["rule"] == "future_date" and e["severity"] == "warning" for e in errs)


def test_duplicate_invoice(db_session):
    from app.models import Document, ExtractionResult
    doc = Document(filename="a.pdf", stored_path="/tmp/a.pdf", status="COMPLETED")
    db_session.add(doc); db_session.commit()
    db_session.add(ExtractionResult(document_id=doc.id, invoice_number="INV-1",
                                    supplier_name="Acme", total=110.0))
    db_session.commit()
    errs = validate_extraction(_base(), db=db_session, document_id=999)
    assert any(e["rule"] == "duplicate_invoice" for e in errs)
