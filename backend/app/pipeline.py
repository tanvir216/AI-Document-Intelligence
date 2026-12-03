import logging

from .config import OPENAI_API_KEY, OPENAI_MODEL
from .database import SessionLocal
from .extraction import extract_invoice, split_invoices
from .llm import extract_with_llm, merge_llm_extraction
from .models import Document, ExtractionResult, ProcessingHistory, ValidationError
from .processing import ProcessingError, extract_text
from .validation import cross_document_check, validate_extraction

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3


def _history(db, doc_id, event, detail=None):
    db.add(ProcessingHistory(document_id=doc_id, event=event, detail=detail))


def _extract_fields(text: str) -> dict:
    ext = extract_invoice(text)
    if OPENAI_API_KEY:
        llm_ext = extract_with_llm(text, OPENAI_API_KEY, OPENAI_MODEL)
        if llm_ext:
            ext = merge_llm_extraction(ext, llm_ext)
    return ext


def _save_result(db, doc: Document, ext: dict) -> list:
    errors = validate_extraction(ext, db=db, document_id=doc.id)
    errors += cross_document_check(ext, db, document_id=doc.id)
    ext["needs_review"] = bool(errors)
    db.query(ExtractionResult).filter(ExtractionResult.document_id == doc.id).delete()
    db.query(ValidationError).filter(ValidationError.document_id == doc.id).delete()
    db.add(ExtractionResult(
        document_id=doc.id, invoice_number=ext.get("invoice_number"),
        invoice_date=ext.get("invoice_date"), supplier_name=ext.get("supplier_name"),
        customer_name=ext.get("customer_name"), subtotal=ext.get("subtotal"),
        tax=ext.get("tax"), total=ext.get("total"), currency=ext.get("currency"),
        line_items=ext.get("line_items") or [], confidence=ext.get("confidence", 0.0),
        field_confidences=ext.get("field_confidences") or {},
        extractor=ext.get("extractor", "rule-based"),
        needs_review=ext["needs_review"], raw_json=ext))
    for e in errors:
        db.add(ValidationError(document_id=doc.id, field=e.get("field"),
                               rule=e["rule"], message=e["message"],
                               severity=e.get("severity", "error")))
    doc.status = "NEEDS_REVIEW" if errors else "COMPLETED"
    _history(db, doc.id, "completed",
             f"extractor={ext.get('extractor')} confidence={ext.get('confidence')} errors={len(errors)}")
    return errors


def process_document(doc_id: int):
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if doc is not None and doc.parent_id:
            doc_id = doc.parent_id
    finally:
        db.close()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if _process_once(doc_id, attempt):
            return
        if attempt < MAX_ATTEMPTS:
            logger.warning("Retrying document %s (attempt %d/%d)",
                           doc_id, attempt + 1, MAX_ATTEMPTS)


def _process_once(doc_id: int, attempt: int = 1) -> bool:
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return True
        for child in db.query(Document).filter(Document.parent_id == doc_id).all():
            db.delete(child)
        doc.status = "PROCESSING"
        _history(db, doc_id, "processing_started", f"attempt {attempt}/{MAX_ATTEMPTS}")
        db.commit()
        try:
            text, meta = extract_text(doc.stored_path, doc.filename)
            doc.page_count = meta.get("page_count")
        except ProcessingError as exc:
            doc.status = "FAILED"
            doc.error_message = str(exc)
            _history(db, doc_id, "failed", str(exc))
            db.commit()
            return True

        doc.error_message = None
        segments = split_invoices(text)
        doc.extracted_text = segments[0]
        _save_result(db, doc, _extract_fields(segments[0]))
        db.commit()

        total_segments = len(segments)
        for idx, seg in enumerate(segments[1:], start=2):
            child = Document(
                filename=f"{doc.filename} [invoice {idx}/{total_segments}]",
                stored_path=doc.stored_path, content_type=doc.content_type,
                file_size=doc.file_size, file_type=doc.file_type,
                page_count=doc.page_count, extracted_text=seg,
                status="PROCESSING", parent_id=doc.id)
            db.add(child)
            db.flush()
            _history(db, child.id, "split_from_parent", f"document {doc.id}")
            _save_result(db, child, _extract_fields(seg))
            db.commit()
        if total_segments > 1:
            _history(db, doc_id, "split", f"{total_segments} invoices found in file")
            db.commit()
        return True
    except Exception as exc:
        logger.exception("Processing failed for document %s (attempt %d)", doc_id, attempt)
        try:
            db.rollback()
            doc = db.query(Document).filter(Document.id == doc_id).first()
            if doc:
                doc.status = "FAILED"
                doc.error_message = str(exc)
                _history(db, doc_id, "attempt_failed", f"attempt {attempt}: {exc}")
                db.commit()
        except Exception:
            db.rollback()
        return False
    finally:
        db.close()