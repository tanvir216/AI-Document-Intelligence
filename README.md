<!-- Path: README.md -->

# AI-Powered Document Intelligence System

Upload invoices (PDF, JPG/PNG/TIFF, XLSX/XLS, CSV), extract structured invoice data with rule-based extraction and an optional LLM, validate financial consistency, cross-check documents, and search them. Built for the AI Engineer assignment: thousands of documents a day, about 1000-page PDFs, PDF-PDF and PDF-Excel cross-verification.

Live demo:

- Frontend: https://ai-document-intelligence-lilac-five.vercel.app
- Backend: https://ai-document-intelligence-xgkn.onrender.com
- GitHub: https://github.com/tanvir216/AI-Document-Intelligence
- Walkthrough video: https://drive.google.com/file/d/1VlecIWf16wULSzMSxaGXw7pnDLHR0SQJ/view?usp=sharing

## Quick start

### Windows (PowerShell)

```powershell
# 1. Backend
python -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
cd backend
uvicorn app.main:app --reload --port 8000
# API docs: http://localhost:8000/docs
# Health: http://localhost:8000/health

# 2. Frontend (new PowerShell window)
cd frontend
npm install
npm run dev
# http://localhost:5173
```

### Linux / macOS

```bash
# 1. Backend
python -m venv backend/.venv
source backend/.venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd backend
uvicorn app.main:app --reload --port 8000

# 2. Frontend (new terminal)
cd frontend
npm install
npm run dev
# http://localhost:5173
```

### Docker

```bash
docker compose up --build
```

With PostgreSQL:

```bash
DATABASE_URL=postgresql://docintel:docintel@localhost:5432/docintel docker compose --profile postgres up
```

Try it: upload `data/samples/sample-invoice.pdf` (or the CSV, XLSX or XLS sample) from the frontend, watch the status go PROCESSING to COMPLETED, then open the document to see the extracted JSON and the validation results.

## Push to GitHub

```bash
git remote add origin https://github.com/tanvir216/AI-Document-Intelligence.git
git push -u origin main
```

## Environment variables

| Variable            | Default                                       | Purpose                                                                |
| ------------------- | --------------------------------------------- | ---------------------------------------------------------------------- |
| `DATABASE_URL`      | `sqlite:///./documents.db`                    | SQLite by default; a PostgreSQL URL for production                     |
| `OPENAI_API_KEY`    | empty                                         | If set, the LLM extraction path is enabled                             |
| `OPENAI_MODEL`      | `gpt-4o-mini`                                 | LLM model for extraction                                               |
| `UPLOAD_DIR`        | `./uploads`                                   | Where uploaded files are stored                                        |
| `MAX_UPLOAD_MB`     | `50`                                          | Per-file upload limit                                                  |
| `ALLOWED_ORIGINS`   | `http://localhost:5173,http://127.0.0.1:5173` | CORS origins, comma-separated                                          |
| `ALLOW_CREDENTIALS` | `false`                                       | Send credentials only when origins are explicitly set and this is true |
| `API_KEY`           | empty                                         | If set, `/api/*` requires the `X-API-Key` header; off by default       |
| `TESSERACT_CMD`     | auto                                          | Path to the tesseract binary if it is not on PATH                      |

For the live deployment, set `ALLOWED_ORIGINS` on Render to include the Vercel URL, and set `VITE_API_URL` on Vercel to the Render backend URL.

## API

| Method | Endpoint                                                                        | Description                                                                                 |
| ------ | ------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------- |
| GET    | `/health`                                                                       | Health check                                                                                |
| POST   | `/api/documents/upload`                                                         | Upload multiple files (multipart `files`)                                                   |
| GET    | `/api/documents`                                                                | Paginated list (`?status=&supplier=&q=&skip=0&limit=20`, max 100)                           |
| GET    | `/api/documents/{id}`                                                           | Document, extraction and validation errors                                                  |
| GET    | `/api/documents/{id}/status`                                                    | Processing status                                                                           |
| GET    | `/api/documents/{id}/cross-check`                                               | Cross-document check for one document                                                       |
| GET    | `/api/cross-verification`                                                       | All invoice-number groups with matched or mismatched fields                                 |
| PATCH  | `/api/documents/{id}`                                                           | Manual correction, including line items (re-validates and cross-checks, audited in history) |
| POST   | `/api/documents/{id}/reprocess`                                                 | Re-run processing                                                                           |
| DELETE | `/api/documents/{id}`                                                           | Delete document and file                                                                    |
| GET    | `/api/search?q=&supplier=&status=&min_total=&max_total=&semantic=&skip=&limit=` | Keyword / TF-IDF semantic search, paginated                                                 |
| GET    | `/api/stats`                                                                    | Totals, by-status counts, average confidence                                                |

