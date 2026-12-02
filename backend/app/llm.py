"""Optional LLM extraction path (OpenAI chat completions).

Used ONLY when OPENAI_API_KEY is set; otherwise the rule-based extractor is
used. The prompt lives in docs/prompts.md. The LLM result is parsed as JSON
and merged with the rule-based result — LLM values never override a
high-confidence rule-based value, and missing/uncertain fields stay null.
"""
import json
import logging

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You extract structured data from invoice text. Return ONLY a JSON object "
    "with keys: invoice_number, invoice_date (YYYY-MM-DD), supplier_name, "
    "customer_name, subtotal, tax, total, currency (ISO code), line_items "
    "(list of {description, quantity, unit_price, amount}). "
    "Use null for any field you cannot find or are unsure about. "
    "Never invent or guess values. Numbers must be plain numbers, not strings."
)


def merge_llm_extraction(rule_ext: dict, llm_ext: dict | None) -> dict:
    """Merge LLM output into a rule-based extraction.

    The LLM fills ONLY fields the rule-based extractor missed (None/""/[]).
    It never overrides a rule-based value. Returns the merged dict (a copy
    of rule_ext) with extractor="llm-assisted" when anything was filled.
    A None/empty llm_ext leaves rule_ext unchanged.
    """
    if not llm_ext:
        return rule_ext
    merged = dict(rule_ext)
    filled = False
    for k, v in llm_ext.items():
        if k in ("extractor", "confidence", "field_confidences"):
            continue
        if merged.get(k) in (None, "", []) and v not in (None, "", []):
            merged[k] = v
            filled = True
    if filled:
        merged["extractor"] = "llm-assisted"
    return merged


def extract_with_llm(text: str, api_key: str, model: str = "gpt-4o-mini") -> dict | None:
    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)
        resp = client.chat.completions.create(
            model=model, temperature=0,
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": f"Invoice text:\n{text[:12000]}"}],
            response_format={"type": "json_object"},
        )
        data = json.loads(resp.choices[0].message.content)
    except Exception as exc:
        logger.warning("LLM extraction failed, falling back to rule-based: %s", exc)
        return None
    out = {k: data.get(k) for k in
           ("invoice_number", "invoice_date", "supplier_name", "customer_name",
            "subtotal", "tax", "total", "currency")}
    out["line_items"] = data.get("line_items") or []
    out["extractor"] = "llm"
    out["confidence"] = 0.8 if any(v is not None for v in out.values()) else 0.0
    out["field_confidences"] = {k: (0.8 if v is not None else 0.0)
                                for k, v in out.items() if k != "line_items"}
    return out
