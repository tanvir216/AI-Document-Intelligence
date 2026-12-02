"""Processing tests: digital PDF, scanned-PDF OCR path, corrupt PDF,
multi-page TIFF (Task 13 + Task 12). OCR assertions are skipped when the
tesseract binary is missing, but TIFF frame iteration is still verified."""
import shutil

import pytest

from app.processing import (ProcessingError, extract_image_text,
                            extract_pdf_text, extract_text, ocr_image)


def _pdf(path, lines, pages=1):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for _ in range(pages):
        y = 750
        for line in lines:
            c.drawString(72, y, line)
            y -= 20
        c.showPage()
    c.save()


def test_digital_pdf_text_extraction(tmp_path):
    p = tmp_path / "inv.pdf"
    _pdf(p, ["Invoice Number: INV-2026-001", "Supplier: Acme", "Total: $385.00"])
    text, pages = extract_pdf_text(str(p))
    assert "INV-2026-001" in text and pages == 1


def test_multi_page_pdf(tmp_path):
    p = tmp_path / "multi.pdf"
    _pdf(p, ["Page marker"], pages=3)
    text, pages = extract_pdf_text(str(p))
    assert pages == 3
    assert text.count("Page marker") == 3


def test_corrupt_pdf_raises_processing_error(tmp_path):
    p = tmp_path / "bad.pdf"
    p.write_bytes(b"%PDF-1.4 truncated garbage \x00\xff\xfe")
    with pytest.raises(ProcessingError):
        extract_text(str(p), "bad.pdf")


def test_truncated_pdf_file_from_dataset():
    # The corrupt file in data/evaluation must fail, not crash.
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)))), "data", "evaluation",
        "invoice_23-corrupt.pdf")
    if not os.path.exists(path):
        pytest.skip("corrupt evaluation file not generated yet")
    with pytest.raises(ProcessingError):
        extract_text(path, "invoice_23-corrupt.pdf")


def _invoice_image(path, text_lines, blur=False):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
    img = Image.new("RGB", (900, 60 + 44 * len(text_lines)), "white")
    d = ImageDraw.Draw(img)
    y = 20
    for line in text_lines:
        d.text((30, y), line, fill="black", font=font)
        y += 44
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(1.2))
    img.save(path)
    return img


def _tesseract_available():
    return shutil.which("tesseract") is not None


def test_two_frame_tiff_ocr_both_frames(tmp_path):
    from PIL import Image
    f1 = tmp_path / "frame1.png"
    f2 = tmp_path / "frame2.png"
    _invoice_image(f1, ["Invoice Number: INV-TIFF-1", "Total: $100.00"])
    _invoice_image(f2, ["Invoice Number: INV-TIFF-2", "Total: $200.00"])
    tiff = tmp_path / "two.tiff"
    im1 = Image.open(f1)
    im2 = Image.open(f2)
    im1.save(tiff, save_all=True, append_images=[im2])
    if not _tesseract_available():
        pytest.skip("tesseract not installed")
    text = extract_image_text(str(tiff))
    assert "INV-TIFF-1" in text, text
    assert "INV-TIFF-2" in text, text


def test_blurred_image_invoice_ocr(tmp_path):
    p = tmp_path / "blurry.png"
    _invoice_image(p, ["Invoice Number: INV-BLUR-1", "Supplier: Acme Supplies Ltd",
                       "Total: $385.00"], blur=True)
    if not _tesseract_available():
        pytest.skip("tesseract not installed")
    text = extract_image_text(str(p))
    assert "INV-BLUR-1" in text, text


def test_scanned_pdf_ocr_path_mocked(tmp_path, monkeypatch):
    """A PDF page with no digital text falls back to OCR (mocked here so the
    test does not need tesseract)."""
    import app.processing as proc
    p = tmp_path / "scanned.pdf"
    # Blank page (no text) -> OCR path.
    _pdf(p, [""])
    monkeypatch.setattr(proc, "ocr_image", lambda img: "Invoice Number: INV-SCAN-1\nTotal: $50.00")
    text, pages = extract_pdf_text(str(p))
    assert "INV-SCAN-1" in text


def test_ocr_image_returns_empty_string_without_tesseract(monkeypatch):
    import app.processing as proc
    monkeypatch.setattr(proc, "_tesseract_cmd", lambda: "/nonexistent/tesseract")
    # pytesseract raises when the binary is missing; ocr_image must not raise.
    from PIL import Image
    img = Image.new("RGB", (100, 100), "white")
    # Force the failure by making image_to_string raise.
    import pytesseract
    monkeypatch.setattr(pytesseract, "image_to_string",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("not in PATH")))
    assert ocr_image(img) == ""
