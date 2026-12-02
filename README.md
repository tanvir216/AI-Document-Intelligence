# AI-Powered Document Intelligence System

Upload invoices (PDF, JPG/PNG/TIFF, XLSX/XLS, CSV) → extract structured invoice
data with AI/rule-based extraction → validate financial consistency → search
(keyword + semantic) → correct manually. Built for the AI Engineer assignment
(see the assignment PDF: thousands of documents/day, ~1000-page PDFs, pdf–pdf
and pdf–excel cross-verification).

## Quick start

```bash
# 1. Backend
python -m venv backend/.venv && source backend/.venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # optional: set OPENAI_API_KEY, DATABASE_URL
cd backend && uvicorn app.main:app --reload --port 8000
# API docs: http://localhost:8000/docs   Health: http://localhost:8000/health

# 2. Frontend (new terminal)
cd frontend && npm install && npm run dev   # http://localhost:5173

# 3. Docker (alternative)
docker compose up --build
# With PostgreSQL: DATABASE_URL=postgresql://docintel:docintel@localhost:5432/docintel docker compose --profile postgres up
```

Try it: upload `data/samples/sample-invoice.pdf` (or the CSV/XLSX/XLS) from the
frontend, watch the status go PROCESSING → COMPLETED, open the document to see
the extracted JSON and validation results.

## Push to GitHub

```bash
git remote add origin <your-repo-url>   # e.g. https://github.com/<you>/ai-document-intelligence.git
git push -u origin main
```

## Environment variables

| Variable            | Default                                       | Purpose                                                                |
| ------------------- | --------------------------------------------- | ---------------------------------------------------------------------- |
| `DATABASE_URL`      | `sqlite:///./documents.db`                    | SQLite by default; PostgreSQL URL for production                       |
| `OPENAI_API_KEY`    | _(empty)_                                     | If set, LLM extraction path is enabled (see below)                     |
| `OPENAI_MODEL`      | `gpt-4o-mini`                                 | LLM model for extraction                                               |
| `UPLOAD_DIR`        | `./uploads`                                   | Where uploaded files are stored                                        |
| `MAX_UPLOAD_MB`     | `50`                                          | Per-file upload limit                                                  |
| `ALLOWED_ORIGINS`   | `http://localhost:5173,http://127.0.0.1:5173` | CORS origins (comma-separated)                                         |
| `ALLOW_CREDENTIALS` | `false`                                       | Send credentials only when origins are explicitly set + this is `true` |
| `API_KEY`           | _(empty)_                                     | If set, `/api/*` requires the `X-API-Key` header; off by default       |
| `TESSERACT_CMD`     | _(auto)_                                      | Path to the tesseract binary if it is not on PATH                      |

## API

| Method | Endpoint                                                                        | Description                                                                                       |
| ------ | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------- |
| GET    | `/health`                                                                       | Health check                                                                                      |
| POST   | `/api/documents/upload`                                                         | Upload multiple files (multipart `files`)                                                         |
| GET    | `/api/documents`                                                                | Paginated list (`?status=&supplier=&q=&skip=0&limit=20`, max 100) → `{total, skip, limit, items}` |
| GET    | `/api/documents/{id}`                                                           | Document + extraction + validation errors                                                         |
| GET    | `/api/documents/{id}/status`                                                    | Processing status                                                                                 |
| GET    | `/api/documents/{id}/cross-check`                                               | Cross-document check for one document                                                             |
| GET    | `/api/cross-verification`                                                       | All invoice-number groups with matched/mismatched fields                                          |
| PATCH  | `/api/documents/{id}`                                                           | Manual correction incl. line items (re-validates + cross-checks, audited in history)              |
| POST   | `/api/documents/{id}/reprocess`                                                 | Re-run processing                                                                                 |
| DELETE | `/api/documents/{id}`                                                           | Delete document + file                                                                            |
| GET    | `/api/search?q=&supplier=&status=&min_total=&max_total=&semantic=&skip=&limit=` | Keyword / TF-IDF semantic search, paginated → `{total, skip, limit, results}`                     |
| GET    | `/api/stats`                                                                    | Totals, by-status counts, avg confidence                                                          |

