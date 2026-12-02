<!-- Path: docs/EVALUATION_REPORT.md -->

Evaluation Report
Measured by running scripts/evaluate.py (real extractor + validator) over the labeled synthetic dataset in data/evaluation/ (24 invoices — digital_pdf: 10, csv: 4, xlsx: 3, image_ocr: 3, scanned_pdf: 1, blurry_image: 1, corrupt_file: 1, different_layout: 1).
Summary
Documents evaluated: 24
Successes: 23 (95.8%)
Failures: 1 (4.2%)
Documents flagged needs_review: 0
Overall field accuracy: 100.0% (successful documents only — see scope note below)
Overall field accuracy if the failed document counted as wrong on every field: 95.8%
Line-item detail accuracy: description 100.0%, quantity 100.0%, unit_price 100.0%, amount 100.0% (46/46 items)
Average processing time per document: 0.395 s
Total processing time: 9.471 s
Per-category breakdown
Category
Total
Success
Failure
Needs review
digital_pdf
10
10
0
0
csv
4
4
0
0
xlsx
3
3
0
0
image_ocr
3
3
0
0
scanned_pdf
1
1
0
0
blurry_image
1
1
0
0
corrupt_file
1
0
1
0
different_layout
1
1
0
0
Field accuracy
Field
Accuracy
invoice_number
100.0%
invoice_date
100.0%
supplier_name
100.0%
customer_name
100.0%
subtotal
100.0%
tax
100.0%
total
100.0%
currency
100.0%
line_items
100.0%
Line-item detail accuracy
The headline line_items row above checks count + amount only. This table checks each predicted item's details against the ground truth at the same position (a missing item counts as wrong on all four fields):
Line-item field
Accuracy
Correct / Total
description
100.0%
46/46
quantity
100.0%
46/46
unit_price
100.0%
46/46
amount
100.0%
46/46
Per-document detail
File
Category
Status
Validation errors
Time (s)
invoice_01.pdf
digital_pdf
success
0
0.448
invoice_02.pdf
digital_pdf
success
0
0.002
invoice_03.pdf
digital_pdf
success
0
0.002
invoice_04.pdf
digital_pdf
success
0
0.002
invoice_05.pdf
digital_pdf
success
0
0.002
invoice_06.pdf
digital_pdf
success
0
0.002
invoice_07.pdf
digital_pdf
success
0
0.002
invoice_08.pdf
digital_pdf
success
0
0.002
invoice_09.pdf
digital_pdf
success
0
0.002
invoice_10.pdf
digital_pdf
success
0
0.002
invoice_11.csv
csv
success
0
0.001
invoice_12.csv
csv
success
0
0.0
invoice_13.csv
csv
success
0
0.0
invoice_14.csv
csv
success
0
0.0
invoice_15.xlsx
xlsx
success
0
3.512
invoice_16.xlsx
xlsx
success
0
0.007
invoice_17.xlsx
xlsx
success
0
0.007
invoice_18.png
image_ocr
success
0
1.173
invoice_19.png
image_ocr
success
0
0.989
invoice_20.png
image_ocr
success
0
1.011
invoice_21.pdf
scanned_pdf
success
0
0.803
invoice_22.png
blurry_image
success
0
0.976
invoice_23.pdf
corrupt_file
failure
failed

invoice_24.pdf
different_layout
success
0
0.004
Notes
Accuracy scope — read this before quoting the headline: the 100% overall field accuracy is measured only over the 23 documents that processed successfully. The 1 failed document (the intentionally corrupt file) contributes no field scores at all. If it counted as wrong on every field, overall accuracy would be 95.8%. Do not present the headline as '100% of all invoices'.
Accuracy is exact match for text fields and ±0.01 for money fields; line_items accuracy requires the same count and amounts. Line-item description / quantity / unit_price are reported separately in the table above, not folded into the headline.
PNG invoices go through OCR (pytesseract); if the tesseract binary is missing on the evaluation machine, PNG accuracy/success will be lower — that is a real, measured limitation, not a data error.
The dataset is synthetic and deterministic (seed 42); real-world invoices with varied layouts will score lower. Hard categories (scanned PDF, blurry image, corrupt file, different layout) are deliberately included so the headline numbers are not flattered by easy digital PDFs: the corrupt file is expected to fail, and the different-layout invoice only passes if the extractor handles unseen labels such as 'Bill No' and 'Amount Due'.
