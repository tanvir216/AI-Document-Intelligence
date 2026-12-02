"""Generate docs/architecture-diagram.png with matplotlib (boxes + arrows)."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "architecture-diagram.png")

BOXES = [
    ("User / Browser", 0.5, 8.5, 2.2, 0.9),
    ("React Frontend\n(Vite)", 3.5, 8.5, 2.2, 0.9),
    ("FastAPI Backend\n(main.py + routers)", 6.5, 8.5, 2.4, 0.9),
    ("BackgroundTasks\n(Queue / Worker)", 6.5, 6.5, 2.4, 0.9),
    ("Text extraction\nPyMuPDF / pdfplumber", 3.5, 6.5, 2.2, 0.9),
    ("OCR\npytesseract + Pillow", 3.5, 4.8, 2.2, 0.9),
    ("AI Extractor\nRule-based / OpenAI LLM", 6.5, 4.8, 2.4, 0.9),
    ("Validator\n(money / duplicate / date)", 6.5, 3.1, 2.4, 0.9),
    ("PostgreSQL / SQLite\n(SQLAlchemy models)", 3.5, 3.1, 2.2, 0.9),
    ("Search\nKeyword + TF-IDF semantic", 0.5, 3.1, 2.2, 0.9),
    ("Spreadsheet parser\npandas / openpyxl / csv", 0.5, 6.5, 2.2, 0.9),
]
ARROWS = [((2.7, 8.95), (3.5, 8.95)), ((5.7, 8.95), (6.5, 8.95)),
          ((7.7, 8.5), (7.7, 7.4)), ((6.5, 6.95), (5.7, 6.95)),
          ((4.6, 6.5), (4.6, 5.7)), ((5.7, 5.25), (6.5, 5.25)),
          ((7.7, 4.8), (7.7, 4.0)), ((6.5, 3.55), (5.7, 3.55)),
          ((3.5, 3.55), (2.7, 3.55)), ((1.6, 6.5), (1.6, 4.0))]

fig, ax = plt.subplots(figsize=(10, 10))
ax.set_xlim(0, 9.5); ax.set_ylim(2.2, 10); ax.axis("off")
ax.set_title("AI Document Intelligence System — Architecture", fontsize=15, pad=16)
for label, x, y, w, h in BOXES:
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08",
                                facecolor="#dbeafe", edgecolor="#1e40af"))
    ax.text(x + w / 2, y + h / 2, label, ha="center", va="center", fontsize=9)
for (x1, y1), (x2, y2) in ARROWS:
    ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="->",
                                 mutation_scale=14, color="#1e40af"))
ax.text(4.75, 2.5, "Upload → extract → OCR (if scanned) → AI extract → validate → store → search",
        ha="center", fontsize=10, style="italic")
plt.tight_layout()
plt.savefig(OUT, dpi=150)
print("Wrote", OUT)
