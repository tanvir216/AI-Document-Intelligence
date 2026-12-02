"""Document API router: upload, list, detail, status, correction, reprocess, delete."""
import os
import shutil
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import MAX_UPLOAD_MB, UPLOAD_DIR
from ..database import get_db
from ..models import Document, ExtractionResult, ProcessingHistory, ValidationError
from ..pipeline import process_document
from ..processing import ALLOWED_EXTS, detect_file_type
from ..schemas import CorrectionIn, DocumentOut, ExtractionOut, ValidationErrorOut
from ..validation import validate_extraction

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
async def upload_documents(background_tasks: BackgroundTasks,
                           files: list[UploadFile] = File(...),
                           db: Session = Depends(get_db)):
    if not files:
        raise HTTPException(400, "No files uploaded")
    out = []
    for f in files:
        ext = os.path.splitext(f.filename or "")[1].lower()
        if ext not in ALLOWED_EXTS:
            raise HTTPException(400, f"Unsupported file type: {f.filename} ({ext or 'none'})")
        data = await f.read()
        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
            raise HTTPException(400, f"File too large: {f.filename} (max {MAX_UPLOAD_MB} MB)")
        if not data:
            raise HTTPException(400, f"Empty file: {f.filename}")
        stored = f"{uuid.uuid4().hex}{ext}"
        path = os.path.join(UPLOAD_DIR, stored)
        with open(path, "wb") as fh:
            fh.write(data)
        doc = Document(filename=f.filename, stored_path=path,
                       content_type=f.content_type, file_size=len(data),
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


@router.get("", response_model=list[DocumentOut])
def list_documents(status: str | None = None, supplier: str | None = None,
                   q: str | None = None, db: Session = Depends(get_db)):
    query = db.query(Document).order_by(Document.created_at.desc())
    if status:
        query = query.filter(Document.status == status.upper())
    docs = query.all()
    if supplier:
        docs = [d for d in docs if d.extraction and supplier.lower() in (d.extraction.supplier_name or "").lower()]
    if q:
        ql = q.lower()
        docs = [d for d in docs if ql in d.filename.lower()
                or ql in (d.extracted_text or "").lower()
                or (d.extraction and ql in (d.extraction.supplier_name or "").lower())
                or (d.extraction and ql in (d.extraction.invoice_number or "").lower())]
    return [_to_out(d) for d in docs]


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
