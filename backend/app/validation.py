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
        if tax is not None:
            expected = sub + tax
            if abs(expected - total) > _tol(total):
                errors.append({"field": "total", "rule": "total_mismatch",
                               "message": f"subtotal ({sub}) + tax ({tax}) = {expected:.2f} "
                                          f"does not equal total ({total})",
                               "severity": "error"})
        else:
            # Tax missing: do NOT treat it as 0. If subtotal alone != total,
            # the missing tax is an error (the difference is unexplained);
            # if subtotal == total, tax may genuinely be 0/absent -> warning.
            if abs(sub - total) > _tol(total):
                errors.append({"field": "tax", "rule": "missing_field",
                               "message": f"Required field 'tax' is missing (subtotal {sub} != total {total}, so the difference cannot be verified as tax)",
                               "severity": "error"})
            else:
                errors.append({"field": "tax", "rule": "missing_field",
                               "message": "Field 'tax' is missing (subtotal equals total, so tax may be 0 — please confirm)",
                               "severity": "warning"})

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


CROSS_CHECK_FIELDS = ["invoice_date", "supplier_name", "total", "subtotal",
                      "tax", "currency"]


def cross_document_check(ext: dict, db, document_id=None) -> list[dict]:
    """Cross-document (PDF-PDF / PDF-Excel) verification.

    Finds other ExtractionResults with the same invoice_number (a different
    document, ideally a different file_type) and compares invoice_date,
    supplier_name, total, subtotal, tax and currency. Each differing field
    produces {rule: "cross_document_mismatch", field, message naming both
    documents and both values, severity: "error"}.
    Returns [] when db is None, invoice_number is missing, or no other
    document shares the invoice number.
    """
    errors = []
    if db is None or not ext.get("invoice_number"):
        return errors
    from .models import Document, ExtractionResult
    others = (db.query(ExtractionResult)
              .join(Document, ExtractionResult.document_id == Document.id)
              .filter(ExtractionResult.invoice_number == ext["invoice_number"]))
    if document_id is not None:
        others = others.filter(ExtractionResult.document_id != document_id)
    for other in others.all():
        other_doc = other.document
        other_name = other_doc.filename if other_doc else f"document {other.document_id}"
        other_type = other_doc.file_type if other_doc else "?"
        this_name = f"document {document_id}" if document_id else "this document"
        for field in CROSS_CHECK_FIELDS:
            mine, theirs = ext.get(field), getattr(other, field, None)
            if mine is None or theirs is None:
                continue
            if field in ("total", "subtotal", "tax"):
                try:
                    if abs(float(mine) - float(theirs)) <= _tol(float(theirs)):
                        continue
                except (TypeError, ValueError):
                    if mine == theirs:
                        continue
            elif str(mine).strip() == str(theirs).strip():
                continue
            errors.append({
                "field": field, "rule": "cross_document_mismatch",
                "message": (f"Cross-document mismatch on '{field}': {this_name} has "
                            f"{mine!r} but {other_name} ({other_type}) has {theirs!r} "
                            f"for invoice {ext['invoice_number']}"),
                "severity": "error"})
    return errors
