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


def write_png(inv, path):
    from PIL import Image, ImageDraw, ImageFont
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
    img.save(path)


def main():
    # Clean previous generated files (keep ground truth regeneration deterministic).
    for f in os.listdir(OUT):
        if f.startswith("invoice_"):
            os.remove(os.path.join(OUT, f))
    truth = []
    specs = ([("pdf", write_pdf)] * 10 + [("csv", write_csv)] * 4 +
             [("xlsx", write_xlsx)] * 3 + [("png", write_png)] * 3)
    for i, (ext, writer) in enumerate(specs):
        inv = make_invoice(i)
        fname = f"invoice_{i+1:02d}.{ext}"
        writer(inv, os.path.join(OUT, fname))
        truth.append({"file": fname, **inv})
    with open(os.path.join(OUT, "ground_truth.json"), "w") as f:
        json.dump(truth, f, indent=2)
    print(f"Generated {len(truth)} invoices in {OUT}")


if __name__ == "__main__":
    main()
