"""Generate a labeled synthetic evaluation dataset (20 invoices).

Formats: 10 PDF (reportlab), 4 CSV, 3 XLSX (openpyxl), 3 PNG (Pillow, rendered
text invoices — OCR path). Writes data/evaluation/*.pdf|csv|xlsx|png and
data/evaluation/ground_truth.json with the exact values used to render each file.
Deterministic (seed 42) so re-runs reproduce the same dataset.
"""
import csv
import json
import os
import random
import sys

random.seed(42)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "evaluation")
os.makedirs(OUT, exist_ok=True)

SUPPLIERS = ["Acme Supplies Ltd", "Globex Corp", "Initech LLC", "Umbrella Trading",
             "Stark Industries", "Wayne Enterprises", "Hooli Inc", "Pied Piper Ltd"]
CUSTOMERS = ["Northwind Traders", "Contoso Ltd", "Fabrikam Inc", "Adventure Works"]
ITEMS = [("Widget A", 100.0), ("Widget B", 50.0), ("Gadget X", 75.5),
         ("Service Hours", 120.0), ("Cable Set", 25.0), ("Monitor 24in", 180.0)]


def make_invoice(i):
    supplier = SUPPLIERS[i % len(SUPPLIERS)]
    customer = CUSTOMERS[i % len(CUSTOMERS)]
    n_items = random.choice([1, 2, 2, 3])
    chosen = random.sample(ITEMS, n_items)
    lines = []
    for name, price in chosen:
        qty = random.randint(1, 4)
        lines.append({"description": name, "quantity": qty,
                      "unit_price": price, "amount": round(qty * price, 2)})
    subtotal = round(sum(l["amount"] for l in lines), 2)
    tax = round(subtotal * 0.10, 2)
    total = round(subtotal + tax, 2)
    return {"invoice_number": f"INV-2026-{i+1:03d}",
            "invoice_date": f"2026-11-{1 + (i % 28):02d}",
            "supplier_name": supplier, "customer_name": customer,
            "subtotal": subtotal, "tax": tax, "total": total,
            "currency": "USD", "line_items": lines}


def invoice_text(inv):
    lines = ["INVOICE",
             f"Invoice Number: {inv['invoice_number']}",
             f"Invoice Date: {inv['invoice_date']}",
             f"Supplier: {inv['supplier_name']}",
             f"Customer: {inv['customer_name']}",
             "Description | Qty | Unit Price | Amount"]
    for l in inv["line_items"]:
        lines.append(f"{l['description']} | {l['quantity']} | {l['unit_price']:.2f} | {l['amount']:.2f}")
    lines += [f"Subtotal: ${inv['subtotal']:.2f}",
              f"Tax: ${inv['tax']:.2f}",
              f"Total: ${inv['total']:.2f}"]
    return "\n".join(lines)


def write_pdf(inv, path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=A4)
    y = 780
    for line in invoice_text(inv).split("\n"):
        c.drawString(72, y, line)
        y -= 22
    c.save()


def write_csv(inv, path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Invoice Number", "Invoice Date", "Supplier", "Customer",
                    "Subtotal", "Tax", "Total"])
        w.writerow([inv["invoice_number"], inv["invoice_date"], inv["supplier_name"],
                    inv["customer_name"], f"${inv['subtotal']:.2f}", f"${inv['tax']:.2f}", f"${inv['total']:.2f}"])
        w.writerow([])
        w.writerow(["Description", "Qty", "Unit Price", "Amount"])
        for l in inv["line_items"]:
            w.writerow([l["description"], l["quantity"], f"${l['unit_price']:.2f}", f"${l['amount']:.2f}"])


def write_xlsx(inv, path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Invoice Number", "Invoice Date", "Supplier", "Customer",
               "Subtotal", "Tax", "Total"])
    ws.append([inv["invoice_number"], inv["invoice_date"], inv["supplier_name"],
               inv["customer_name"], f"${inv['subtotal']:.2f}", f"${inv['tax']:.2f}", f"${inv['total']:.2f}"])
    ws.append([])
    ws.append(["Description", "Qty", "Unit Price", "Amount"])
    for l in inv["line_items"]:
        ws.append([l["description"], l["quantity"], f"${l['unit_price']:.2f}", f"${l['amount']:.2f}"])
    wb.save(path)


