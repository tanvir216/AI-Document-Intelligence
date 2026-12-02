# Database Schema

SQLite by default (`sqlite:///./documents.db`); PostgreSQL via `DATABASE_URL`.
All models live in `backend/app/models.py` (SQLAlchemy).

## Tables

### documents
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| filename | VARCHAR(512), indexed | Original upload name |
| stored_path | VARCHAR(1024) | UUID name on disk under `uploads/` |
| content_type | VARCHAR(128) | MIME type from upload |
| file_size | INTEGER | Bytes |
| status | VARCHAR(32), indexed | UPLOADED / PROCESSING / COMPLETED / NEEDS_REVIEW / FAILED |
| file_type | VARCHAR(16) | pdf / image / spreadsheet / csv |
| page_count | INTEGER | Pages (PDF) or sheets (spreadsheet) |
| extracted_text | TEXT | Full extracted text (searched) |
| error_message | TEXT | Set when status = FAILED |
| created_at / updated_at | DATETIME, indexed | |

### extraction_results (1—1 with documents)
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| document_id | INTEGER FK → documents.id, unique, indexed | CASCADE on delete |
| invoice_number | VARCHAR(128), indexed | Null if not found — never invented |
| invoice_date | VARCHAR(32) | Normalised to YYYY-MM-DD when parseable |
| supplier_name | VARCHAR(256), indexed | |
| customer_name | VARCHAR(256) | |
| subtotal / tax / total | FLOAT | Null when missing |
| currency | VARCHAR(8) | ISO code, e.g. USD |
| line_items | JSON | `[{description, quantity, unit_price, amount}]` |
| confidence | FLOAT | 0–1 overall confidence |
| field_confidences | JSON | Per-field confidence |
| extractor | VARCHAR(32) | `rule-based` / `llm` / `llm-assisted` |
| needs_review | BOOLEAN, indexed | True when any validation error exists |
| raw_json | JSON | Full extractor output |

### validation_errors (1—N with documents)
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| document_id | INTEGER FK → documents.id, indexed | CASCADE on delete |
| field | VARCHAR(128) | Field the error concerns (nullable) |
| rule | VARCHAR(128) | `missing_field`, `total_mismatch`, `line_item_sum_mismatch`, `duplicate_invoice`, `negative_amount`, `invalid_amount`, `future_date`, `invalid_date` |
| message | TEXT | Human-readable explanation |
| severity | VARCHAR(16) | `error` / `warning` |
| created_at | DATETIME | |

### processing_history (1—N with documents)
| Column | Type | Notes |
|---|---|---|
| id | INTEGER PK | |
| document_id | INTEGER FK → documents.id, indexed | CASCADE on delete |
| event | VARCHAR(128) | `uploaded`, `processing_started`, `completed`, `failed`, `corrected`, `reprocessed` |
| detail | TEXT | e.g. extractor used, fields changed |
| created_at | DATETIME, indexed | |

## ER diagram (text)

```
documents 1 ── 1 extraction_results
documents 1 ── N validation_errors
documents 1 ── N processing_history
```

## Indexes

- `documents.status`, `documents.filename`, `documents.created_at`
- `extraction_results.document_id` (unique), `invoice_number`, `supplier_name`, `needs_review`
- `validation_errors.document_id`, `processing_history.document_id`, `processing_history.created_at`

These cover the list/filter/search endpoints: status filtering, supplier and
invoice-number lookup, and the duplicate-invoice check (supplier + invoice
number + total).
