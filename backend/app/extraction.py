"""Deterministic rule-based invoice extraction (default extractor).

Never invents values: a field that cannot be found with reasonable confidence
is returned as None with a low field confidence, so validation flags it for
review. An optional LLM path (llm.py) is used only when OPENAI_API_KEY is set.
"""
import re
from datetime import datetime

MONEY_RE = r"[$€£¥]?\s*([\d,]+(?:\.\d{2})?)"
DATE_RES = [
    r"(\d{4}-\d{2}-\d{2})",
    r"(\d{2}/\d{2}/\d{4})",
    r"(\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4})",
    r"(\d{1,2}[-.]\d{1,2}[-.]\d{4})",
]
CURRENCIES = {"$": "USD", "€": "EUR", "£": "GBP", "¥": "JPY", "USD": "USD",
              "EUR": "EUR", "GBP": "GBP", "BDT": "BDT", "TK": "BDT", "₹": "INR"}


BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _normalize_bengali(text: str) -> str:
    """Convert Bengali digits (০-৯) to ASCII so regexes work on challans
    like 'মোট (অংকে) = ১,৫০০.০০' and 'চালান নং ২৬২৭-০০৩৩২১৯৮২৪১'."""
    return (text or "").translate(BN_DIGITS)


def _money(s):
    try:
        return float(str(s).replace(",", "").replace("$", "").strip())
    except (ValueError, TypeError):
        return None


def _find_amount(text, labels):
    """Search `Label: <amount>` / `Label <amount>` for the first matching label."""
    for label in labels:
        m = re.search(rf"\b{label}\b\s*[:\-]?\s*[$€£¥]?\s*([\d,]+(?:\.\d{{2}})?)",
                      text, re.IGNORECASE)
        if m:
            v = _money(m.group(1))
            if v is not None:
                return v
    return None


def _find_label_value(text, labels):
    for label in labels:
        m = re.search(rf"{label}\s*[:\-]\s*(.+)", text, re.IGNORECASE)
        if m:
            v = m.group(1).strip().split("\n")[0].strip()
            v = re.sub(r"\s+", " ", v)
            if v:
                return v
    return None


def _parse_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d %B %Y", "%d %b %Y",
                "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw  # keep as-is; validator will flag an unparseable date


def _line_items(text):
    """Rows like `Widget A  2  100.00  200.00` or `Widget A | 2 | 100.00 | 200.00`."""
    items = []
    pat = re.compile(
        r"^(.+?)\s*[|,\t]\s*(\d+(?:\.\d+)?)\s*[|,\t]\s*[$€£¥]?\s*([\d,]+(?:\.\d{1,2})?)\s*[|,\t]\s*[$€£¥]?\s*([\d,]+(?:\.\d{1,2})?)\s*$",
        re.MULTILINE)
    for m in pat.finditer(text):
        desc = m.group(1).strip()
        if "|" in desc:
            # The "description" swallowed pipe separators: this is a
            # multi-column header/values row (e.g. a spreadsheet row), not
            # a line item.
            continue
        if re.search(r"subtotal|total|tax|invoice|date|supplier|customer|description|item",
                     desc, re.IGNORECASE):
            continue
        qty, unit, amt = _money(m.group(2)), _money(m.group(3)), _money(m.group(4))
        if qty is not None and amt is not None:
            items.append({"description": desc, "quantity": qty,
                          "unit_price": unit, "amount": amt})
    if items:
        return items
    # Fallback: `Description ... qty x unit = amount` style lines
    pat2 = re.compile(r"^(.+?)\s+(\d+(?:\.\d+)?)\s*[x×]\s*([\d,]+(?:\.\d{1,2})?)\s*=\s*([\d,]+(?:\.\d{1,2})?)\s*$",
                      re.MULTILINE)
    for m in pat2.finditer(text):
        items.append({"description": m.group(1).strip(), "quantity": _money(m.group(2)),
                      "unit_price": _money(m.group(3)), "amount": _money(m.group(4))})
    return items


