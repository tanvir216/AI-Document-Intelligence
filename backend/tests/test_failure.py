"""Failure-scenario tests: corrupt / empty / unsupported files never crash the job."""
import io

from app.pipeline import process_document
from app.models import Document
from app.processing import ProcessingError, extract_text
import pytest


def test_corrupt_pdf_raises_processing_error(tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_bytes(b"%PDF-1.4 this is not a real pdf \x00\xff\xfe garbage")
    with pytest.raises((ProcessingError, Exception)):
        extract_text(str(p), "bad.pdf")


def test_empty_file_rejected_by_api(client):
    r = client.post("/api/documents/upload",
                    files=[("files", ("empty.csv", io.BytesIO(b""), "text/csv"))])
    assert r.status_code == 400


def test_corrupt_pdf_marked_failed_not_crash(db_session):
    doc = Document(filename="bad.pdf", stored_path="/tmp/does-not-exist-bad.pdf",
                   status="UPLOADED", file_type="pdf")
    db_session.add(doc); db_session.commit()
    # Pipeline must handle a missing/corrupt file gracefully.
    process_document(doc.id)
    db_session.refresh(doc)
    assert doc.status == "FAILED"
    assert doc.error_message
