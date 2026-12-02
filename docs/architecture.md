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
| Validation | Money/duplicates/dates/missing fields | `validation.py` |
| Search | Keyword + TF-IDF cosine | `search.py`, scikit-learn |
| Database | Documents, extractions, validation errors, history | SQLAlchemy; SQLite / PostgreSQL |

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
