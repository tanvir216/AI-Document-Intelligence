# Architecture

![Architecture diagram](architecture-diagram.png)

## Flow

```
User / Browser
  -> React Frontend (Vite, src/App.jsx)
  -> FastAPI Backend (backend/app/main.py + routers/documents.py)
  -> BackgroundTasks (queue/worker) — production alternative: Redis + Celery/BullMQ
  -> Text extraction: PyMuPDF / pdfplumber (digital PDF), pytesseract + Pillow (scanned/image),
     pandas / openpyxl / csv (spreadsheets)
  -> AI Extractor: rule-based regex (default) or OpenAI LLM (only if OPENAI_API_KEY set)
  -> Validator: money consistency, duplicates, dates, missing fields
  -> SQLAlchemy DB: SQLite by default, PostgreSQL via DATABASE_URL
  -> Search: keyword + TF-IDF semantic (scikit-learn)
```

## Components

| Component | Responsibility | Technology |
|---|---|---|
| Frontend | Upload (drag-drop), dashboard polling, list/detail, correction form, search | React + Vite, plain CSS |
| API | Upload/list/detail/status/correct/reprocess/delete/search/stats | FastAPI, Pydantic |
| Worker | `process_document()` in `backend/app/pipeline.py` | FastAPI BackgroundTasks now; Redis + Celery later (same function, new runner) |
| Extraction | Text + structured invoice fields | PyMuPDF, pdfplumber, pytesseract, Pillow, pandas, openpyxl |
| AI | Rule-based regex default; LLM fills gaps only | `extraction.py`, `llm.py` (OpenAI chat completions) |
| Validation | Money/duplicates/dates/missing fields + cross-document checks | `validation.py` |
| Search | Keyword + TF-IDF cosine (in-memory baseline, see below) | `search.py`, scikit-learn |
| Database | Documents, extractions, validation errors, history | SQLAlchemy; SQLite / PostgreSQL |

## Cross-document verification (PDF–PDF / PDF–Excel)

The assignment explicitly requires cross-verification between documents, so
`validation.cross_document_check(ext, db, document_id)` compares one
extraction against every other `ExtractionResult` with the same
`invoice_number` (a different document, usually a different `file_type`):
`invoice_date`, `supplier_name`, `total`, `subtotal`, `tax`, `currency`.
Each differing field adds a `cross_document_mismatch` error (severity
`error`) naming both documents and both values. It runs in the pipeline
after `validate_extraction` and again on every manual correction (PATCH),
so a corrected total that now disagrees with the PDF twin is flagged too.
Read API: `GET /api/cross-verification` (all invoice-number groups with
matched/mismatched fields) and `GET /api/documents/{id}/cross-check`
(one document's mismatches). Limitation, stated honestly: only documents
already ingested can be compared, and matching is by exact invoice number —
a typo'd invoice number in one copy will not be linked.

## Search — honest limits, and the production path

Semantic search is **TF-IDF cosine similarity** (`search.py`, scikit-learn),
not embeddings and not a vector database. It is a built-in baseline: it
ranks the documents in the current filtered page by word overlap with the
query, which works for keyword-like queries ("office supplies invoice") but
does not understand synonyms or meaning. All candidate documents are loaded
for the TF-IDF fit, and there is no vector index. Both list and search
endpoints are paginated (`?skip=0&limit=20`, max 100, response
`{total, skip, limit, items|results}`) and the status/supplier/total
filters are pushed into the SQL query instead of Python filtering.
**Production path (documented, not claimed as implemented):** store
embeddings per document (e.g. a sentence-transformer model) in PostgreSQL
with the **pgvector** extension and query by cosine distance with an
IVFFlat/HNSW index; keep TF-IDF only as the no-dependency fallback. No
embeddings code ships in this repo — do not describe it as a feature.

## Background processing, retries and startup recovery

`process_document(doc_id)` retries transient failures up to **3 attempts**;
each attempt is recorded in `processing_history` (`processing_started`,
`attempt_failed`, `completed`/`failed`). A `ProcessingError` (corrupt or
unreadable file) is permanent and is **not** retried. On startup the app
lifespan requeues any document stuck in `UPLOADED`/`PROCESSING` (e.g. after
a crash) instead of leaving it wedged.
**Production queue (documented, not shipped):** Redis + Celery (Python
workers, same `process_document` as the task body) or Redis + BullMQ (if the
worker is Node). The queue gives durable retries, concurrency control and
visibility; BackgroundTasks is only the single-node default.

## Security

- CORS restricted to `ALLOWED_ORIGINS` (default `http://localhost:5173`,
  `http://127.0.0.1:5173`); credentials are off unless explicitly enabled.
- In-memory rate limiting: 120 requests/min/IP overall, 10 uploads/min/IP,
  HTTP 429 with `Retry-After` (single-process guard; use Redis for multi-node).
- Uploads: extension allow-list, `Content-Length` pre-check (413 over
  `MAX_UPLOAD_MB`), chunked streaming read that aborts over the limit, and
  **magic-byte validation** (`file_validation.py`) — a renamed `.exe`
  claiming to be a `.pdf` is rejected. Files are stored under a random UUID.
- Optional API-key auth: if `API_KEY` is set, `/api/*` requires the
  `X-API-Key` header (401 otherwise); off by default for local dev.

## Why BackgroundTasks now, Redis later

BackgroundTasks needs no extra service, which keeps local setup to one
command and is enough for the assignment's scale. The pipeline is a single
pure function (`process_document(doc_id)`) that reads the document from the
DB and writes results back — moving it to a Celery task is a one-line
decorator change, and the README documents Redis/BullMQ as the production
path. For thousands of documents/day, run multiple Celery workers and put
uploads in object storage (S3) instead of local disk.

## Scalability & reliability

- API is stateless; workers scale horizontally.
- Corrupt files fail one document (status FAILED + error message), never the job.
- OCR degrades gracefully if the `tesseract` binary is missing (warning logged,
  other pipelines unaffected).
- Validation flags uncertain work for humans instead of silently accepting it.
