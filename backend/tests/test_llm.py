"""LLM extraction tests — all mocked, no network, no API key (Task 8)."""
from unittest.mock import MagicMock, patch

import pytest

from app.llm import extract_with_llm, merge_llm_extraction

RULE = {"invoice_number": "INV-1", "invoice_date": None, "supplier_name": "Acme",
        "customer_name": None, "subtotal": 100.0, "tax": 10.0, "total": 110.0,
        "currency": "USD", "line_items": [], "confidence": 0.9,
        "field_confidences": {}, "extractor": "rule-based"}


def _fake_client(payload):
    client = MagicMock()
    msg = MagicMock()
    msg.content = __import__("json").dumps(payload)
    choice = MagicMock()
    choice.message = msg
    client.chat.completions.create.return_value = MagicMock(choices=[choice])
    return client


def test_llm_fills_missing_field():
    payload = {"invoice_number": None, "invoice_date": "2026-11-15",
               "supplier_name": None, "customer_name": "Globex",
               "subtotal": None, "tax": None, "total": None,
               "currency": None, "line_items": []}
    with patch("openai.OpenAI", return_value=_fake_client(payload)):
        out = extract_with_llm("Invoice text", "fake-key")
    assert out is not None
    assert out["invoice_date"] == "2026-11-15"
    assert out["customer_name"] == "Globex"


def test_llm_failure_returns_none():
    with patch("openai.OpenAI", side_effect=RuntimeError("boom")):
        assert extract_with_llm("text", "fake-key") is None


def test_llm_never_overrides_rule_based_value():
    llm = {"invoice_number": "INV-OTHER", "invoice_date": "2026-11-15",
           "supplier_name": "Someone Else", "customer_name": "Globex",
           "subtotal": 999.0, "tax": 0.0, "total": 999.0, "currency": "EUR",
           "line_items": []}
    merged = merge_llm_extraction(dict(RULE), llm)
    # Rule-based values survive; only the missing fields are filled.
    assert merged["invoice_number"] == "INV-1"
    assert merged["supplier_name"] == "Acme"
    assert merged["subtotal"] == 100.0
    assert merged["total"] == 110.0
    assert merged["currency"] == "USD"
    assert merged["invoice_date"] == "2026-11-15"
    assert merged["customer_name"] == "Globex"
    assert merged["extractor"] == "llm-assisted"


def test_merge_with_none_llm_returns_rule_unchanged():
    assert merge_llm_extraction(dict(RULE), None) == RULE


def test_llm_importable_without_openai_installed():
    """llm.py must import even when the `openai` package is absent
    (lazy import inside extract_with_llm)."""
    import sys
    import app.llm as llm_mod
    assert hasattr(llm_mod, "extract_with_llm")
    assert hasattr(llm_mod, "merge_llm_extraction")
    # Simulate openai missing: extract_with_llm must return None, not raise.
    with patch.dict(sys.modules, {"openai": None}):
        assert extract_with_llm("text", "fake-key") is None
