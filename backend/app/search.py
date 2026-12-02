"""Search: keyword filtering + semantic TF-IDF cosine search.

Semantic search uses scikit-learn TF-IDF over extracted text; if sklearn is
unavailable it falls back to keyword matching (never crashes the endpoint).
"""
import logging

logger = logging.getLogger(__name__)


def keyword_search(documents, q: str):
    q = q.lower()
    return [d for d in documents
            if q in (d.filename or "").lower()
            or q in ((d.extraction.supplier_name or "") if d.extraction else "").lower()
            or q in ((d.extraction.invoice_number or "") if d.extraction else "").lower()
            or q in (d.extracted_text or "").lower()]


def semantic_search(documents, q: str):
    """Rank documents by TF-IDF cosine similarity to q. Returns [(doc, score)]."""
    texts = [d.extracted_text or "" for d in documents]
    if not any(t.strip() for t in texts):
        return []
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        vec = TfidfVectorizer(stop_words="english")
        matrix = vec.fit_transform(texts + [q])
        sims = cosine_similarity(matrix[-1], matrix[:-1])[0]
        ranked = sorted(zip(documents, sims), key=lambda x: x[1], reverse=True)
        return [(d, float(s)) for d, s in ranked if s > 0]
    except Exception as exc:
        logger.warning("Semantic search unavailable, falling back to keyword: %s", exc)
        return [(d, 1.0) for d in keyword_search(documents, q)]
