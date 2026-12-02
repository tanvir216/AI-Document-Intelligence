# Walkthrough Script & Video

> **The recorded video is `docs/walkthrough.mp4`** — a real screen recording
> of the working app (backend on :8000 + frontend on :5173, both running
> locally), captured with Playwright video recording. No slides, no
> generated animation. Recorded 2026-12-03
>
> **Duration: 2:21 (140.6 s), size 1.6 MB** (ffprobe-verified, 2026-12-03).
>
> To re-record it, run the backend and frontend, then run the Playwright
> script (kept outside the repo at `/tmp/record_video2.py` in the original
> session — the steps below are the full shot list) and convert the `.webm`
> to MP4: `ffmpeg -i recording.webm -c:v libx264 -pix_fmt yuv420p
> docs/walkthrough.mp4`.

## 0:00–0:15 — Intro
"Hi, this is the AI-Powered Document Intelligence System. It takes invoices
as PDF, images, Excel or CSV, extracts the structured data, validates the
numbers, and makes everything searchable. Let me show it working."
Shot: the empty dashboard at http://localhost:5173.

## 0:15–0:40 — Upload
- Upload the 7 sample invoices from `sample-invoices/` together.
- Point at the dashboard: statuses change UPLOADED → PROCESSING → COMPLETED
  (or NEEDS_REVIEW / FAILED), and the stats (total documents, needs review,
  avg confidence, total amount) update.

## 0:40–1:10 — Inspect extracted data (COMPLETED)
- Open `01-invoice-acme.pdf` (COMPLETED). Show the extracted JSON: invoice
  number, date, supplier, customer, subtotal, tax, total, currency and line
  items, plus the correction form and the extracted text underneath.
- Explain: digital PDFs use PyMuPDF, scanned pages use OCR (tesseract).

## 1:10–1:45 — Validation & manual correction (NEEDS_REVIEW)
- Open `03-invoice-wrong-total.pdf` (NEEDS_REVIEW, `total_mismatch`:
  subtotal 800 + tax 80 = 880, but the total says 900).
- In the correction form change total 900 → 880 and save: the validation
  error clears and the status returns to COMPLETED.

## 1:45–2:05 — Bengali challan (NEEDS_REVIEW, missing fields)
- Open `04-challan-bangla.pdf`: the challan has no subtotal/tax breakdown,
  so subtotal and tax are `null` (never invented) and validation flags the
  missing subtotal — NEEDS_REVIEW, by design.

## 2:05–2:30 — Search & wrap-up
- Search "Acme" in the search bar to show keyword search.
- Close: "Tests pass with pytest (58 tests), evaluation metrics are in
  docs/EVALUATION_REPORT.md, and the architecture is in
  docs/architecture.md. Thanks for watching."
