"""Create the sample files in data/samples/ (1 PDF, 1 CSV, 1 XLSX)."""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from generate_dataset import make_invoice, write_pdf, write_csv, write_xlsx  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "samples")
os.makedirs(OUT, exist_ok=True)
inv = make_invoice(0)
write_pdf(inv, os.path.join(OUT, "sample-invoice.pdf"))
write_csv(inv, os.path.join(OUT, "sample-invoice.csv"))
write_xlsx(inv, os.path.join(OUT, "sample-invoice.xlsx"))
print("Samples written:", os.listdir(OUT), inv)
