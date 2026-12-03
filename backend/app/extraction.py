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
    return (text or "").translate(BN_DIGITS)


NUM = r"\d[\d.,]*\d|\d"


def _parse_number(raw):
    if raw is None:
        return None
    t = re.sub(r"[^\d.,]", "", str(raw).replace("\u00a0", " "))
    if not t or not re.search(r"\d", t):
        return None
    last = max(t.rfind("."), t.rfind(","))
    if last == -1:
        return float(t)
    frac = t[last + 1:]
    if len(frac) in (1, 2) and not (t.count(t[last]) > 1):
        return float(re.sub(r"[.,]", "", t[:last]) + "." + frac)
    return float(re.sub(r"[.,]", "", t))


def _money(s):
    try:
        return _parse_number(s)
    except (ValueError, TypeError):
        return None


def _find_amount(text, labels):
    for label in labels:
        m = re.search(
            rf"\b{label}\b\s*(?:\(?\s*\d+(?:\.\d+)?\s*%\s*\)?)?\s*[:\-]?\s*"
            rf"[$€£¥]?\s*({NUM})(?![\d]|\s*%)",
            text, re.IGNORECASE)
        if m:
            v = _money(m.group(1))
            if v is not None:
                return v
    return None


ADDRESS_HINT = re.compile(
    r"^\d|\b(street|st\.|road|rd\.|avenue|ave\.|lane|floor|suite|p\.?o\.? box)\b",
    re.IGNORECASE)


def _looks_like_address(v):
    return bool(v and ADDRESS_HINT.search(v))


def split_invoices(text):
    text = text or ""
    pat = re.compile(
        r"^[ \t]*(?:tax\s+)?(?:invoice|challan|bill)\s*(?:no\.?|number|#|id)\s*[:#\-]?\s*"
        r"([A-Za-z0-9][A-Za-z0-9\-/]{2,30})",
        re.IGNORECASE | re.MULTILINE)
    hits = [(m.start(), m.group(1)) for m in pat.finditer(text)]
    if len({n for _, n in hits}) < 2:
        return [text]
    chunks, seen = [], None
    starts = []
    for pos, num in hits:
        if num != seen:
            starts.append(pos)
            seen = num
    starts.append(len(text))
    for a, b in zip(starts, starts[1:]):
        chunk = text[a:b].strip()
        if chunk:
            chunks.append(chunk)
    return chunks or [text]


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
    return raw


def _line_items(text):
    items = []
    pat = re.compile(
        r"^(.+?)\s*[|,\t]\s*(\d+(?:\.\d+)?)\s*[|,\t]\s*[$€£¥]?\s*([\d,]+(?:\.\d{1,2})?)\s*[|,\t]\s*[$€£¥]?\s*([\d,]+(?:\.\d{1,2})?)\s*$",
        re.MULTILINE)
    for m in pat.finditer(text):
        desc = m.group(1).strip()
        if "|" in desc:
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
    pat2 = re.compile(r"^(.+?)\s+(\d+(?:\.\d+)?)\s*[x×]\s*([\d,]+(?:\.\d{1,2})?)\s*=\s*([\d,]+(?:\.\d{1,2})?)\s*$",
                      re.MULTILINE)
    for m in pat2.finditer(text):
        items.append({"description": m.group(1).strip(), "quantity": _money(m.group(2)),
                      "unit_price": _money(m.group(3)), "amount": _money(m.group(4))})
    return items


def _header_value_pairs(text: str) -> dict:
    pairs = {}
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    for i, line in enumerate(lines[:-1]):
        cells = [c.strip() for c in re.split(r"\s*\|\s*", line)]
        if len(cells) < 2:
            continue
        lowered = [c.lower().replace("_", " ").strip() for c in cells]
        if not any(h in lowered for h in ("invoice number", "supplier", "supplier name", "total")):
            continue
        vals = [c.strip() for c in re.split(r"\s*\|\s*", lines[i + 1])]
        if len(vals) != len(cells):
            continue
        for h, v in zip(lowered, vals):
            pairs[h] = v
    if "supplier name" in pairs:
        pairs.setdefault("supplier", pairs["supplier name"])
    if "customer name" in pairs:
        pairs.setdefault("customer", pairs["customer name"])
    return pairs


def extract_invoice(text: str) -> dict:
    text = _normalize_bengali(text or "")
    pairs = _header_value_pairs(text)
    is_challan = bool(re.search(r"challan|চালান", text, re.IGNORECASE))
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
    if _looks_like_address(supplier):
        supplier = None
    customer = pairs.get("customer") or _find_label_value(text, ["customer", "bill to", "billed to", "buyer", "client"])

    subtotal = _money(pairs["subtotal"]) if pairs.get("subtotal") else _find_amount(text, ["subtotal", "sub total", "net amount"])
    tax = _money(pairs["tax"]) if pairs.get("tax") else _find_amount(text, ["tax", "vat", "gst"])
    total = _money(pairs["total"]) if pairs.get("total") else _find_amount(text, ["total amount", "grand total", "amount due", "total"])
    if total is None:
        m = re.search(r"মোট\s*(?:\(অংকে\))?\s*=\s*([\d,]+(?:\.\d{1,2})?)", text)
        if m:
            total = _money(m.group(1))
    totals = re.findall(r"\b(?:grand\s+)?total\b\s*[:\-]?\s*[$€£¥]?\s*(" + NUM + r")",
                        text, re.IGNORECASE)
    if totals and total is None:
        total = _money(totals[-1])

    items = _line_items(text)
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