OpenAPI docs: `http://localhost:8000/docs`.

## How it works

1. **Processing** (`backend/app/processing.py`): digital PDFs via PyMuPDF
   (pdfplumber fallback), scanned pages/images via pytesseract OCR with
   Pillow preprocessing (grayscale, autocontrast, upscale, sharpen).
   Multi-frame TIFFs are OCR'd frame by frame. Spreadsheets via
   pandas/openpyxl/xlrd (XLSX + legacy XLS, all sheets), CSV via the `csv`
   module. Corrupt files are caught, the document is marked FAILED with the
   error, and the job never crashes the server.
2. **Extraction** (`backend/app/extraction.py`): deterministic rule-based
   extractor (regex) is the default — invoice no/date, supplier, customer,
   subtotal, tax, total, currency, line items. If `OPENAI_API_KEY` is set, the
   LLM path (`backend/app/llm.py`, prompt in `docs/prompts.md`) fills only
   fields the rule-based extractor missed (see `merge_llm_extraction` — the
   LLM never overrides a rule-based value). **Missing/uncertain fields are
   returned as `null` with low confidence — values are never invented.**
   A challan with no subtotal/tax breakdown returns `subtotal=null,
tax=null` and is flagged NEEDS_REVIEW for the missing subtotal.
3. **Validation** (`backend/app/validation.py`): missing required fields,
   subtotal+tax vs total (tolerance max(0.01, 1%) — only checked when tax is
   present; a missing tax is an error if subtotal ≠ total, a warning if
   subtotal = total), line-item sum vs subtotal, duplicate invoice (same
   supplier + invoice no + total), negative/invalid amounts, future invoice
   date. Failures set `needs_review` and populate `validation_errors`.
4. **Cross-document verification** (`validation.cross_document_check`):
   documents sharing an invoice number (PDF–PDF, PDF–Excel) are compared on
   date, supplier, subtotal, tax, total and currency; each differing field
   adds a `cross_document_mismatch` error naming both documents and values.
   Runs in the pipeline and on every correction. See
   `GET /api/cross-verification` and `GET /api/documents/{id}/cross-check`.
5. **Search** (`backend/app/search.py`): keyword over filename/supplier/
   invoice no/extracted text, plus semantic TF-IDF cosine similarity
   (scikit-learn; keyword fallback if sklearn is unavailable). **Honest
   note:** TF-IDF is a word-overlap baseline, not embeddings or a vector
   DB — the documented production path is embeddings + pgvector (see
   `docs/architecture.md`); no embeddings code ships here.
6. **Background processing**: FastAPI `BackgroundTasks` run OCR/extraction
   after upload so the API stays responsive. Transient failures are retried
   up to 3 attempts (each attempt in `processing_history`); on startup,
   documents stuck in UPLOADED/PROCESSING are requeued. Production
   alternative: Redis + Celery (or BullMQ with a Node worker) —
   see `docs/architecture.md`.

## Design decisions

- **Python/FastAPI over Node/NestJS**: the document/OCR/ML ecosystem
  (PyMuPDF, pytesseract, pandas, scikit-learn) is strongest in Python, and
  FastAPI gives typed APIs + OpenAPI for free.
- **Rule-based extractor by default, LLM optional**: deterministic, free,
  offline, and auditable; the LLM is an enhancement, not a dependency, so
  the system works with no API key and no invented values.
- **SQLite by default, PostgreSQL via `DATABASE_URL`**: zero-setup local
  dev, production-ready DB with the same SQLAlchemy models.
- **BackgroundTasks instead of Redis/Celery by default**: no extra
  infrastructure for a single-node deployment; the pipeline function is
  isolated (`backend/app/pipeline.py`) so it can move to a worker unchanged.
- **Plain CSS in the frontend**: no Tailwind build dependency, so
  `npm run build` works offline from the lockfile-free install.