def _header_value_pairs(text: str) -> dict:
    """Spreadsheet/CSV layout: a header row followed by a values row, e.g.
    `Invoice Number | Invoice Date | Supplier | ...` then `INV-1 | 2026-.. | Acme | ...`.
    Returns {normalised_header: value}."""
    pairs = {}
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    for i, line in enumerate(lines[:-1]):
        cells = [c.strip() for c in re.split(r"\s*\|\s*", line)]
        if len(cells) < 2:
            continue
        # Normalise headers: 'invoice_number' -> 'invoice number',
        # 'supplier_name' -> 'supplier name', so CSV/XLSX headers match.
        lowered = [c.lower().replace("_", " ").strip() for c in cells]
        if not any(h in lowered for h in ("invoice number", "supplier", "supplier name", "total")):
            continue
        vals = [c.strip() for c in re.split(r"\s*\|\s*", lines[i + 1])]
        if len(vals) != len(cells):
            continue
        for h, v in zip(lowered, vals):
            pairs[h] = v
    # Map the long header names to the short keys extract_invoice expects.
    if "supplier name" in pairs:
        pairs.setdefault("supplier", pairs["supplier name"])
    if "customer name" in pairs:
        pairs.setdefault("customer", pairs["customer name"])
    return pairs


def extract_invoice(text: str) -> dict:
    text = _normalize_bengali(text or "")
    pairs = _header_value_pairs(text)
    is_challan = bool(re.search(r"challan|চালান", text, re.IGNORECASE))
    # Currency: first symbol/code seen.
    currency = None
    if "টাকা" in text:
        currency = "BDT"
    else:
        for sym, code in CURRENCIES.items():
            if sym in text:
                currency = code
                break

    inv_no = pairs.get("invoice number")
    if not inv_no:
        m = re.search(r"(?:invoice|challan|bill)\s*(?:no\.?|number|#|id)\s*[:#\-]?\s*([A-Za-z0-9][A-Za-z0-9\-/]{2,30})",
                      text, re.IGNORECASE)
        if not m:
            m = re.search(r"চালান নং[:\s]*([0-9][0-9\-]{2,30})", text)
        if m:
            inv_no = m.group(1).strip()

    inv_date = pairs.get("invoice date")
    if not inv_date:
        m = re.search(r"(?:invoice\s+date|date|তারিখ)\s*[:\-]?\s*(" + "|".join(DATE_RES) + r")",
                      text, re.IGNORECASE)
        if m:
            inv_date = m.group(1)
    inv_date = _parse_date(inv_date) if inv_date else None

    supplier = pairs.get("supplier") or _find_label_value(text, ["supplier", "from", "vendor", "billed by", "seller", "ব্যাংক", "bank"])
    customer = pairs.get("customer") or _find_label_value(text, ["customer", "bill to", "billed to", "buyer", "client"])

    subtotal = _money(pairs["subtotal"]) if pairs.get("subtotal") else _find_amount(text, ["subtotal", "sub total", "net amount"])
    tax = _money(pairs["tax"]) if pairs.get("tax") else _find_amount(text, ["tax", "vat", "gst"])
    total = _money(pairs["total"]) if pairs.get("total") else _find_amount(text, ["total amount", "grand total", "amount due", "total"])
    if total is None:
        m = re.search(r"মোট\s*(?:\(অংকে\))?\s*=\s*([\d,]+(?:\.\d{1,2})?)", text)
        if m:
            total = _money(m.group(1))
    # A challan is a single payment with no tax breakdown: if no subtotal/tax
    # labels exist, subtotal and tax stay None (never invented) — validation
    # then flags the document NEEDS_REVIEW for the missing subtotal/tax.
    # 'Total' regex can catch the subtotal line first if labels overlap; prefer
    # the last 'Total' occurrence when several exist.
    totals = re.findall(r"\b(?:grand\s+)?total\b\s*[:\-]?\s*[$€£¥]?\s*([\d,]+(?:\.\d{2})?)",
                        text, re.IGNORECASE)
    if totals and total is None:
        total = _money(totals[-1])

    items = _line_items(text)
    # If no explicit subtotal but line items exist, subtotal = sum of items.
    if subtotal is None and items:
        subtotal = round(sum(i["amount"] or 0 for i in items), 2)

    fields = {"invoice_number": inv_no, "invoice_date": inv_date,
              "supplier_name": supplier, "customer_name": customer,
              "subtotal": subtotal, "tax": tax, "total": total, "currency": currency}
    conf = {}
    for k, v in fields.items():
        conf[k] = 0.95 if v is not None else 0.0
    conf["line_items"] = 0.9 if items else 0.0
    present = sum(1 for v in fields.values() if v is not None) + (1 if items else 0)
    confidence = round(present / 9.0, 3)

    return {**fields, "line_items": items, "confidence": confidence,
            "field_confidences": conf, "extractor": "rule-based"}
