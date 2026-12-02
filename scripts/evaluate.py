"""Evaluate the real extractor/validator on data/evaluation/ground_truth.json.

Writes REAL measured metrics to docs/EVALUATION_REPORT.md and
results/evaluation_results.json. Per-field accuracy: exact match for strings,
|diff| <= 0.01 for numbers, line_items compared by count + amounts.
Overall accuracy = mean of per-field accuracies over all documents.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from app.extraction import extract_invoice  # noqa: E402
from app.processing import extract_text  # noqa: E402
from app.validation import validate_extraction  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVAL = os.path.join(ROOT, "data", "evaluation")
FIELDS = ["invoice_number", "invoice_date", "supplier_name", "customer_name",
          "subtotal", "tax", "total", "currency"]


def field_match(field, pred, true):
    if pred is None or true is None:
        return pred == true
    if field in ("subtotal", "tax", "total"):
        try:
            return abs(float(pred) - float(true)) <= 0.01
        except (TypeError, ValueError):
            return False
    return str(pred).strip() == str(true).strip()


def main():
    with open(os.path.join(EVAL, "ground_truth.json")) as f:
        truth = json.load(f)
    per_field = {f: {"correct": 0, "total": 0} for f in FIELDS + ["line_items"]}
    per_category = {}
    times, successes, failures, needs_review = [], 0, 0, 0
    details = []
    for item in truth:
        path = os.path.join(EVAL, item["file"])
        category = item.get("category", "unknown")
        cat = per_category.setdefault(category, {"total": 0, "success": 0,
                                                 "failure": 0, "needs_review": 0})
        cat["total"] += 1
        t0 = time.time()
        try:
            text, _ = extract_text(path, item["file"])
            ext = extract_invoice(text)
            errs = validate_extraction(ext)
            elapsed = time.time() - t0
            times.append(elapsed)
            successes += 1
            cat["success"] += 1
            if errs:
                needs_review += 1
                cat["needs_review"] += 1
                status = "needs_review"
            else:
                status = "success"
        except Exception as exc:
            # A corrupt/unreadable file is a counted failure, never a crash.
            times.append(time.time() - t0)
            failures += 1
            cat["failure"] += 1
            details.append({"file": item["file"], "category": category,
                            "status": "failure", "error": str(exc), "fields": {}})
            continue
        row = {}
        for fld in FIELDS:
            ok = field_match(fld, ext.get(fld), item.get(fld))
            per_field[fld]["correct"] += int(ok)
            per_field[fld]["total"] += 1
            row[fld] = ok
        li_ok = (len(ext.get("line_items") or []) == len(item["line_items"]) and
                 all(abs((a.get("amount") or 0) - (b.get("amount") or 0)) <= 0.01
                     for a, b in zip(ext.get("line_items") or [], item["line_items"])))
        per_field["line_items"]["correct"] += int(li_ok)
        per_field["line_items"]["total"] += 1
        row["line_items"] = li_ok
        details.append({"file": item["file"], "category": category,
                        "status": status, "fields": row,
                        "validation_errors": len(errs), "time_s": round(elapsed, 3)})

    total = len(truth)
    field_acc = {f: round(v["correct"] / v["total"], 4) if v["total"] else 0.0
                 for f, v in per_field.items()}
    overall = round(sum(field_acc.values()) / len(field_acc), 4) if field_acc else 0.0
    avg_time = round(sum(times) / len(times), 3) if times else 0.0
    results = {
        "documents": total, "successes": successes, "failures": failures,
        "success_rate": round(successes / total, 4) if total else 0,
        "failure_rate": round(failures / total, 4) if total else 0,
        "needs_review": needs_review,
        "per_category": per_category,
        "field_accuracy": field_acc, "overall_accuracy": overall,
        "avg_processing_time_s": avg_time,
        "total_processing_time_s": round(sum(times), 3),
        "details": details,
    }
    os.makedirs(os.path.join(ROOT, "results"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "evaluation_results.json"), "w") as f:
        json.dump(results, f, indent=2)

    composition = ", ".join(f"{c}: {v['total']}" for c, v in per_category.items())
    lines = ["# Evaluation Report\n",
             "Measured by running `scripts/evaluate.py` (real extractor + validator) "
             "over the labeled synthetic dataset in `data/evaluation/` "
             f"({total} invoices — {composition}).\n",
             "## Summary\n",
             f"- Documents evaluated: **{total}**",
             f"- Successes: **{successes}** ({results['success_rate']*100:.1f}%)",
             f"- Failures: **{failures}** ({results['failure_rate']*100:.1f}%)",
             f"- Documents flagged needs_review: **{needs_review}**",
             f"- Overall field accuracy: **{overall*100:.1f}%**",
             f"- Average processing time per document: **{avg_time} s**",
             f"- Total processing time: **{results['total_processing_time_s']} s**",
             "\n## Per-category breakdown\n",
             "| Category | Total | Success | Failure | Needs review |",
             "|---|---|---|---|---|"]
    for cat, v in per_category.items():
        lines.append(f"| {cat} | {v['total']} | {v['success']} | {v['failure']} | {v['needs_review']} |")
    lines += ["\n## Field accuracy\n",
              "| Field | Accuracy |",
              "|---|---|---|"]
    for fld, acc in field_acc.items():
        lines.append(f"| {fld} | {acc*100:.1f}% |")
    lines += ["\n## Per-document detail\n",
              "| File | Category | Status | Validation errors | Time (s) |",
              "|---|---|---|---|---|"]
    for d in details:
        lines.append(f"| {d['file']} | {d.get('category', '')} | {d.get('status', '')} | {d.get('validation_errors', 'failed')} | {d.get('time_s', '')} |")
    lines += ["\n## Notes\n",
              "- Accuracy is exact match for text fields and ±0.01 for money fields; "
              "line_items accuracy requires the same count and amounts.",
              "- PNG invoices go through OCR (pytesseract); if the `tesseract` binary is "
              "missing on the evaluation machine, PNG accuracy/success will be lower — "
              "that is a real, measured limitation, not a data error.",
              "- The dataset is synthetic and deterministic (seed 42); real-world "
              "invoices with varied layouts will score lower. Hard categories "
              "(scanned PDF, blurry image, corrupt file, different layout) are "
              "deliberately included so the headline numbers are not flattered by "
              "easy digital PDFs: the corrupt file is expected to fail, and the "
              "different-layout invoice only passes if the extractor handles "
              "unseen labels such as 'Bill No' and 'Amount Due'."]
    with open(os.path.join(ROOT, "docs", "EVALUATION_REPORT.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(json.dumps({k: v for k, v in results.items() if k != "details"}, indent=2))


if __name__ == "__main__":
    main()