OpenAPI docs: `http://localhost:8000/docs`.

## How it works

1. **Processing** (`backend/app/processing.py`): digital PDFs with PyMuPDF (pdfplumber fallback), scanned pages and images with pytesseract OCR and Pillow preprocessing (grayscale, autocontrast, upscale, sharpen). Multi-frame TIFFs are OCR'd frame by frame. Spreadsheets with pandas, openpyxl and xlrd (XLSX and legacy XLS, all sheets), CSV with the `csv` module. Corrupt files are caught, the document is marked FAILED with the error, and the server never crashes.
2. **Extraction** (`backend/app/extraction.py`): a deterministic rule-based extractor (regex) is the default for invoice number, date, supplier, customer, subtotal, tax, total, currency and line items. If `OPENAI_API_KEY` is set, the LLM path (`backend/app/llm.py`, prompt in `docs/prompts.md`) fills only fields the rule-based extractor missed. The LLM never overrides a rule-based value. Missing or uncertain fields are returned as `null` with low confidence. Values are never invented. A challan with no subtotal or tax breakdown returns `subtotal=null, tax=null` and is flagged NEEDS_REVIEW for the missing subtotal.
3. **Validation** (`backend/app/validation.py`): missing required fields, subtotal plus tax versus total (tolerance max(0.01, 1%), only checked when tax is present), line-item sum versus subtotal, duplicate invoice (same supplier, invoice number and total), negative or invalid amounts, and future invoice dates. Failures set `needs_review` and populate `validation_errors`.
4. **Cross-document verification** (`validation.cross_document_check`): documents sharing an invoice number (PDF-PDF, PDF-Excel) are compared on date, supplier, subtotal, tax, total and currency. Each differing field adds a `cross_document_mismatch` error naming both documents and values. It runs in the pipeline and on every correction. See `GET /api/cross-verification` and `GET /api/documents/{id}/cross-check`.
5. **Search** (`backend/app/search.py`): keyword search over filename, supplier, invoice number and extracted text, plus TF-IDF cosine similarity (scikit-learn, with a keyword fallback if sklearn is unavailable). TF-IDF is a word-overlap baseline, not embeddings or a vector database. The documented production path is embeddings with pgvector (see `docs/architecture.md`). No embeddings code ships here.
6. **Background processing**: FastAPI `BackgroundTasks` run OCR and extraction after upload so the API stays responsive. Transient failures are retried up to 3 attempts (each attempt in `processing_history`). On startup, documents stuck in UPLOADED or PROCESSING are requeued. The production alternative is Redis with Celery (or BullMQ with a Node worker), see `docs/architecture.md`.

## Design decisions

- **Python and FastAPI over Node and NestJS**: the document, OCR and ML ecosystem (PyMuPDF, pytesseract, pandas, scikit-learn) is strongest in Python, and FastAPI gives typed APIs and OpenAPI for free.
- **Rule-based extractor by default, LLM optional**: deterministic, free, offline and auditable. The LLM is an enhancement, not a dependency, so the system works with no API key and no invented values.
- **SQLite by default, PostgreSQL with `DATABASE_URL`**: zero-setup local development, production-ready database with the same SQLAlchemy models.
- **BackgroundTasks instead of Redis and Celery by default**: no extra infrastructure for a single-node deployment. The pipeline function is isolated (`backend/app/pipeline.py`) so it can move to a worker unchanged.
- **Plain CSS in the frontend**: no Tailwind build dependency, so `npm run build` works offline.

## Tests and evaluation

```bash
cd backend
pytest -q
# 60 tests: extraction, validation, spreadsheet (.xls), API, failure,
# cross-verification, LLM (mocked), processing, security, search pagination

python scripts/generate_dataset.py
# 24 labeled synthetic invoices -> data/evaluation/

python scripts/evaluate.py
# real measured metrics -> docs/EVALUATION_REPORT.md
```

