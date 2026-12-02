"""Spreadsheet / CSV / PDF processing tests (Task 1)."""
import os

import pytest

from app.processing import (ProcessingError, detect_file_type, extract_csv_text,
                            extract_pdf_text, extract_spreadsheet_text,
                            extract_text)


def test_detect_file_type():
    assert detect_file_type("a.pdf") == "pdf"
    assert detect_file_type("a.PNG") == "image"
    assert detect_file_type("a.xlsx") == "spreadsheet"
    assert detect_file_type("a.csv") == "csv"
    assert detect_file_type("a.txt") == "unknown"


def test_csv_parsing(tmp_path):
    p = tmp_path / "inv.csv"
    p.write_text("Invoice Number,Supplier,Total\nINV-9,Acme,385.00\n")
    text = extract_csv_text(str(p))
    assert "INV-9" in text and "Acme" in text


def test_xlsx_parsing_all_sheets(tmp_path):
    import openpyxl
    p = tmp_path / "inv.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Invoices"
    ws.append(["Invoice Number", "Supplier", "Total"])
    ws.append(["INV-7", "Acme", 385.00])
    ws2 = wb.create_sheet("Notes"); ws2.append(["hello"])
    wb.save(p)
    text, sheets = extract_spreadsheet_text(str(p))
    assert "INV-7" in text and sheets == 2


def test_pdf_text_extraction(tmp_path):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    p = tmp_path / "inv.pdf"
    c = canvas.Canvas(str(p), pagesize=A4)
    c.drawString(72, 750, "Invoice Number: INV-2026-001")
    c.drawString(72, 730, "Supplier: Acme Supplies Ltd")
    c.drawString(72, 710, "Total: $385.00")
    c.showPage()
    c.drawString(72, 750, "Page two text")
    c.save()
    text, pages = extract_pdf_text(str(p))
    assert "INV-2026-001" in text and pages == 2


def test_xls_parsing(tmp_path):
    import xlwt
    p = tmp_path / "inv.xls"
    wb = xlwt.Workbook()
    ws = wb.add_sheet("Invoices")
    ws.write(0, 0, "Invoice Number"); ws.write(0, 1, "Supplier"); ws.write(0, 2, "Total")
    ws.write(1, 0, "INV-XLS-1"); ws.write(1, 1, "Acme"); ws.write(1, 2, 385.00)
    wb.save(str(p))
    text, sheets = extract_spreadsheet_text(str(p))
    assert "INV-XLS-1" in text and "Acme" in text
    from app.extraction import extract_invoice
    ext = extract_invoice(text)
    assert ext["invoice_number"] == "INV-XLS-1"
    assert ext["total"] == 385.00


def test_extract_text_dispatch_csv(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Supplier,Total\nAcme,100\n")
    text, meta = extract_text(str(p), "x.csv")
    assert "Acme" in text
