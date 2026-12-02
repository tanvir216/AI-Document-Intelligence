"""Pydantic schemas for API requests / responses."""
from typing import Any, Optional
from pydantic import BaseModel


class LineItem(BaseModel):
    description: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    amount: Optional[float] = None


class ExtractionOut(BaseModel):
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    supplier_name: Optional[str] = None
    customer_name: Optional[str] = None
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    currency: Optional[str] = None
    line_items: list[LineItem] = []
    confidence: float = 0.0
    field_confidences: dict = {}
    extractor: str = "rule-based"
    needs_review: bool = False


class ValidationErrorOut(BaseModel):
    field: Optional[str] = None
    rule: str
    message: str
    severity: str = "error"


class DocumentOut(BaseModel):
    id: int
    filename: str
    content_type: Optional[str] = None
    file_size: Optional[int] = None
    status: str
    file_type: Optional[str] = None
    page_count: Optional[int] = None
    created_at: Any = None
    extraction: Optional[ExtractionOut] = None
    validation_errors: list[ValidationErrorOut] = []
    extracted_text: Optional[str] = None


class CorrectionIn(BaseModel):
    """Manual correction — any field may be supplied; omitted fields are unchanged."""
    invoice_number: Optional[str] = None
    invoice_date: Optional[str] = None
    supplier_name: Optional[str] = None
    customer_name: Optional[str] = None
    subtotal: Optional[float] = None
    tax: Optional[float] = None
    total: Optional[float] = None
    currency: Optional[str] = None
    line_items: Optional[list[LineItem]] = None
