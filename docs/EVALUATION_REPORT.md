# Evaluation Report

Measured by running `scripts/evaluate.py` (real extractor + validator) over the labeled synthetic dataset in `data/evaluation/` (20 invoices: 10 PDF, 4 CSV, 3 XLSX, 3 PNG).

## Summary

- Documents evaluated: **20**
- Successes: **17** (85.0%)
- Failures: **3** (15.0%)
- Documents flagged needs_review: **0**
- Overall field accuracy: **100.0%**
- Average processing time per document: **0.16 s**
- Total processing time: **3.206 s**

## Field accuracy

| Field | Accuracy |
|---|---|
| invoice_number | 100.0% |
| invoice_date | 100.0% |
| supplier_name | 100.0% |
| customer_name | 100.0% |
| subtotal | 100.0% |
| tax | 100.0% |
| total | 100.0% |
| currency | 100.0% |
| line_items | 100.0% |

## Per-document detail

| File | Validation errors | Time (s) |
|---|---|---|
| invoice_01.pdf | 0 | 0.373 |
| invoice_02.pdf | 0 | 0.003 |
| invoice_03.pdf | 0 | 0.002 |
| invoice_04.pdf | 0 | 0.003 |
| invoice_05.pdf | 0 | 0.002 |
| invoice_06.pdf | 0 | 0.003 |
| invoice_07.pdf | 0 | 0.003 |
| invoice_08.pdf | 0 | 0.002 |
| invoice_09.pdf | 0 | 0.002 |
| invoice_10.pdf | 0 | 0.006 |
| invoice_11.csv | 0 | 0.001 |
| invoice_12.csv | 0 | 0.0 |
| invoice_13.csv | 0 | 0.0 |
| invoice_14.csv | 0 | 0.0 |
| invoice_15.xlsx | 0 | 2.578 |
| invoice_16.xlsx | 0 | 0.007 |
| invoice_17.xlsx | 0 | 0.007 |
| invoice_18.png | failed |  |
| invoice_19.png | failed |  |
| invoice_20.png | failed |  |

## Notes

- Accuracy is exact match for text fields and ±0.01 for money fields; line_items accuracy requires the same count and amounts.
- PNG invoices go through OCR (pytesseract); if the `tesseract` binary is missing on the evaluation machine, PNG accuracy/success will be lower — that is a real, measured limitation, not a data error.
- The dataset is synthetic and deterministic (seed 42); real-world invoices with varied layouts will score lower.
