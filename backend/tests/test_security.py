"""Security tests: magic-byte validation, rate limiting, upload size (Task 11)."""
import io

from app.file_validation import sniff_kind, validate_file_content


def test_pdf_magic_ok():
    assert validate_file_content("a.pdf", b"%PDF-1.4 rest of file") == "pdf"


def test_xlsx_magic_ok():
    assert validate_file_content("a.xlsx", b"PK\x03\x04" + b"\x00" * 20) == "zip"


def test_xls_ole_magic_ok():
    assert validate_file_content("a.xls",
                                 b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 8) == "ole"


def test_renamed_exe_as_pdf_rejected():
    # MZ executable bytes claiming to be a PDF.
    with __import__("pytest").raises(ValueError, match="does not match"):
        validate_file_content("invoice.pdf", b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 40)


def test_renamed_png_as_pdf_rejected():
    with __import__("pytest").raises(ValueError):
        validate_file_content("invoice.pdf", b"\x89PNG\r\n\x1a\n" + b"\x00" * 20)


def test_csv_sniffed_as_text():
    assert sniff_kind(b"Invoice Number,Supplier,Total\nINV-1,Acme,100\n") == "csv"


def test_api_rejects_renamed_exe_upload(client):
    r = client.post("/api/documents/upload",
                    files=[("files", ("invoice.pdf",
                                      io.BytesIO(b"MZ\x90\x00" + b"\x00" * 100),
                                      "application/pdf"))])
    assert r.status_code == 400
    assert "does not match" in r.text


def test_rate_limit_returns_429(client):
    # 120 requests/min/IP overall: hammer /api/stats until 429 appears.
    got_429 = False
    for _ in range(130):
        r = client.get("/api/stats")
        if r.status_code == 429:
            got_429 = True
            assert "Retry-After" in r.headers
            break
    assert got_429, "expected a 429 after >120 requests in a minute"


def test_upload_rate_limit(client):
    # 10 uploads/min/IP: 11 tiny CSV uploads must eventually 429.
    payload = (b"Invoice Number,Supplier,Total\nINV-1,Acme,100\n")
    statuses = []
    for i in range(12):
        r = client.post("/api/documents/upload",
                        files=[("files", (f"inv{i}.csv", io.BytesIO(payload), "text/csv"))])
        statuses.append(r.status_code)
    assert 429 in statuses, statuses


def test_pagination_list(client):
    for i in range(3):
        client.post("/api/documents/upload",
                    files=[("files", (f"inv{i}.csv",
                                      io.BytesIO(b"Invoice Number,Supplier,Total\nINV-1,Acme,100\n"),
                                      "text/csv"))])
    r = client.get("/api/documents?limit=2")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["total"] >= 3
    assert len(body["items"]) == 2
    assert body["limit"] == 2
    r2 = client.get("/api/documents?skip=2&limit=2")
    assert len(r2.json()["items"]) >= 1
    # limit is capped at 100
    assert client.get("/api/documents?limit=500").json()["limit"] == 100


def test_search_pagination(client):
    client.post("/api/documents/upload",
                files=[("files", ("inv.csv",
                                  io.BytesIO(b"Invoice Number,Supplier,Total\nINV-1,Acme,100\n"),
                                  "text/csv"))])
    r = client.get("/api/search?q=Acme&limit=2")
    assert r.status_code == 200
    assert "total" in r.json()
    assert len(r.json()["results"]) <= 2
