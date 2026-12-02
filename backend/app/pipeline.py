"""Background processing pipeline for one document.

Runs via FastAPI BackgroundTasks (production alternative: Redis + Celery/BullMQ
worker — see docs/architecture.md). Steps: extract text -> extract invoice
fields (LLM if configured, else rule-based) -> validate -> persist results.
Any failure marks the document FAILED with the error message; the job never
crashes the server.
"""
import logging
import os

from .config import OPENAI_API_KEY, OPENAI_MODEL
from .database import SessionLocal
from .extraction import extract_invoice
from .llm import extract_with_llm
from .models import Document, ExtractionResult, ProcessingHistory, ValidationError
from .processing import ProcessingError, extract_text
from .validation import validate_extraction

logger = logging.getLogger(__name__)


def _history(db, doc_id, event, detail=None):
    db.add(ProcessingHistory(document_id=doc_id, event=event, detail=detail))


def process_document(doc_id: int):
    db = SessionLocal()
    try:
        doc = db.query(Document).filter(Document.id == doc_id).first()
        if not doc:
            return
        doc.status = "PROCESSING"
        _history(db, doc_id, "processing_started")
        db.commit()
        try:
            text, meta = extract_text(doc.stored_path, doc.filename)
            doc.extracted_text = text
            doc.page_count = meta.get("page_count")
        except ProcessingError as exc:
            doc.status = "FAILED"
            doc.error_message = str(exc)
            _history(db, doc_id, "failed", str(exc))
            db.commit()
            return

        ext = extract_invoice(text)
        if OPENAI_API_KEY:
            llm_ext = extract_with_llm(text, OPENAI_API_KEY, OPENAI_MODEL)
            if llm_ext:
                # LLM fills only fields the rule-based extractor missed.
                for k, v in llm_ext.items():
                    if k in ("extractor", "confidence", "field_confidences"):
                        continue
                    if ext.get(k) in (None, "", []) and v not in (None, "", []):
                        ext[k] = v
                ext["extractor"] = "llm-assisted"

        errors = validate_extraction(ext, db=db, document_id=doc_id)
        ext["needs_review"] = bool(errors)

        # Replace previous results (reprocess path).
        db.query(ExtractionResult).filter(ExtractionResult.document_id == doc_id).delete()
        db.query(ValidationError).filter(ValidationError.document_id == doc_id).delete()
        db.add(ExtractionResult(
            document_id=doc_id, invoice_number=ext.get("invoice_number"),
            invoice_date=ext.get("invoice_date"), supplier_name=ext.get("supplier_name"),
            customer_name=ext.get("customer_name"), subtotal=ext.get("subtotal"),
            tax=ext.get("tax"), total=ext.get("total"), currency=ext.get("currency"),
            line_items=ext.get("line_items") or [], confidence=ext.get("confidence", 0.0),
            field_confidences=ext.get("field_confidences") or {},
            extractor=ext.get("extractor", "rule-based"),
            needs_review=ext["needs_review"], raw_json=ext))
        for e in errors:
            db.add(ValidationError(document_id=doc_id, field=e.get("field"),
                                   rule=e["rule"], message=e["message"],
                                   severity=e.get("severity", "error")))
        doc.status = "NEEDS_REVIEW" if errors else "COMPLETED"
        _history(db, doc_id, "completed",
                 f"extractor={ext.get('extractor')} confidence={ext.get('confidence')} errors={len(errors)}")
        db.commit()
    except Exception as exc:  # last-resort guard: never crash the worker
        logger.exception("Processing failed for document %s", doc_id)
        try:
            doc = db.query(Document).filter(Document.id == doc_id).first()
            if doc:
                doc.status = "FAILED"
                doc.error_message = str(exc)
                _history(db, doc_id, "failed", str(exc))
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()
