# Walkthrough Script (3–4 minutes)

> The video itself must be recorded by the user following this script.
> No walkthrough video is included in this repository.

## 0:00–0:20 — Intro
"Hi, this is the AI-Powered Document Intelligence System. It takes invoices
as PDF, images, Excel or CSV, extracts the structured data, validates the
numbers, and makes everything searchable. Let me show it working."

## 0:20–1:00 — Upload
- Open the frontend at http://localhost:5173 (backend already running on :8000).
- Drag in `data/samples/sample-invoice.pdf`, `sample-invoice.csv` and
  `sample-invoice.xlsx` together.
- Point at the dashboard: statuses change UPLOADED → PROCESSING → COMPLETED,
  and the stats (total documents, avg confidence) update.

## 1:00–2:00 — Inspect extracted data
- Open one document. Show the extracted JSON: invoice number, date, supplier,
  customer, subtotal, tax, total, currency and line items.
- Show the extracted text underneath, and explain: digital PDFs use PyMuPDF,
  scanned pages use OCR (tesseract).
- Open the API docs at http://localhost:8000/docs and run `GET /api/stats`
  live to show the backend behind the UI.

## 2:00–3:00 — Validation & correction
- Upload or open a document with a wrong total (or edit the total in the
  correction form) and save: the validation error appears
  ("subtotal + tax does not equal total") and the status becomes NEEDS_REVIEW.
- Fix the total back, save again: errors clear, status returns to COMPLETED.
- Mention duplicate detection: uploading the same invoice twice flags it.

## 3:00–3:40 — Search & wrap-up
- Search "Acme" in the search bar, then toggle "Semantic search" and search
  "office supplies invoice" to show TF-IDF ranking.
- Close: "Tests pass with pytest, evaluation metrics are in
  docs/EVALUATION_REPORT.md, and the architecture is in docs/architecture.md.
  Thanks for watching."
