from app.extraction import extract_invoice, split_invoices


def test_vat_percentage_is_not_taken_as_tax():
    e = extract_invoice("Invoice No: INV-100\nSubtotal: 1000.00\nVAT 15% 150.00\nTotal: 1150.00")
    assert e["tax"] == 150.0


def test_percentage_only_tax_stays_null():
    e = extract_invoice("Invoice No: INV-102\nSubtotal: 1000.00\nTax: 10%\nTotal: 1,100.00")
    assert e["tax"] is None


def test_european_number_format():
    e = extract_invoice("Invoice No: A-3\nSubtotal: 1.000,00\nTax: 190,00\nTotal: 1.190,00 EUR")
    assert (e["subtotal"], e["tax"], e["total"]) == (1000.0, 190.0, 1190.0)


def test_address_is_not_supplier():
    e = extract_invoice("From: 12 Main Street, Dhaka\nTotal: 50")
    assert e["supplier_name"] is None


def test_split_multi_invoice_text():
    t = ("Invoice No: INV-1\nSupplier: A\nTotal: 110.00\n\n"
         "Invoice No: INV-2\nSupplier: B\nTotal: 220.00\n")
    parts = split_invoices(t)
    assert len(parts) == 2
    assert extract_invoice(parts[1])["invoice_number"] == "INV-2"


def test_single_invoice_not_split():
    assert len(split_invoices("Invoice No: X-1\nTotal: 5\nInvoice No: X-1")) == 1