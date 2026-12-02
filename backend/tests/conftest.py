"""Shared test fixtures: isolated temp SQLite DB, TestClient, sample invoice text."""
import os
import sys
import tempfile

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.rate_limit import reset_limits


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    reset_limits()
    yield
    reset_limits()

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
import app.pipeline as pipeline  # noqa: E402

SAMPLE_TEXT = """INVOICE
Invoice Number: INV-2026-001
Invoice Date: 2026-11-15
Supplier: Acme Supplies Ltd
Customer: Globex Corp
Description | Qty | Unit Price | Amount
Widget A | 2 | 100.00 | 200.00
Widget B | 3 | 50.00 | 150.00
Subtotal: $350.00
Tax: $35.00
Total: $385.00
"""


@pytest.fixture()
def db_session(tmp_path):
    db_file = tmp_path / "test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine)
    # Pipeline background tasks must use the same test DB.
    pipeline.SessionLocal = TestingSession
    session = TestingSession()
    try:
        yield session
    finally:
        session.close()
        pipeline.SessionLocal = sessionmaker(bind=create_engine("sqlite:///./documents.db"))


@pytest.fixture()
def client(db_session, tmp_path):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    app.dependency_overrides[get_db] = override_get_db
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