## Tests & evaluation

```bash
cd backend && pytest -q            # 58 tests: extraction, validation, spreadsheet (.xls), API, failure, cross-verification, LLM (mocked), processing, security
python scripts/generate_dataset.py # 24 labeled synthetic invoices -> data/evaluation/
python scripts/evaluate.py         # real measured metrics -> docs/EVALUATION_REPORT.md
```

**Latest measured evaluation (tesseract 5.3.4 installed, 2026-12-03): 24
documents, 23 succeeded (95.8%), 1 failed (4.2% — the deliberately corrupt
PDF), 100% field accuracy on the successes, avg 0.23 s/document.**
Per-category: digital PDF 10/10, CSV 4/4, XLSX 3/3, image OCR 3/3, scanned
PDF 1/1, blurry image 1/1, different layout 1/1, corrupt file 0/1 (expected
failure). See `docs/EVALUATION_REPORT.md` for the full breakdown.

**Dataset limits, stated honestly:** all 24 invoices are synthetic
(reportlab/Pillow renders of the same template family, seed 42) with clean
fonts and a fixed field set. The different-layout, scanned and blurry cases
are single examples each, not a varied real-world corpus — expect lower
accuracy on messy real invoices, handwritten text, or layouts the regexes
have never seen. The 100% field accuracy is measured only over the 23
documents that processed successfully, not over the corrupt file.

## Security

- Uploads: extension allow-list, **magic-byte validation** (a renamed `.exe`
  claiming to be a `.pdf` is rejected), 50 MB limit enforced by a
  `Content-Length` pre-check (413) and a chunked streaming read that aborts
  over the limit, empty-file rejection, files stored under a random UUID name
  (never the user-supplied name on disk).
- CORS restricted to `ALLOWED_ORIGINS` (default `http://localhost:5173`);
  credentials off by default.
- Rate limiting: 120 requests/min/IP overall, 10 uploads/min/IP (429 with
  `Retry-After`). In-memory, single-process — use Redis for multi-node.
- Optional API-key auth: if `API_KEY` is set, `/api/*` requires `X-API-Key`.
- No secrets in code; API keys only via environment (`.env`, never committed).
- Manual corrections are audited in `processing_history`; deletes remove the
  stored file as well as the DB rows.

## Scalability

- Stateless API + background jobs → scale workers independently; move
  `process_document` to Redis/Celery workers and uploads to object storage
  (S3) for multi-node deployments.
- Multi-page PDFs are processed page-by-page; large files are bounded by
  `MAX_UPLOAD_MB`. For ~1000-page PDFs, stream pages and consider a
  per-page worker fan-out.
- Semantic search is TF-IDF in memory today; the production path is
  embeddings + pgvector (see `docs/architecture.md`); add DB indexes
  (already on status, supplier, invoice no).

## Project structure

```
backend/app/        FastAPI app: main.py, routers/, models.py, processing.py,
                    extraction.py, llm.py, validation.py, search.py, pipeline.py,
                    file_validation.py, rate_limit.py
backend/tests/      pytest suite (58 tests)
frontend/           React + Vite app (src/App.jsx, src/api.js)
scripts/            generate_dataset.py, evaluate.py, make_diagram.py, generate_samples.py
docs/               architecture.md, database-schema.md, prompts.md,
                    AI_DISCLOSURE.md, EVALUATION_REPORT.md, walkthrough-script.md,
                    walkthrough.mp4 (recorded demo)
data/samples/       sample invoice PDF / CSV / XLSX / XLS
data/evaluation/    labeled synthetic dataset (24 docs) + ground_truth.json
```

## Walkthrough video

`docs/walkthrough.mp4` — a real screen recording of the working app
(backend + frontend running locally, 2:21, 1.6 MB): uploading the 7 sample invoices,
a COMPLETED document, a NEEDS_REVIEW document, search, and a manual
correction. See `docs/walkthrough-script.md` for the shot list.
