"""Database models.

Document 1—1 ExtractionResult, 1—N ValidationError, 1—N ProcessingHistory.
See docs/database-schema.md for the full schema + ER description.
"""
from datetime import datetime
from sqlalchemy import (Column, Integer, String, Float, Text, DateTime,
                        ForeignKey, Boolean, JSON)
from sqlalchemy.orm import relationship

from .database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String(512), nullable=False, index=True)
    stored_path = Column(String(1024), nullable=False)
    content_type = Column(String(128), nullable=True)
    file_size = Column(Integer, nullable=True)
    # UPLOADED | PROCESSING | COMPLETED | FAILED | NEEDS_REVIEW
    status = Column(String(32), default="UPLOADED", index=True)
    file_type = Column(String(16), nullable=True)  # pdf / image / xlsx / csv
    page_count = Column(Integer, nullable=True)
    extracted_text = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    extraction = relationship("ExtractionResult", back_populates="document",
                              uselist=False, cascade="all, delete-orphan")
    validation_errors = relationship("ValidationError", back_populates="document",
                                     cascade="all, delete-orphan")
    history = relationship("ProcessingHistory", back_populates="document",
                           cascade="all, delete-orphan")


class ExtractionResult(Base):
    __tablename__ = "extraction_results"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"),
                         unique=True, nullable=False, index=True)
    invoice_number = Column(String(128), nullable=True, index=True)
    invoice_date = Column(String(32), nullable=True)
    supplier_name = Column(String(256), nullable=True, index=True)
    customer_name = Column(String(256), nullable=True)
    subtotal = Column(Float, nullable=True)
    tax = Column(Float, nullable=True)
    total = Column(Float, nullable=True)
    currency = Column(String(8), nullable=True)
    line_items = Column(JSON, nullable=True)  # list of {description, quantity, unit_price, amount}
    confidence = Column(Float, default=0.0)   # 0..1 overall confidence
    field_confidences = Column(JSON, nullable=True)
    extractor = Column(String(32), default="rule-based")  # rule-based | llm
    needs_review = Column(Boolean, default=False, index=True)
    raw_json = Column(JSON, nullable=True)

    document = relationship("Document", back_populates="extraction")


class ValidationError(Base):
    __tablename__ = "validation_errors"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"),
                         nullable=False, index=True)
    field = Column(String(128), nullable=True)
    rule = Column(String(128), nullable=False)   # e.g. missing_field, total_mismatch
    message = Column(Text, nullable=False)
    severity = Column(String(16), default="error")  # error | warning
    created_at = Column(DateTime, default=datetime.utcnow)

    document = relationship("Document", back_populates="validation_errors")


class ProcessingHistory(Base):
    __tablename__ = "processing_history"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"),
                         nullable=False, index=True)
    event = Column(String(128), nullable=False)  # uploaded / processing_started / completed / failed / corrected / reprocessed
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)

    document = relationship("Document", back_populates="history")
