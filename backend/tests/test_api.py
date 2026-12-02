"""API tests with TestClient (Task 4/5)."""
import io
import time

from tests.conftest import SAMPLE_TEXT


def _wait_status(client, doc_id, timeout=10):
    for _ in range(int(timeout * 10)):
        r = client.get(f"/api/documents/{doc_id}/status")
        if r.json()["status"] in ("COMPLETED", "NEEDS_REVIEW", "FAILED"):
            return r.json()["status"]
        time.sleep(0.1)
    return r.json()["status"]


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_upload_csv_and_extract(client):
    files = [("files", ("inv.csv", io.BytesIO(
        b"Invoice Number,Invoice Date,Supplier,Customer,Subtotal,Tax,Total\n"
        b"INV-2026-001,2026-11-15,Acme Supplies Ltd,Globex Corp,350.00,35.00,385.00\n"),
        "text/csv"))]
    r = client.post("/api/documents/upload", files=files)
    assert r.status_code == 200, r.text
    doc_id = r.json()[0]["id"]
    assert _wait_status(client, doc_id) in ("COMPLETED", "NEEDS_REVIEW")
    detail = client.get(f"/api/documents/{doc_id}").json()
    assert detail["extraction"]["invoice_number"] == "INV-2026-001"
    assert detail["extraction"]["total"] == 385.00


def test_upload_unsupported_type_rejected(client):
    r = client.post("/api/documents/upload",
                    files=[("files", ("x.txt", io.BytesIO(b"hi"), "text/plain"))])
    assert r.status_code == 400


def test_list_search_stats(client):
    client.post("/api/documents/upload",
                files=[("files", ("inv.csv", io.BytesIO(
                    b"Invoice Number,Supplier,Total\nINV-1,Acme,100\n"), "text/csv"))])
    assert client.get("/api/documents").status_code == 200
    assert client.get("/api/search?q=Acme").json()["count"] >= 1
    assert client.get("/api/search?q=Acme&semantic=true").status_code == 200
    assert client.get("/api/stats").json()["total_documents"] >= 1


def test_correction_and_reprocess_and_delete(client):
    r = client.post("/api/documents/upload",
                    files=[("files", ("inv.csv", io.BytesIO(
                        b"Invoice Number,Supplier,Total\nINV-2,Acme,100\n"), "text/csv"))])
    doc_id = r.json()[0]["id"]
    _wait_status(client, doc_id)
    r = client.patch(f"/api/documents/{doc_id}", json={"total": 120.0})
    assert r.status_code == 200
    assert r.json()["extraction"]["total"] == 120.0
    r = client.post(f"/api/documents/{doc_id}/reprocess")
    assert r.status_code == 200
    r = client.delete(f"/api/documents/{doc_id}")
    assert r.status_code == 200
    assert client.get(f"/api/documents/{doc_id}").status_code == 404
