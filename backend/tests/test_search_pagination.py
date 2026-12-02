
from datetime import datetime, timedelta

from app.models import Document, ExtractionResult

def _seed(db_session):
    base = datetime(2026, 1, 1)

    target = Document(filename="zebra-invoice.csv", stored_path="/tmp/zebra.csv",
                      content_type="text/csv", file_size=10, status="COMPLETED",
                      file_type="csv",
                      extracted_text="Zebra Unique Supplier invoice for rare widgets",
                      created_at=base)
    db_session.add(target)
    db_session.flush()
    db_session.add(ExtractionResult(
        document_id=target.id, invoice_number="INV-ZEBRA-001",
        supplier_name="Zebra Unique Supplier", customer_name="Globex",
        subtotal=100.0, tax=10.0, total=110.0, currency="USD",
        line_items=[{"description": "Rare widget", "quantity": 1,
                     "unit_price": 100.0, "amount": 100.0}],
        confidence=0.9, extractor="rule-based"))
    for i in range(24):
        d = Document(filename=f"filler-{i:02d}.csv", stored_path="/tmp/f.csv",
                     content_type="text/csv", file_size=10, status="COMPLETED",
                     file_type="csv", extracted_text="filler invoice",
                     created_at=base + timedelta(days=i + 1))
        db_session.add(d)
        db_session.flush()
        db_session.add(ExtractionResult(
            document_id=d.id, invoice_number=f"INV-FILLER-{i:02d}",
            supplier_name="Filler Corp", customer_name="Globex",
            subtotal=10.0, tax=1.0, total=11.0, currency="USD",
            line_items=[], confidence=0.9, extractor="rule-based"))
    db_session.commit()
    return target.id

def test_keyword_search_finds_document_beyond_first_page(client, db_session):
    target_id = _seed(db_session)
    r = client.get("/api/search?q=Zebra&limit=20")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1, body
    assert body["count"] == 1
    assert body["results"][0]["document_id"] == target_id
    assert body["results"][0]["invoice_number"] == "INV-ZEBRA-001"

    r2 = client.get("/api/search?q=Zebra&limit=20&skip=20")
    assert r2.json()["total"] == 1
    assert r2.json()["count"] == 0

def test_semantic_search_finds_document_beyond_first_page(client, db_session):
    target_id = _seed(db_session)
    r = client.get("/api/search?q=Zebra&semantic=true&limit=20")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] == 1, body
    assert body["results"][0]["document_id"] == target_id
