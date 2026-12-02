"""Configuration — reads env vars, with safe defaults for local dev."""
import os

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./documents.db")
OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "./uploads")
MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
# Tolerance for money checks: absolute 0.01, or 1% of total, whichever is larger.
MONEY_TOLERANCE_ABS = 0.01
MONEY_TOLERANCE_PCT = 0.01
