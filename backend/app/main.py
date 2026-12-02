"""FastAPI app: health, stats, search, document router. OpenAPI at /docs."""
import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Document, ExtractionResult
from .routers.documents import router as documents_router
from .search import keyword_search, semantic_search

Base.metadata.create_all(bind=engine)

app = FastAPI(title="AI Document Intelligence System",
              description="Upload invoices (PDF/image/spreadsheet/CSV), extract structured data, validate, search.",
              version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(documents_router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-document-intelligence"}


@app.get("/api/stats")
def stats(db: Session = Depends(get_db)):
    total = db.query(func.count(Document.id)).scalar() or 0
    by_status = {s: c for s, c in db.query(Document.status, func.count(Document.id))
                 .group_by(Document.status).all()}
    needs_review = db.query(func.count(ExtractionResult.id)).filter(
        ExtractionResult.needs_review.is_(True)).scalar() or 0
    avg_conf = db.query(func.avg(ExtractionResult.confidence)).scalar()
    total_amount = db.query(func.sum(ExtractionResult.total)).scalar()
    return {"total_documents": total, "by_status": by_status,
            "needs_review": needs_review,
            "avg_confidence": round(float(avg_conf), 3) if avg_conf is not None else None,
            "total_amount": round(float(total_amount), 2) if total_amount else 0.0}


@app.get("/api/search")
def search(q: str = "", supplier: str = "", status: str = "",
           min_total: float | None = None, max_total: float | None = None,
           semantic: bool = False, db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    if supplier:
        docs = [d for d in docs if d.extraction and supplier.lower() in (d.extraction.supplier_name or "").lower()]
    if status:
        docs = [d for d in docs if d.status == status.upper()]
    if min_total is not None:
        docs = [d for d in docs if d.extraction and d.extraction.total is not None and d.extraction.total >= min_total]
    if max_total is not None:
        docs = [d for d in docs if d.extraction and d.extraction.total is not None and d.extraction.total <= max_total]
    results = []
    if q:
        if semantic:
            ranked = semantic_search(docs, q)
            results = [{"document_id": d.id, "filename": d.filename, "status": d.status,
                        "score": round(s, 3),
                        "supplier": d.extraction.supplier_name if d.extraction else None,
                        "invoice_number": d.extraction.invoice_number if d.extraction else None,
                        "total": d.extraction.total if d.extraction else None}
                       for d, s in ranked]
        else:
            results = [{"document_id": d.id, "filename": d.filename, "status": d.status,
                        "score": 1.0,
                        "supplier": d.extraction.supplier_name if d.extraction else None,
                        "invoice_number": d.extraction.invoice_number if d.extraction else None,
                        "total": d.extraction.total if d.extraction else None}
                       for d in keyword_search(docs, q)]
    else:
        results = [{"document_id": d.id, "filename": d.filename, "status": d.status,
                    "score": 1.0,
                    "supplier": d.extraction.supplier_name if d.extraction else None,
                    "invoice_number": d.extraction.invoice_number if d.extraction else None,
                    "total": d.extraction.total if d.extraction else None}
                   for d in docs]
    return {"query": q, "semantic": semantic, "count": len(results), "results": results}
