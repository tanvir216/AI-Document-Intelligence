"""Document processing: text extraction from PDFs, OCR for scanned docs/images,
and structured parsing of CSV / XLSX / XLS.

Design notes
- Digital PDF: PyMuPDF first (fast, multi-page), pdfplumber as fallback.
  If a page yields almost no text it is treated as scanned and OCR is tried.
- OCR: pytesseract + Pillow preprocessing (grayscale + threshold). If the
  `tesseract` binary is missing, OCR degrades gracefully: a warning is logged
  and extraction continues with whatever text exists — the job never crashes.
- Spreadsheets: pandas/openpyxl, all sheets; CSV via the csv module.
- Corrupt files: every parser is wrapped; on failure ProcessingError is raised
  and the caller marks the document FAILED with the error message.
"""
import csv
import io
import logging
import os
import re

logger = logging.getLogger(__name__)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
PDF_EXT = ".pdf"
SPREADSHEET_EXTS = {".xlsx", ".xls"}
CSV_EXT = ".csv"
ALLOWED_EXTS = {PDF_EXT, CSV_EXT} | IMAGE_EXTS | SPREADSHEET_EXTS


class ProcessingError(Exception):
    pass


def detect_file_type(filename: str) -> str:
    ext = os.path.splitext(filename)[1].lower()
    if ext == PDF_EXT:
        return "pdf"
    if ext in IMAGE_EXTS:
        return "image"
    if ext in SPREADSHEET_EXTS:
        return "spreadsheet"
    if ext == CSV_EXT:
        return "csv"
    return "unknown"


def _preprocess_image_for_ocr(image):
    """Grayscale + upscale + autocontrast + sharpen to help OCR on poor scans."""
    from PIL import ImageFilter, ImageOps
    g = image.convert("L")
    # Upscale small images — OCR accuracy improves noticeably.
    if g.width < 1200:
        scale = max(2, 1200 // max(g.width, 1))
        g = g.resize((g.width * scale, g.height * scale))
    g = ImageOps.autocontrast(g)
    return g.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3))


def _tesseract_cmd():
    """Find the tesseract binary even when it is not on PATH.

    On Windows the UB-Mannheim installer puts it at
    C:\\Program Files\\Tesseract-OCR\\tesseract.exe but does not always
    add it to PATH, which is why OCR failed with 'not in your PATH'
    even though Tesseract was installed. TESSERACT_CMD env var wins.
    """
    for cand in (os.environ.get("TESSERACT_CMD"),
                 r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                 r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"):
        if cand and os.path.exists(cand):
            return cand
    return None


def ocr_image(image) -> str:
    """OCR a Pillow image. Returns '' (with a warning) if tesseract is unavailable."""
    try:
        import pytesseract
        from PIL import Image
        cmd = _tesseract_cmd()
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        return pytesseract.image_to_string(_preprocess_image_for_ocr(image)) or ""
    except Exception as exc:  # tesseract binary missing, bad image, etc.
        logger.warning("OCR unavailable/failed: %s", exc)
        return ""


def extract_pdf_text(path: str) -> tuple[str, int]:
    """Return (text, page_count). Tries PyMuPDF, falls back to pdfplumber, then OCR."""
    text_parts, page_count = [], 0
    try:
        import fitz  # PyMuPDF
        doc = fitz.open(path)
        page_count = len(doc)
        for page in doc:
            t = page.get_text() or ""
            if len(t.strip()) < 20:
                # Likely a scanned page — try OCR on a rendered pixmap.
                try:
                    from PIL import Image
                    pix = page.get_pixmap(dpi=200)
                    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    t = ocr_image(img)
                except Exception as exc:
                    logger.warning("OCR on PDF page failed: %s", exc)
            text_parts.append(t)
        doc.close()
        text = "\n".join(text_parts)
        if text.strip():
            return text, page_count
    except Exception as exc:
        logger.warning("PyMuPDF failed (%s); trying pdfplumber", exc)

    try:
        import pdfplumber
        with pdfplumber.open(path) as pdf:
            page_count = page_count or len(pdf.pages)
            parts = []
            for page in pdf.pages:
                parts.append(page.extract_text() or "")
            text = "\n".join(parts)
            if text.strip():
                return text, page_count
    except Exception as exc:
        raise ProcessingError(f"Could not read PDF: {exc}") from exc
    if not text.strip():
        raise ProcessingError("PDF contains no extractable text and OCR produced nothing")
    return text, page_count


def extract_image_text(path: str) -> str:
    from PIL import Image
    try:
        with Image.open(path) as img:
            # TIFFs can hold many frames (pages): OCR every frame, not just
            # the first, and join the text.
            frames = []
            try:
                while True:
                    frames.append(img.copy())
                    img.seek(img.tell() + 1)
            except EOFError:
                pass
            if not frames:
                frames = [img.copy()]
            parts = [ocr_image(f) for f in frames]
            text = "\n".join(p for p in parts if p.strip())
    except ProcessingError:
        raise
    except Exception as exc:
        raise ProcessingError(f"Could not read image: {exc}") from exc
    if not text.strip():
        raise ProcessingError("OCR produced no text from image (tesseract may be missing or image unreadable)")
    return text


def extract_spreadsheet_text(path: str) -> tuple[str, int]:
    """All sheets -> plain text (one line per row, cells joined). Returns (text, sheet_count)."""
    try:
        import pandas as pd
        sheets = pd.read_excel(path, sheet_name=None, dtype=str, engine=None, header=None)
        lines, count = [], 0
        for name, df in sheets.items():
            count += 1
            lines.append(f"--- Sheet: {name} ---")
            df = df.dropna(how="all")
            for _, row in df.iterrows():
                cells = [str(c).strip() for c in row.tolist() if str(c).strip() not in ("", "nan")]
                if cells:
                    lines.append(" | ".join(cells))
        text = "\n".join(lines)
    except Exception as exc:
        raise ProcessingError(f"Could not read spreadsheet: {exc}") from exc
    if not text.strip():
        raise ProcessingError("Spreadsheet is empty")
    return text, count


def extract_csv_text(path: str) -> str:
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.reader(f))
    except Exception as exc:
        raise ProcessingError(f"Could not read CSV: {exc}") from exc
    if not rows:
        raise ProcessingError("CSV is empty")
    lines = [" | ".join(c for c in row if c.strip()) for row in rows]
    return "\n".join(l for l in lines if l.strip())


def extract_text(path: str, filename: str) -> tuple[str, dict]:
    """Dispatch by file type. Returns (text, meta) where meta has page/sheet counts."""
    ftype = detect_file_type(filename)
    if ftype == "pdf":
        text, pages = extract_pdf_text(path)
        return text, {"page_count": pages}
    if ftype == "image":
        text = extract_image_text(path)
        try:
            from PIL import Image
            with Image.open(path) as _im:
                frames = 1
                try:
                    while True:
                        _im.seek(_im.tell() + 1)
                        frames += 1
                except EOFError:
                    pass
        except Exception:
            frames = 1
        return text, {"page_count": frames}
    if ftype == "spreadsheet":
        text, sheets = extract_spreadsheet_text(path)
        return text, {"page_count": sheets}
    if ftype == "csv":
        return extract_csv_text(path), {"page_count": 1}
    raise ProcessingError(f"Unsupported file type: {os.path.splitext(filename)[1] or 'unknown'}")
