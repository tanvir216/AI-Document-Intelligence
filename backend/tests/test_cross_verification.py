"""Cross-document verification tests (PDF-PDF / PDF-Excel, Task: scenario).

Same invoice_number in two files: fields are compared; a differing field
produces a cross_document_mismatch error naming both documents and values.
"""
import io
import time

from app.models import Document, ExtractionResult
from app.validation import cross_document_check


def _seed(db_session, filename, file_type, inv_no, total, date="2026-11-15",
          supplier="Acme", subtotal=100.0, tax=10.0, currency="USD"):
    doc = Document(filename=filename, stored_path=f"/tmp/{filename}",
                   status="COMPLETED", file_type=file_type)
    db_session.add(doc)
    db_session.commit()
    db_session.add(ExtractionResult(
        document_id=doc.id, invoice_number=inv_no, invoice_date=date,
        supplier_name=supplier, subtotal=subtotal, tax=tax, total=total,
        currency=currency, line_items=[], needs_review=False))
    db_session.commit()
    return doc


def _ext(inv_no, total, date="2026-11-15", supplier="Acme", subtotal=100.0,
         tax=10.0, currency="USD"):
    return {"invoice_number": inv_no, "invoice_date": date,
            "supplier_name": supplier, "subtotal": subtotal, "tax": tax,
            "total": total, "currency": currency, "line_items": []}


def test_same_invoice_pdf_xlsx_same_total_no_mismatch(db_session):
    _seed(db_session, "a.pdf", "pdf", "INV-1", 110.0)
    errs = cross_document_check(_ext("INV-1", 110.0), db_session, document_id=999)
    assert errs == []


def test_same_invoice_pdf_xlsx_different_total_mismatch(db_session):
    _seed(db_session, "a.pdf", "pdf", "INV-1", 110.0)
    errs = cross_document_check(_ext("INV-1", 120.0), db_session, document_id=999)
    assert any(e["rule"] == "cross_document_mismatch" and e["field"] == "total"
               for e in errs)
    msg = [e for e in errs if e["field"] == "total"][0]["message"]
    assert "120" in msg and "110" in msg and "a.pdf" in msg
    assert all(e["severity"] == "error" for e in errs)


def test_pdf_vs_pdf_different_date_mismatch(db_session):
    _seed(db_session, "a.pdf", "pdf", "INV-1", 110.0, date="2026-11-15")
    errs = cross_document_check(_ext("INV-1", 110.0, date="2026-11-20"),
                                db_session, document_id=999)
    assert any(e["rule"] == "cross_document_mismatch" and e["field"] == "invoice_date"
               for e in errs)


def test_no_other_document_no_mismatch(db_session):
    assert cross_document_check(_ext("INV-9", 50.0), db_session, document_id=999) == []


def test_cross_verification_endpoint_flags_pair(client, db_session):
    # Upload the same invoice as PDF and XLSX with different totals via the
    # pipeline path: seed two documents, then ask the endpoint.
    _seed(db_session, "inv.pdf", "pdf", "INV-77", 110.0)
    _seed(db_session, "inv.xlsx", "spreadsheet", "INV-77", 130.0)
    r = client.get("/api/documents/cross-verification")
    assert r.status_code == 200, r.text
    groups = {g["invoice_number"]: g for g in r.json()["groups"]}
    assert "INV-77" in groups
    assert groups["INV-77"]["consistent"] is False
    assert "total" in groups["INV-77"]["mismatched_fields"]
    assert len(groups["INV-77"]["documents"]) == 2


def test_cross_check_endpoint_for_one_document(client, db_session):
    doc = _seed(db_session, "inv.pdf", "pdf", "INV-88", 110.0)
    _seed(db_session, "inv.xlsx", "spreadsheet", "INV-88", 110.0)
    r = client.get(f"/api/documents/{doc.id}/cross-check")
    assert r.status_code == 200, r.text
    assert r.json()["consistent"] is True
    assert r.json()["mismatches"] == []


def test_pipeline_flags_cross_mismatch(client, db_session):
    """Uploading a CSV whose invoice already exists as PDF with a different
    total must end NEEDS_REVIEW with a cross_document_mismatch error."""
    _seed(db_session, "inv.pdf", "pdf", "INV-55", 110.0)
    files = [("files", ("inv.csv", io.BytesIO(
        b"Invoice Number,Invoice Date,Supplier,Customer,Subtotal,Tax,Total\n"
        b"INV-55,2026-11-15,Acme,Globex,100.00,10.00,150.00\n"), "text/csv"))]
    r = client.post("/api/documents/upload", files=files)
    assert r.status_code == 200, r.text
    doc_id = r.json()[0]["id"]
    for _ in range(50):
        st = client.get(f"/api/documents/{doc_id}/status").json()["status"]
        if st in ("COMPLETED", "NEEDS_REVIEW", "FAILED"):
            break
        time.sleep(0.1)
    assert st == "NEEDS_REVIEW", st
    detail = client.get(f"/api/documents/{doc_id}").json()
    assert any(e["rule"] == "cross_document_mismatch"
               for e in detail["validation_errors"])
