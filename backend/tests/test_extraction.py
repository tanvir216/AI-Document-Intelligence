"""Extraction tests: rule-based extractor on a known invoice (Task 2)."""
from app.extraction import extract_invoice
from tests.conftest import SAMPLE_TEXT


def test_extract_all_fields():
    ext = extract_invoice(SAMPLE_TEXT)
    assert ext["invoice_number"] == "INV-2026-001"
    assert ext["invoice_date"] == "2026-11-15"
    assert ext["supplier_name"] == "Acme Supplies Ltd"
    assert ext["customer_name"] == "Globex Corp"
    assert ext["subtotal"] == 350.00
    assert ext["tax"] == 35.00
    assert ext["total"] == 385.00
    assert ext["currency"] == "USD"
    assert len(ext["line_items"]) == 2
    assert ext["line_items"][0]["description"] == "Widget A"
    assert ext["confidence"] > 0.8


def test_missing_fields_are_null_not_invented():
    ext = extract_invoice("INVOICE\nSupplier: Only Supplier\nTotal: $10.00\n")
    assert ext["invoice_number"] is None
    assert ext["invoice_date"] is None
    assert ext["subtotal"] is None
    assert ext["total"] == 10.00
    assert ext["field_confidences"]["invoice_number"] == 0.0


def test_csv_header_with_underscores():
    text = ("invoice_number | invoice_date | supplier_name | customer_name | subtotal | tax | total | currency\n"
            "INV-2026-077 | 2026-11-28 | Green Grocery | Tanvir Ahammed | 1200 | 120 | 1320 | BDT")
    ext = extract_invoice(text)
    assert ext["invoice_number"] == "INV-2026-077"
    assert ext["invoice_date"] == "2026-11-28"
    assert ext["supplier_name"] == "Green Grocery"
    assert ext["customer_name"] == "Tanvir Ahammed"
    assert ext["total"] == 1320.0


def test_challan_number_and_bengali_digits():
    text = ("চালান নং ২৬২৭-০০৩৩২১৯৮২৪১\nতারিখ: ০১/১২/২০২৬ খ্রি.\n"
            "সদর দপ্তর, বাংলাদেশ পুলিশ\nমোট (অংকে) = ১,৫০০.০০\nটাকা (কথায়): এক হাজার পাঁচ শত টাকা")
    ext = extract_invoice(text)
    assert ext["invoice_number"] == "2627-00332198241"
    assert ext["invoice_date"] == "2026-12-01"
    assert ext["total"] == 1500.0
    assert ext["currency"] == "BDT"
    # No generic supplier label is present in this text, so the supplier must
    # stay null — the old hard-coded "বাংলাদেশ পুলিশ" string is gone.
    assert ext["supplier_name"] is None
    # A challan has no subtotal/tax breakdown: never invent subtotal=total/tax=0.
    assert ext["subtotal"] is None
    assert ext["tax"] is None


def test_empty_text_returns_all_null():
    ext = extract_invoice("")
    assert ext["invoice_number"] is None
    assert ext["total"] is None
    assert ext["line_items"] == []
    assert ext["confidence"] == 0.0
