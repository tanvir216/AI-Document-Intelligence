"""Document API router: upload, list, detail, status, correction, reprocess, delete.

Uploads are checked before the body is read in full: Content-Length is
rejected over MAX_UPLOAD_MB with 413, the body is then streamed in chunks
and aborted over the limit, and the content is validated by magic bytes
(file_validation.py), not just by extension.
"""
import os
import uuid

from fastapi import (APIRouter, BackgroundTasks, Depends, File, HTTPException,
                     Request, UploadFile)
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..config import MAX_UPLOAD_MB, UPLOAD_DIR
from ..database import get_db
from ..file_validation import validate_file_content
from ..models import Document, ExtractionResult, ProcessingHistory, ValidationError
from ..pipeline import process_document
from ..processing import ALLOWED_EXTS, detect_file_type
from ..schemas import CorrectionIn, DocumentOut, ExtractionOut, ValidationErrorOut
from ..validation import CROSS_CHECK_FIELDS, cross_document_check, validate_extraction

router = APIRouter(prefix="/api/documents", tags=["documents"])
os.makedirs(UPLOAD_DIR, exist_ok=True)


def _to_out(doc: Document) -> DocumentOut:
    ext = None
    if doc.extraction:
        e = doc.extraction
        ext = ExtractionOut(
            invoice_number=e.invoice_number, invoice_date=e.invoice_date,
            supplier_name=e.supplier_name, customer_name=e.customer_name,
            subtotal=e.subtotal, tax=e.tax, total=e.total, currency=e.currency,
            line_items=e.line_items or [], confidence=e.confidence or 0.0,
            field_confidences=e.field_confidences or {}, extractor=e.extractor,
            needs_review=e.needs_review)
    return DocumentOut(
        id=doc.id, filename=doc.filename, content_type=doc.content_type,
        file_size=doc.file_size, status=doc.status, file_type=doc.file_type,
        page_count=doc.page_count, created_at=doc.created_at,
        extraction=ext,
        validation_errors=[ValidationErrorOut(field=v.field, rule=v.rule,
                                              message=v.message, severity=v.severity)
                           for v in doc.validation_errors],
        extracted_text=(doc.extracted_text or "")[:5000])


def _get_or_404(db: Session, doc_id: int) -> Document:
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(404, "Document not found")
    return doc


