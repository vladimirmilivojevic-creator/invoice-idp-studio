"""Database tables (SQLAlchemy 2.0 typed mappings)."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Float, ForeignKey, Integer, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime, utcnow

JsonDict = dict[str, Any]


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200))
    role: Mapped[str] = mapped_column(String(20))  # "builder" | "reviewer"
    password_hash: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Template(Base):
    """An extraction template for one document type, e.g. "invoice" or "credit_note"."""

    __tablename__ = "templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    doc_type: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    versions: Mapped[list["TemplateVersion"]] = relationship(
        back_populates="template", order_by="TemplateVersion.version"
    )


class TemplateVersion(Base):
    """An immutable, published snapshot: fields with their prompts, model, prompt style and review threshold."""

    __tablename__ = "template_versions"
    __table_args__ = (UniqueConstraint("template_id", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    fields: Mapped[list[JsonDict]] = mapped_column(JSON)  # [{name, type, prompt, required}]
    model: Mapped[str] = mapped_column(String(80))
    prompt_variant: Mapped[str] = mapped_column(String(40))
    review_threshold: Mapped[float] = mapped_column(Float)
    note: Mapped[str] = mapped_column(Text, default="")
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    template: Mapped[Template] = relationship(back_populates="versions")
    published_by: Mapped[User | None] = relationship()


class Document(Base):
    """An incoming document and where it is in the process."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    size_bytes: Mapped[int] = mapped_column(Integer)
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(20))  # "sample" | "upload"
    doc_type: Mapped[str | None] = mapped_column(String(40))
    # "in_review" | "auto_approved" | "approved" | "rejected"
    status: Mapped[str] = mapped_column(String(20), index=True)
    path: Mapped[list[str]] = mapped_column(JSON, default=list)  # BPMN element ids the document passed
    final_fields: Mapped[JsonDict | None] = mapped_column(JSON)  # what was booked (after review, if any)
    dedupe_key: Mapped[str | None] = mapped_column(String(200), index=True)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    extractions: Mapped[list["Extraction"]] = relationship(
        back_populates="document", order_by="Extraction.id", cascade="all, delete-orphan"
    )
    uploaded_by: Mapped[User | None] = relationship()


class Extraction(Base):
    """One model run on one document: values, confidence, rule issues, latency, tokens and cost."""

    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    template_version_id: Mapped[int] = mapped_column(ForeignKey("template_versions.id"))
    model: Mapped[str] = mapped_column(String(80))
    prompt_variant: Mapped[str] = mapped_column(String(40))
    mode: Mapped[str] = mapped_column(String(20))  # "replay" | "live" | "rules"
    fields: Mapped[JsonDict] = mapped_column(JSON)
    field_confidence: Mapped[dict[str, float]] = mapped_column(JSON)
    issues: Mapped[list[JsonDict]] = mapped_column(JSON, default=list)
    confidence: Mapped[float] = mapped_column(Float)
    latency_ms: Mapped[int] = mapped_column(Integer)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    document: Mapped[Document] = relationship(back_populates="extractions")
    template_version: Mapped[TemplateVersion] = relationship()


class ReviewTask(Base):
    """A human task: a person checks a low-confidence extraction, corrects it, then approves or rejects."""

    __tablename__ = "review_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), unique=True)
    extraction_id: Mapped[int] = mapped_column(ForeignKey("extractions.id"))
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # "open" | "completed"
    reasons: Mapped[list[str]] = mapped_column(JSON, default=list)
    decision: Mapped[str | None] = mapped_column(String(20))  # "approved" | "rejected"
    corrected_fields: Mapped[JsonDict | None] = mapped_column(JSON)
    corrections: Mapped[int] = mapped_column(Integer, default=0)
    comment: Mapped[str] = mapped_column(Text, default="")
    completed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    document: Mapped[Document] = relationship()
    extraction: Mapped[Extraction] = relationship()
    completed_by: Mapped[User | None] = relationship()


class TestCase(Base):
    """A labelled document: the expected output for one template (the evaluation set)."""

    __tablename__ = "test_cases"
    __test__ = False  # not a pytest class

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text)
    expected: Mapped[JsonDict] = mapped_column(JSON)
    source: Mapped[str] = mapped_column(String(20))  # "labelled_set" | "review"
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class EvalRun(Base):
    """One evaluation of a model + prompt style against all test cases of a template."""

    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("templates.id"), index=True)
    template_version: Mapped[int] = mapped_column(Integer)
    model: Mapped[str] = mapped_column(String(80))
    prompt_variant: Mapped[str] = mapped_column(String(40))
    review_threshold: Mapped[float] = mapped_column(Float)
    documents: Mapped[int] = mapped_column(Integer)
    skipped: Mapped[int] = mapped_column(Integer, default=0)  # test cases without a recorded response
    field_accuracy: Mapped[float] = mapped_column(Float)
    document_accuracy: Mapped[float] = mapped_column(Float)
    stp_rate: Mapped[float] = mapped_column(Float)  # straight-through: no human needed
    escaped_error_rate: Mapped[float] = mapped_column(Float)  # wrong documents that skipped review
    avg_latency_ms: Mapped[float] = mapped_column(Float)
    p95_latency_ms: Mapped[float] = mapped_column(Float)
    total_cost_usd: Mapped[float] = mapped_column(Float)
    cost_per_1k_docs_usd: Mapped[float] = mapped_column(Float)
    per_field: Mapped[dict[str, float]] = mapped_column(JSON)
    rows: Mapped[list[JsonDict]] = mapped_column(JSON)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    template: Mapped[Template] = relationship()
    created_by: Mapped[User | None] = relationship()
