# Path: backend/app/main.py
"""FastAPI app: health, stats, search, document router. OpenAPI at /docs.

Security: CORS restricted to ALLOWED_ORIGINS (default localhost:5173),
in-memory rate limiting, optional X-API-Key auth when API_KEY is set,
upload size + magic-byte checks live in routers/documents.py.
Startup recovery: documents stuck in UPLOADED/PROCESSING are requeued.
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import ALLOWED_ORIGINS, ALLOW_CREDENTIALS, API_KEY
from .database import Base, SessionLocal, engine, get_db
from .models import Document, ExtractionResult
from .rate_limit import rate_limit_middleware
from .routers.documents import router as documents_router
from .search import keyword_search, semantic_search

Base.metadata.create_all(bind=engine)

@asynccontextmanager
async def lifespan(app: FastAPI):

    from . import pipeline as _pipeline
    from .pipeline import process_document
    db = _pipeline.SessionLocal()
    try:
        stuck = (db.query(Document)
                 .filter(Document.status.in_(["UPLOADED", "PROCESSING"])).all())
        for doc in stuck:
            doc.status = "UPLOADED"
        db.commit()
        stuck_ids = [d.id for d in stuck]
    finally:
        db.close()
    for doc_id in stuck_ids:
        try:
            process_document(doc_id)
        except Exception:
            pass
    yield

app = FastAPI(title="AI Document Intelligence System",
              description="Upload invoices (PDF/image/spreadsheet/CSV), extract structured data, validate, search.",
              version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS,
                   allow_credentials=ALLOW_CREDENTIALS,
                   allow_methods=["*"], allow_headers=["*"])
app.middleware("http")(rate_limit_middleware)

@app.middleware("http")
async def api_key_middleware(request: Request, call_next):
    """Optional API-key auth: if API_KEY is set, /api/* needs X-API-Key.
    Default off, so local dev works without a key. /health stays public."""
    if API_KEY and request.url.path.startswith("/api/"):
        if request.headers.get("x-api-key") != API_KEY:
            return JSONResponse({"detail": "Missing or invalid X-API-Key header"},
                                status_code=401)
    return await call_next(request)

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

def _paginate(query, skip: int, limit: int):
    """Clamp pagination params and return (total, items). limit max 100."""
    skip = max(skip, 0)
    limit = min(max(limit, 1), 100)
    total = query.count()
    return total, query.offset(skip).limit(limit).all()

@app.get("/api/search")
def search(q: str = "", supplier: str = "", status: str = "",
           min_total: float | None = None, max_total: float | None = None,
           semantic: bool = False, skip: int = 0, limit: int = 20,
           db: Session = Depends(get_db)):
    """Keyword / TF-IDF semantic search. Paginated: ?skip=0&limit=20 (max 100).
    Response: {query, semantic, total, skip, limit, results: [...]}.
    Status/supplier/total filters are pushed into the DB query.
    FIX (audit 2026-12-03): when `q` is given, filtering + ranking run over
    ALL documents matching the DB filters FIRST, and pagination is applied
    to the ranked results afterwards. The old code paginated the DB query
    (default limit 20) before keyword/semantic ranking, so a match sitting
    beyond the first page could never be found. `total` is now the number
    of documents matching `q`, not the pre-search page size.
    With no `q`, the DB query is still paginated directly (no ranking to do).
    Note: ranking in Python over all filtered rows is fine at assignment
    scale; for thousands of documents/day in production, push the keyword
    filter into SQL (see list_documents) and use a vector index for
    semantic search (docs/architecture.md)."""
    skip = max(skip, 0)
    limit = min(max(limit, 1), 100)
    query = db.query(Document).order_by(Document.created_at.desc())
    if status:
        query = query.filter(Document.status == status.upper())
    if supplier or min_total is not None or max_total is not None:
        query = query.join(ExtractionResult,
                           ExtractionResult.document_id == Document.id)
        if supplier:
            query = query.filter(ExtractionResult.supplier_name.ilike(f"%{supplier}%"))
        if min_total is not None:
            query = query.filter(ExtractionResult.total >= min_total)
        if max_total is not None:
            query = query.filter(ExtractionResult.total <= max_total)
    if not q:
        total, docs = _paginate(query, skip, limit)
        results = [{"document_id": d.id, "filename": d.filename, "status": d.status,
                    "score": 1.0,
                    "supplier": d.extraction.supplier_name if d.extraction else None,
                    "invoice_number": d.extraction.invoice_number if d.extraction else None,
                    "total": d.extraction.total if d.extraction else None}
                   for d in docs]
        return {"query": q, "semantic": semantic, "total": total,
                "skip": skip, "limit": limit,
                "count": len(results), "results": results}

    candidates = query.all()
    if semantic:
        ranked = semantic_search(candidates, q)
    else:
        ranked = [(d, 1.0) for d in keyword_search(candidates, q)]
    total = len(ranked)
    page = ranked[skip:skip + limit]
    results = [{"document_id": d.id, "filename": d.filename, "status": d.status,
                "score": round(s, 3),
                "supplier": d.extraction.supplier_name if d.extraction else None,
                "invoice_number": d.extraction.invoice_number if d.extraction else None,
                "total": d.extraction.total if d.extraction else None}
               for d, s in page]
    return {"query": q, "semantic": semantic, "total": total,
            "skip": skip, "limit": limit,
            "count": len(results), "results": results}
