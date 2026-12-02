# Evaluation Report

Measured by running `scripts/evaluate.py` (real extractor + validator) over the labeled synthetic dataset in `data/evaluation/` (24 invoices — digital_pdf: 10, csv: 4, xlsx: 3, image_ocr: 3, scanned_pdf: 1, blurry_image: 1, corrupt_file: 1, different_layout: 1).

## Summary

- Documents evaluated: **24**
- Successes: **23** (95.8%)
- Failures: **1** (4.2%)
- Documents flagged needs_review: **0**
- Overall field accuracy: **100.0%**
- Average processing time per document: **0.228 s**
- Total processing time: **5.482 s**

## Per-category breakdown

| Category | Total | Success | Failure | Needs review |
|---|---|---|---|---|
| digital_pdf | 10 | 10 | 0 | 0 |
| csv | 4 | 4 | 0 | 0 |
| xlsx | 3 | 3 | 0 | 0 |
| image_ocr | 3 | 3 | 0 | 0 |
| scanned_pdf | 1 | 1 | 0 | 0 |
| blurry_image | 1 | 1 | 0 | 0 |
| corrupt_file | 1 | 0 | 1 | 0 |
| different_layout | 1 | 1 | 0 | 0 |

## Field accuracy

| Field | Accuracy |
|---|---|---|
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

| File | Category | Status | Validation errors | Time (s) |
|---|---|---|---|---|
| invoice_01.pdf | digital_pdf | success | 0 | 0.196 |
| invoice_02.pdf | digital_pdf | success | 0 | 0.003 |
| invoice_03.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_04.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_05.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_06.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_07.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_08.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_09.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_10.pdf | digital_pdf | success | 0 | 0.002 |
| invoice_11.csv | csv | success | 0 | 0.001 |
| invoice_12.csv | csv | success | 0 | 0.0 |
| invoice_13.csv | csv | success | 0 | 0.0 |
| invoice_14.csv | csv | success | 0 | 0.0 |
| invoice_15.xlsx | xlsx | success | 0 | 0.604 |
| invoice_16.xlsx | xlsx | success | 0 | 0.007 |
| invoice_17.xlsx | xlsx | success | 0 | 0.007 |
| invoice_18.png | image_ocr | success | 0 | 0.89 |
| invoice_19.png | image_ocr | success | 0 | 0.895 |
| invoice_20.png | image_ocr | success | 0 | 0.911 |
| invoice_21.pdf | scanned_pdf | success | 0 | 0.967 |
| invoice_22.png | blurry_image | success | 0 | 0.911 |
| invoice_23.pdf | corrupt_file | failure | failed |  |
| invoice_24.pdf | different_layout | success | 0 | 0.004 |

## Notes

- Accuracy is exact match for text fields and ±0.01 for money fields; line_items accuracy requires the same count and amounts.
- PNG invoices go through OCR (pytesseract); if the `tesseract` binary is missing on the evaluation machine, PNG accuracy/success will be lower — that is a real, measured limitation, not a data error.
- The dataset is synthetic and deterministic (seed 42); real-world invoices with varied layouts will score lower. Hard categories (scanned PDF, blurry image, corrupt file, different layout) are deliberately included so the headline numbers are not flattered by easy digital PDFs: the corrupt file is expected to fail, and the different-layout invoice only passes if the extractor handles unseen labels such as 'Bill No' and 'Amount Due'.
