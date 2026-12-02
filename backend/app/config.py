"""Configuration — reads env vars, with safe defaults for local dev."""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./documents.db")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "./uploads")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
# CORS: comma-separated origins. Default is local dev only; credentials are
# only allowed when origins are explicitly configured (never with "*").
ALLOWED_ORIGINS = [o.strip() for o in
                   os.environ.get("ALLOWED_ORIGINS",
                                  "http://localhost:5173,http://127.0.0.1:5173").split(",")
                   if o.strip()]
ALLOWED_ORIGINS_EXPLICIT = "ALLOWED_ORIGINS" in os.environ
ALLOW_CREDENTIALS = os.environ.get("ALLOW_CREDENTIALS", "").lower() == "true" \
    if ALLOWED_ORIGINS_EXPLICIT else False
# Optional API-key auth: if API_KEY is set, /api/* requires X-API-Key.
# Default off so local dev works without a key.
API_KEY = os.environ.get("API_KEY", "") or None
# Tolerance for money checks: absolute 0.01, or 1% of total, whichever is larger.
MONEY_TOLERANCE_ABS = 0.01
MONEY_TOLERANCE_PCT = 0.01
