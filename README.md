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

Try it: upload `data/samples/sample-invoice.pdf` (or the CSV/XLSX) from the
frontend, watch the status go PROCESSING → COMPLETED, open the document to see
the extracted JSON and validation results.

## Environment variables

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./documents.db` | SQLite by default; PostgreSQL URL for production |
| `OPENAI_API_KEY` | _(empty)_ | If set, LLM extraction path is enabled (see below) |
| `OPENAI_MODEL` | `gpt-4o-mini` | LLM model for extraction |
| `UPLOAD_DIR` | `./uploads` | Where uploaded files are stored |
| `MAX_UPLOAD_MB` | `50` | Per-file upload limit |

## API

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/api/documents/upload` | Upload multiple files (multipart `files`) |
| GET | `/api/documents` | List / filter (`?status=&supplier=&q=`) |
| GET | `/api/documents/{id}` | Document + extraction + validation errors |
| GET | `/api/documents/{id}/status` | Processing status |
| PATCH | `/api/documents/{id}` | Manual correction (re-validates, audited in history) |
| POST | `/api/documents/{id}/reprocess` | Re-run processing |
| DELETE | `/api/documents/{id}` | Delete document + file |
| GET | `/api/search?q=&supplier=&status=&min_total=&max_total=&semantic=` | Keyword / TF-IDF semantic search |
| GET | `/api/stats` | Totals, by-status counts, avg confidence |

OpenAPI docs: `http://localhost:8000/docs`.

## How it works

1. **Processing** (`backend/app/processing.py`): digital PDFs via PyMuPDF
   (pdfplumber fallback), scanned pages/images via pytesseract OCR with
   Pillow preprocessing (grayscale, autocontrast, upscale). Spreadsheets via
   pandas/openpyxl (all sheets), CSV via the `csv` module. Corrupt files are
   caught, the document is marked FAILED with the error, and the job never
   crashes the server.
2. **Extraction** (`backend/app/extraction.py`): deterministic rule-based
   extractor (regex) is the default — invoice no/date, supplier, customer,
   subtotal, tax, total, currency, line items. If `OPENAI_API_KEY` is set, the
   LLM path (`backend/app/llm.py`, prompt in `docs/prompts.md`) fills only
   fields the rule-based extractor missed. **Missing/uncertain fields are
   returned as `null` with low confidence — values are never invented.**
3. **Validation** (`backend/app/validation.py`): missing required fields,
   subtotal+tax vs total (tolerance max(0.01, 1%)), line-item sum vs subtotal,
   duplicate invoice (same supplier + invoice no + total), negative/invalid
   amounts, future invoice date. Failures set `needs_review` and populate
   `validation_errors`.
4. **Search** (`backend/app/search.py`): keyword over filename/supplier/
   invoice no/extracted text, plus semantic TF-IDF cosine similarity
   (scikit-learn; keyword fallback if sklearn is unavailable).
5. **Background processing**: FastAPI `BackgroundTasks` run OCR/extraction
   after upload so the API stays responsive. Production alternative:
   Redis + Celery (or BullMQ with a Node worker) — see `docs/architecture.md`.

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
cd backend && pytest -q            # extraction, validation, spreadsheet, API, failure tests
python scripts/generate_dataset.py # 20 labeled synthetic invoices -> data/evaluation/
python scripts/evaluate.py         # real measured metrics -> docs/EVALUATION_REPORT.md
```
See `docs/EVALUATION_REPORT.md` for the actual numbers from the last run.

## Security

- Uploads: extension allow-list, 50 MB limit, empty-file rejection, files
  stored under a random UUID name (never the user-supplied name on disk).
- No secrets in code; API keys only via environment (`.env`, never committed).
- CORS is open (`*`) for local dev — restrict `allow_origins` in production.
- Manual corrections are audited in `processing_history`; deletes remove the
  stored file as well as the DB rows.

## Scalability

- Stateless API + background jobs → scale workers independently; move
  `process_document` to Redis/Celery workers and uploads to object storage
  (S3) for multi-node deployments.
- Multi-page PDFs are processed page-by-page; large files are bounded by
  `MAX_UPLOAD_MB`. For ~1000-page PDFs, stream pages and consider a
  per-page worker fan-out.
- Add a vector DB (pgvector / FAISS) when semantic search grows beyond
  in-memory TF-IDF; add DB indexes (already on status, supplier, invoice no).

## Project structure

```
backend/app/        FastAPI app: main.py, routers/, models.py, processing.py,
                    extraction.py, llm.py, validation.py, search.py, pipeline.py
backend/tests/      pytest suite
frontend/           React + Vite app (src/App.jsx, src/api.js)
scripts/            generate_dataset.py, evaluate.py, make_diagram.py, generate_samples.py
docs/               architecture.md, database-schema.md, prompts.md,
                    AI_DISCLOSURE.md, EVALUATION_REPORT.md, walkthrough-script.md
data/samples/       sample invoice PDF / CSV / XLSX
data/evaluation/    labeled synthetic dataset + ground_truth.json
```

## Walkthrough video

The recorded walkthrough is **not** included in this repo — record it by
following `docs/walkthrough-script.md` (3–4 minute demo script).