@router.post("/upload", response_model=list[DocumentOut])
async def upload_documents(request: Request, background_tasks: BackgroundTasks,
                           files: list[UploadFile] = File(...),
                           db: Session = Depends(get_db)):
    if not files:
        raise HTTPException(400, "No files uploaded")
    # Reject an oversized body before reading it (413, not 400).
    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > MAX_UPLOAD_MB * 1024 * 1024 * max(len(files), 1):
                raise HTTPException(413, f"Upload too large (max {MAX_UPLOAD_MB} MB per file)")
        except ValueError:
            pass
    out = []
    for f in files:
        ext = os.path.splitext(f.filename or "")[1].lower()
        if ext not in ALLOWED_EXTS:
            raise HTTPException(400, f"Unsupported file type: {f.filename} ({ext or 'none'})")
        # Stream-read in chunks; abort as soon as the limit is exceeded
        # instead of loading the whole file into memory first.
        max_bytes = MAX_UPLOAD_MB * 1024 * 1024
        stored = f"{uuid.uuid4().hex}{ext}"
        path = os.path.join(UPLOAD_DIR, stored)
        size = 0
        head = b""
        try:
            with open(path, "wb") as fh:
                while True:
                    chunk = await f.read(1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > max_bytes:
                        fh.close()
                        os.remove(path)
                        raise HTTPException(413, f"File too large: {f.filename} (max {MAX_UPLOAD_MB} MB)")
                    if len(head) < 16:
                        head += chunk[:16 - len(head)]
                    fh.write(chunk)
        except HTTPException:
            raise
        if size == 0:
            os.remove(path)
            raise HTTPException(400, f"Empty file: {f.filename}")
        # Magic-byte check: a renamed .exe claiming to be a .pdf is rejected.
        with open(path, "rb") as fh:
            sample = fh.read(8192)
        try:
            validate_file_content(f.filename, sample)
        except ValueError as exc:
            os.remove(path)
            raise HTTPException(400, str(exc))
        doc = Document(filename=f.filename, stored_path=path,
                       content_type=f.content_type, file_size=size,
                       status="UPLOADED", file_type=detect_file_type(f.filename))
        db.add(doc)
        db.commit()
        db.refresh(doc)
        db.add(ProcessingHistory(document_id=doc.id, event="uploaded",
                                 detail=f.filename))
        db.commit()
        background_tasks.add_task(process_document, doc.id)
        out.append(_to_out(doc))
    return out


@router.get("", response_model=dict)
def list_documents(status: str | None = None, supplier: str | None = None,
                   q: str | None = None, skip: int = 0, limit: int = 20,
                   db: Session = Depends(get_db)):
    """Paginated list: ?skip=0&limit=20 (max 100).
    Response shape: {total, skip, limit, items: [DocumentOut, ...]}.
    Status/supplier filters are pushed into the DB query; the free-text
    `q` filter uses SQL LIKE over filename / extracted text / supplier /
    invoice number instead of loading every row into Python."""
    skip = max(skip, 0)
    limit = min(max(limit, 1), 100)
    query = db.query(Document).order_by(Document.created_at.desc())
    if status:
        query = query.filter(Document.status == status.upper())
    if supplier or q:
        query = query.outerjoin(ExtractionResult,
                                ExtractionResult.document_id == Document.id)
        if supplier:
            query = query.filter(ExtractionResult.supplier_name.ilike(f"%{supplier}%"))
        if q:
            ql = f"%{q}%"
            query = query.filter(or_(
                Document.filename.ilike(ql),
                Document.extracted_text.ilike(ql),
                ExtractionResult.supplier_name.ilike(ql),
                ExtractionResult.invoice_number.ilike(ql)))
    total = query.count()
    docs = query.offset(skip).limit(limit).all()
    return {"total": total, "skip": skip, "limit": limit,
            "items": [_to_out(d) for d in docs]}


def _cross_group(db: Session, invoice_number: str) -> dict:
    """One invoice_number group: its documents + matched/mismatched fields."""
    rows = (db.query(ExtractionResult)
            .join(Document, ExtractionResult.document_id == Document.id)
            .filter(ExtractionResult.invoice_number == invoice_number)
            .order_by(Document.created_at).all())
    docs = [{"document_id": r.document_id, "filename": r.document.filename,
             "file_type": r.document.file_type, "status": r.document.status,
             "invoice_date": r.invoice_date, "supplier_name": r.supplier_name,
             "subtotal": r.subtotal, "tax": r.tax, "total": r.total,
             "currency": r.currency} for r in rows]
    matched, mismatched = [], []
    for field in CROSS_CHECK_FIELDS:
        values = {str(d[field]) for d in docs if d[field] is not None}
        (matched if len(values) <= 1 else mismatched).append(field)
    return {"invoice_number": invoice_number, "documents": docs,
            "matched_fields": matched, "mismatched_fields": mismatched,
            "consistent": not mismatched}


@router.get("/cross-verification")
def cross_verification(db: Session = Depends(get_db)):
    """Group all extractions by invoice_number; for each group list the
    documents and which fields match / mismatch across them."""
    numbers = [n for (n,) in db.query(ExtractionResult.invoice_number)
               .filter(ExtractionResult.invoice_number.isnot(None))
               .distinct().all()]
    groups = [_cross_group(db, n) for n in numbers]
    return {"total_groups": len(groups),
            "mismatched_groups": sum(1 for g in groups if not g["consistent"]),
            "groups": groups}


@router.get("/{doc_id}/cross-check")
def cross_check_document(doc_id: int, db: Session = Depends(get_db)):
    """Cross-document check for one document: same invoice_number in other
    files, with per-field mismatches (rule cross_document_mismatch)."""
    doc = _get_or_404(db, doc_id)
    if not doc.extraction or not doc.extraction.invoice_number:
        return {"document_id": doc_id, "invoice_number": None,
                "other_documents": [], "mismatches": []}
    e = doc.extraction
    ext = {"invoice_number": e.invoice_number, "invoice_date": e.invoice_date,
           "supplier_name": e.supplier_name, "subtotal": e.subtotal,
           "tax": e.tax, "total": e.total, "currency": e.currency}
    mismatches = cross_document_check(ext, db, document_id=doc_id)
    group = _cross_group(db, e.invoice_number)
    others = [d for d in group["documents"] if d["document_id"] != doc_id]
    return {"document_id": doc_id, "invoice_number": e.invoice_number,
            "other_documents": others, "mismatches": mismatches,
            "consistent": not mismatches}


@router.get("/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, db: Session = Depends(get_db)):
    return _to_out(_get_or_404(db, doc_id))


@router.get("/{doc_id}/status")
def get_status(doc_id: int, db: Session = Depends(get_db)):
    doc = _get_or_404(db, doc_id)
    return {"id": doc.id, "filename": doc.filename, "status": doc.status,
            "error_message": doc.error_message,
            "needs_review": bool(doc.extraction and doc.extraction.needs_review)}


@router.patch("/{doc_id}", response_model=DocumentOut)
def correct_document(doc_id: int, patch: CorrectionIn, db: Session = Depends(get_db)):
    doc = _get_or_404(db, doc_id)
    if not doc.extraction:
        raise HTTPException(400, "Document has no extraction to correct yet")
    e = doc.extraction
    changes = {}
    for field in ("invoice_number", "invoice_date", "supplier_name", "customer_name",
                  "subtotal", "tax", "total", "currency"):
        v = getattr(patch, field)
        if v is not None and getattr(e, field) != v:
            changes[field] = (getattr(e, field), v)
            setattr(e, field, v)
    if patch.line_items is not None:
        changes["line_items"] = ("...", patch.line_items)
        e.line_items = [i.model_dump() for i in patch.line_items]
    # Re-validate after correction and update review flag / status.
    ext = {"invoice_number": e.invoice_number, "invoice_date": e.invoice_date,
           "supplier_name": e.supplier_name, "customer_name": e.customer_name,
           "subtotal": e.subtotal, "tax": e.tax, "total": e.total,
           "currency": e.currency, "line_items": e.line_items or []}
    errors = validate_extraction(ext, db=db, document_id=doc_id)
    errors += cross_document_check(ext, db, document_id=doc_id)
    db.query(ValidationError).filter(ValidationError.document_id == doc_id).delete()
    for er in errors:
        db.add(ValidationError(document_id=doc_id, field=er.get("field"),
                               rule=er["rule"], message=er["message"],
                               severity=er.get("severity", "error")))
    e.needs_review = bool(errors)
    doc.status = "NEEDS_REVIEW" if errors else "COMPLETED"
    db.add(ProcessingHistory(document_id=doc_id, event="corrected",
                             detail=f"fields changed: {', '.join(changes) or 'none'}"))
    db.commit()
    db.refresh(doc)
    return _to_out(doc)


@router.post("/{doc_id}/reprocess", response_model=DocumentOut)
def reprocess_document(doc_id: int, background_tasks: BackgroundTasks,
                       db: Session = Depends(get_db)):
    doc = _get_or_404(db, doc_id)
    doc.status = "PROCESSING"
    db.add(ProcessingHistory(document_id=doc_id, event="reprocessed"))
    db.commit()
    background_tasks.add_task(process_document, doc_id)
    db.refresh(doc)
    return _to_out(doc)


@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = _get_or_404(db, doc_id)
    try:
        if doc.stored_path and os.path.exists(doc.stored_path):
            os.remove(doc.stored_path)
    except OSError:
        pass
    db.delete(doc)
    db.commit()
    return {"deleted": doc_id}