def write_png(inv, path, blur=0.0):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 26)
    except Exception:
        font = ImageFont.load_default()
    lines = invoice_text(inv).split("\n")
    img = Image.new("RGB", (900, 60 + 42 * len(lines)), "white")
    d = ImageDraw.Draw(img)
    y = 20
    for line in lines:
        d.text((30, y), line, fill="black", font=font)
        y += 42
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    img.save(path)


def write_scanned_pdf(inv, path):
    """A 'scanned' PDF: the invoice is rendered as an image and embedded,
    so there is no digital text layer — the OCR path must read it."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    tmp_png = path + ".tmp.png"
    write_png(inv, tmp_png)
    c = canvas.Canvas(path, pagesize=A4)
    c.drawImage(tmp_png, 40, 120, width=520, height=640,
                preserveAspectRatio=True, mask="auto")
    c.save()
    os.remove(tmp_png)


def write_blurry_png(inv, path):
    write_png(inv, path, blur=1.6)


def write_corrupt_pdf(inv, path):
    """Truncated PDF: valid header, then garbage / cut off mid-stream.
    Must be counted as a failure by evaluate.py, never a crash."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    tmp = path + ".tmp.pdf"
    write_pdf(inv, tmp)
    with open(tmp, "rb") as f:
        data = f.read()
    os.remove(tmp)
    with open(path, "wb") as f:
        f.write(data[: len(data) // 3])  # keep header, drop most of the body
        f.write(b"\x00\xff\xfe garbage")


def different_layout_text(inv):
    """Same fields, different order and labels: 'Bill No', 'Amount Due',
    supplier first as 'From', no 'Invoice Number' label at all."""
    lines = ["PAYMENT REQUEST",
             f"From: {inv['supplier_name']}",
             f"Bill No: {inv['invoice_number']}",
             f"Date: {inv['invoice_date']}",
             f"Billed To: {inv['customer_name']}",
             "Item | Qty | Price | Amount"]
    for l in inv["line_items"]:
        lines.append(f"{l['description']} | {l['quantity']} | {l['unit_price']:.2f} | {l['amount']:.2f}")
    lines += [f"Net Amount: ${inv['subtotal']:.2f}",
              f"VAT: ${inv['tax']:.2f}",
              f"Amount Due: ${inv['total']:.2f}"]
    return "\n".join(lines)


def write_different_layout_pdf(inv, path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=A4)
    y = 780
    for line in different_layout_text(inv).split("\n"):
        c.drawString(72, y, line)
        y -= 22
    c.save()


def main():
    # Clean previous generated files (keep ground truth regeneration deterministic).
    for f in os.listdir(OUT):
        if f.startswith("invoice_"):
            os.remove(os.path.join(OUT, f))
    truth = []
    specs = ([("pdf", write_pdf, "digital_pdf")] * 10
             + [("csv", write_csv, "csv")] * 4
             + [("xlsx", write_xlsx, "xlsx")] * 3
             + [("png", write_png, "image_ocr")] * 3)
    for i, (ext, writer, category) in enumerate(specs):
        inv = make_invoice(i)
        fname = f"invoice_{i+1:02d}.{ext}"
        writer(inv, os.path.join(OUT, fname))
        truth.append({"file": fname, "category": category, **inv})
    # Hard categories (21-24): scanned PDF, blurry image, corrupt file,
    # different-layout invoice. These are the honest stress test.
    hard = [
        (21, "pdf", write_scanned_pdf, "scanned_pdf"),
        (22, "png", write_blurry_png, "blurry_image"),
        (23, "pdf", write_corrupt_pdf, "corrupt_file"),
        (24, "pdf", write_different_layout_pdf, "different_layout"),
    ]
    for i, ext, writer, category in hard:
        inv = make_invoice(i - 1)
        # Different-layout uses a supplier/labels the standard templates never use.
        if category == "different_layout":
            inv["supplier_name"] = "Riverbank Traders Ltd"
        fname = f"invoice_{i:02d}.{ext}"
        writer(inv, os.path.join(OUT, fname))
        truth.append({"file": fname, "category": category, **inv})
    with open(os.path.join(OUT, "ground_truth.json"), "w") as f:
        json.dump(truth, f, indent=2)
    print(f"Generated {len(truth)} invoices in {OUT}")


if __name__ == "__main__":
    main()