Latest measured evaluation (tesseract 5.3.4 installed, 2026-12-03): 24 documents, 23 succeeded (95.8%), 1 failed (4.2%, the deliberately corrupt PDF), 100% field accuracy on the 23 successes only (95.8% if the failed file counted as wrong on every field), average 0.40 s per document on this machine. Timing varies by hardware.

Per category: digital PDF 10/10, CSV 4/4, XLSX 3/3, image OCR 3/3, scanned PDF 1/1, blurry image 1/1, different layout 1/1, corrupt file 0/1 (expected failure). See `docs/EVALUATION_REPORT.md` for the full breakdown.

Dataset limits, stated honestly: all 24 invoices are synthetic (reportlab and Pillow renders of the same template family, seed 42) with clean fonts and a fixed field set. The different-layout, scanned and blurry cases are single examples each, not a varied real-world corpus. Expect lower accuracy on messy real invoices, handwritten text, or layouts the regexes have never seen. The 100% field accuracy is measured only over the 23 documents that processed successfully, not over the corrupt file. Line-item detail is also reported separately in the evaluation report: description, quantity, unit price and amount are each 100% (46/46 items) on this synthetic set. The headline `line_items` row itself checks count and amount only.

### Search fix (2026-12-03 audit)

`/api/search` used to paginate (default limit 20) before keyword and TF-IDF ranking, so a match beyond the first page could never be found. It now filters and ranks over all matching documents first, then paginates the ranked results. `backend/tests/test_search_pagination.py` proves it with a match placed 25th.

Docker: the frontend image now ships `frontend/nginx.conf`, which proxies `/api` and `/health` to the backend service, so `docker compose up` works with no `VITE_API_URL` set. Setting `VITE_API_URL` at build time still works, and that is what Vercel uses.

## Security

- Uploads: extension allow-list, magic-byte validation (a renamed `.exe` claiming to be a `.pdf` is rejected), 50 MB limit enforced by a `Content-Length` pre-check (413) and a chunked streaming read that aborts over the limit, empty-file rejection, files stored under a random UUID name (never the user-supplied name on disk).
- CORS restricted to `ALLOWED_ORIGINS` (default `http://localhost:5173`); credentials off by default.
- Rate limiting: 120 requests per minute per IP overall, 10 uploads per minute per IP (429 with `Retry-After`). In-memory, single-process. Use Redis for multi-node.
- Optional API-key auth: if `API_KEY` is set, `/api/*` requires `X-API-Key`.
- No secrets in code. API keys only through the environment (`.env`, never committed).
- Manual corrections are audited in `processing_history`. Deletes remove the stored file as well as the database rows.

## Scalability

- Stateless API and background jobs, so workers can scale independently. Move `process_document` to Redis and Celery workers and uploads to object storage (S3) for multi-node deployments.
- Multi-page PDFs are processed page by page. Large files are bounded by `MAX_UPLOAD_MB`. For about 1000-page PDFs, stream pages and consider a per-page worker fan-out.
- Semantic search is TF-IDF in memory today. The production path is embeddings with pgvector (see `docs/architecture.md`). Add database indexes (already on status, supplier and invoice number).

## Project structure

```text
backend/app/        FastAPI app: main.py, routers/, models.py, processing.py,
                    extraction.py, llm.py, validation.py, search.py, pipeline.py,
                    file_validation.py, rate_limit.py
backend/tests/      pytest suite (60 tests, including search-beyond-first-page
                    regression tests)
frontend/           React + Vite app (src/App.jsx, src/api.js)
scripts/            generate_dataset.py, evaluate.py, make_diagram.py,
                    generate_samples.py
docs/               architecture.md, database-schema.md, prompts.md,
                    AI_DISCLOSURE.md, EVALUATION_REPORT.md,
                    walkthrough-script.md, walkthrough.mp4 (recorded demo)
data/samples/       sample invoice PDF / CSV / XLSX / XLS
data/evaluation/    labeled synthetic dataset (24 docs) + ground_truth.json
```

## Walkthrough video

Watch online: https://drive.google.com/file/d/1VlecIWf16wULSzMSxaGXw7pnDLHR0SQJ/view?usp=sharing

`docs/walkthrough.mp4` — a real screen recording of the working app (backend and frontend running locally, 2:21, 1.6 MB): uploading the 7 sample invoices, a COMPLETED document, a NEEDS_REVIEW document, search, and a manual correction. See `docs/walkthrough-script.md` for the shot list.
