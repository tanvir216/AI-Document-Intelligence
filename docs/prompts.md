# AI Prompts

## 1. Invoice extraction prompt (used by `backend/app/llm.py`)

System prompt sent to the LLM (OpenAI chat completions, `response_format`
JSON object, temperature 0):

> You extract structured data from invoice text. Return ONLY a JSON object
> with keys: invoice_number, invoice_date (YYYY-MM-DD), supplier_name,
> customer_name, subtotal, tax, total, currency (ISO code), line_items
> (list of {description, quantity, unit_price, amount}).
> Use null for any field you cannot find or are unsure about.
> Never invent or guess values. Numbers must be plain numbers, not strings.

User message: `Invoice text:\n<extracted text, truncated to 12,000 chars>`

Rules enforced around the LLM call:
- The LLM is used **only** when `OPENAI_API_KEY` is set; otherwise the
  deterministic rule-based extractor runs alone.
- LLM values only fill fields the rule-based extractor left empty; they never
  override a rule-based value.
- If the LLM call fails (network, bad key, bad JSON), the system logs a
  warning and falls back to the rule-based result — the document still
  completes.

## 2. Manual-correction assistance prompt (for a future AI-assisted correction UI)

> You are reviewing a corrected invoice. The original extracted JSON is
> <original> and the user changed <changes>. Check whether the corrected
> values are internally consistent (subtotal + tax = total, line items sum to
> subtotal) and list any remaining inconsistency. Do not change any value
> yourself; only report.
>
> Note: this prompt is documented for a future feature. Today, corrections
> are re-validated by the deterministic validator in
> `backend/app/validation.py`, not by an LLM.

## 3. Prompts used to build this project (development assistance)

An AI coding assistant (Muse) was used to scaffold and write code, tests and
docs from the assignment PDF, under the developer's direction. All generated
code was reviewed, run (tests, evaluation, smoke test) and fixed by the
developer before submission. See `docs/AI_DISCLOSURE.md`.
