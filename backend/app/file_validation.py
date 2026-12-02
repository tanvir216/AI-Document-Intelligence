"""File-type validation by magic bytes, not just extension.

A file renamed `malware.exe` -> `invoice.pdf` must be rejected even though
its extension looks fine. Checks the first bytes of the uploaded content:
PDF %PDF, PNG, JPEG, TIFF, XLSX/ZIP (PK), GIF/BMP/WebP, CSV as plain text.
"""
import csv
import io

MAGIC = [
    (b"%PDF", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"II*\x00", "tiff"),
    (b"MM\x00*", "tiff"),
    (b"PK\x03\x04", "zip"),   # XLSX / XLS (zip container) — also .xls via OLE below
    (b"PK\x05\x06", "zip"),
    (b"PK\x07\x08", "zip"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole"),  # legacy .xls (OLE compound file)
    (b"GIF87a", "gif"),
    (b"GIF89a", "gif"),
    (b"BM", "bmp"),
    (b"RIFF", "webp"),  # RIFF....WEBP checked below
]

EXT_TO_KINDS = {
    ".pdf": {"pdf"},
    ".png": {"png"},
    ".jpg": {"jpeg"}, ".jpeg": {"jpeg"},
    ".tif": {"tiff"}, ".tiff": {"tiff"},
    ".xlsx": {"zip"},
    ".xls": {"zip", "ole"},
    ".csv": {"csv"},
    ".bmp": {"bmp"},
    ".webp": {"webp"},
    ".gif": {"gif"},
}


def sniff_kind(data: bytes) -> str:
    """Return the detected kind ('pdf', 'png', 'zip', 'csv', ...) or 'unknown'."""
    head = data[:16]
    for magic, kind in MAGIC:
        if head.startswith(magic):
            if kind == "webp" and data[8:12] != b"WEBP":
                continue
            return kind
    # CSV: plain text that parses as rows of comma-separated values.
    try:
        sample = data[:8192].decode("utf-8-sig")
    except UnicodeDecodeError:
        return "unknown"
    if sample.strip() and all(ord(c) < 128 or c in "\n\r\t" for c in sample[:512]) \
            and ("," in sample or "\n" in sample):
        try:
            rows = list(csv.reader(io.StringIO(sample)))
            if rows and any(len(r) >= 2 for r in rows):
                return "csv"
        except csv.Error:
            pass
    return "unknown"


def validate_file_content(filename: str, data: bytes) -> str:
    """Raise ValueError if magic bytes don't match the extension.

    Returns the detected kind on success.
    """
    import os
    ext = os.path.splitext(filename or "")[1].lower()
    expected = EXT_TO_KINDS.get(ext)
    if expected is None:
        raise ValueError(f"Unsupported file type: {filename} ({ext or 'none'})")
    if not data:
        raise ValueError(f"Empty file: {filename}")
    kind = sniff_kind(data)
    if kind not in expected:
        raise ValueError(
            f"File content does not match its extension: {filename} claims "
            f"'{ext}' but its bytes look like '{kind}'")
    return kind
