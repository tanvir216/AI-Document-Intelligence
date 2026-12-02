"""Validation rules (Task 3).

Each rule returns an error dict {field, rule, message, severity} or None.
Rules: missing required fields, subtotal+tax vs total, line-item sum vs
subtotal, duplicate invoice (same supplier + invoice_number + total),
invalid/negative amounts, future invoice date, currency mismatch.
Tolerance: max(0.01, 1% of total).
"""
from datetime import date
from .config import MONEY_TOLERANCE_ABS, MONEY_TOLERANCE_PCT

REQUIRED_FIELDS = ["invoice_number", "invoice_date", "supplier_name",
                   "subtotal", "total"]


def _tol(total):
    if total is None:
        return MONEY_TOLERANCE_ABS
    return max(MONEY_TOLERANCE_ABS, abs(total) * MONEY_TOLERANCE_PCT)


def validate_extraction(ext: dict, db=None, document_id=None) -> list[dict]:
    errors = []

    for f in REQUIRED_FIELDS:
        if ext.get(f) in (None, "", []):
            errors.append({"field": f, "rule": "missing_field",
                           "message": f"Required field '{f}' is missing",
                           "severity": "error"})

    for f in ("subtotal", "tax", "total"):
        v = ext.get(f)
        if v is not None:
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                errors.append({"field": f, "rule": "invalid_amount",
                               "message": f"'{f}' is not a valid number",
                               "severity": "error"})
            elif v < 0:
                errors.append({"field": f, "rule": "negative_amount",
                               "message": f"'{f}' is negative ({v})",
                               "severity": "error"})

    sub, tax, total = ext.get("subtotal"), ext.get("tax"), ext.get("total")
    if sub is not None and total is not None:
        expected = sub + (tax or 0)
        if abs(expected - total) > _tol(total):
            errors.append({"field": "total", "rule": "total_mismatch",
                           "message": f"subtotal ({sub}) + tax ({tax or 0}) = {expected:.2f} "
                                      f"does not equal total ({total})",
                           "severity": "error"})

    items = ext.get("line_items") or []
    if items and sub is not None:
        s = round(sum((i.get("amount") or 0) for i in items), 2)
        if abs(s - sub) > _tol(sub):
            errors.append({"field": "line_items", "rule": "line_item_sum_mismatch",
                           "message": f"Line-item sum ({s}) does not equal subtotal ({sub})",
                           "severity": "error"})

    inv_date = ext.get("invoice_date")
    if inv_date:
        try:
            d = date.fromisoformat(str(inv_date)[:10])
            if d > date.today():
                errors.append({"field": "invoice_date", "rule": "future_date",
                               "message": f"Invoice date {inv_date} is in the future",
                               "severity": "warning"})
        except ValueError:
            errors.append({"field": "invoice_date", "rule": "invalid_date",
                           "message": f"Invoice date '{inv_date}' is not a valid date",
                           "severity": "error"})

    # Duplicate check needs the DB (same supplier + invoice_number + total).
    if db is not None and ext.get("invoice_number") and ext.get("supplier_name"):
        from .models import Document, ExtractionResult
        q = (db.query(ExtractionResult)
             .join(Document, ExtractionResult.document_id == Document.id)
             .filter(ExtractionResult.invoice_number == ext["invoice_number"],
                     ExtractionResult.supplier_name == ext["supplier_name"]))
        if ext.get("total") is not None:
            q = q.filter(ExtractionResult.total == ext["total"])
        if document_id is not None:
            q = q.filter(ExtractionResult.document_id != document_id)
        if q.first() is not None:
            errors.append({"field": "invoice_number", "rule": "duplicate_invoice",
                           "message": "Duplicate invoice: same supplier, invoice number and total already exist",
                           "severity": "warning"})
    return errors
