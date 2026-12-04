"""Request and response bodies (Pydantic v2)."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(ORM):
    id: int
    email: str
    full_name: str
    role: str


# ------------------------------------------------------------------ templates


class FieldDef(BaseModel):
    # FEEL-friendly names (no spaces), so a BPMN process can read idpResult.extractedFields.invoiceNumber
    name: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,39}$")
    type: Literal["string", "date", "number", "currency", "iban", "vatId"]
    prompt: str = Field(min_length=3, max_length=500)
    required: bool = False


class TemplateVersionOut(ORM):
    id: int
    version: int
    fields: list[FieldDef]
    model: str
    prompt_variant: str
    review_threshold: float
    note: str
    published_by: str | None
    published_at: datetime


class TemplateOut(BaseModel):
    id: int
    doc_type: str
    name: str
    description: str
    latest: TemplateVersionOut
    versions: int
    test_cases: int


class TemplateDetail(TemplateOut):
    history: list[TemplateVersionOut]
    json_schema: dict[str, Any]


class PublishVersionIn(BaseModel):
    fields: list[FieldDef] = Field(min_length=1, max_length=30)
    model: str
    prompt_variant: str
    review_threshold: float = Field(ge=0, le=1)
    note: str = Field(default="", max_length=500)

    @field_validator("fields")
    @classmethod
    def unique_names(cls, fields: list[FieldDef]) -> list[FieldDef]:
        names = [f.name for f in fields]
        if len(names) != len(set(names)):
            raise ValueError("field names must be unique")
        return fields


# ------------------------------------------------------------------ documents and extractions


class ExtractionOut(ORM):
    id: int
    model: str
    prompt_variant: str
    mode: str
    template_version: int
    fields: dict[str, Any]
    field_confidence: dict[str, float]
    issues: list[dict[str, str]]
    confidence: float
    latency_ms: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    note: str
    created_at: datetime


class DocumentOut(BaseModel):
    id: int
    filename: str
    doc_type: str | None
    status: str
    source: str
    confidence: float | None
    model: str | None
    review_task_id: int | None
    created_at: datetime
    completed_at: datetime | None


class ReviewTaskOut(BaseModel):
    id: int
    document_id: int
    filename: str
    doc_type: str | None
    status: str
    reasons: list[str]
    confidence: float
    decision: str | None
    corrected_fields: dict[str, Any] | None
    corrections: int
    comment: str
    completed_by: str | None
    created_at: datetime
    completed_at: datetime | None


class DocumentDetail(DocumentOut):
    size_bytes: int
    page_count: int
    text: str
    path: list[str]
    final_fields: dict[str, Any] | None
    fields: list[FieldDef]
    extractions: list[ExtractionOut]
    review_task: ReviewTaskOut | None
    expected: dict[str, Any] | None  # the test case, if this document is in the labelled set
    uploaded_by: str | None


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int


class RerunIn(BaseModel):
    model: str
    prompt_variant: str


class ReviewCompleteIn(BaseModel):
    decision: Literal["approved", "rejected"]
    fields: dict[str, Any] = Field(default_factory=dict)
    comment: str = Field(default="", max_length=1000)


class SampleOut(BaseModel):
    filename: str
    doc_type: str
    processed: bool


# ------------------------------------------------------------------ models and evaluation


class ModelOut(BaseModel):
    id: str
    label: str
    provider: str
    input_usd_per_m: float
    output_usd_per_m: float
    live: bool
    recorded_prompts: list[str]


class EvalRunIn(BaseModel):
    template_id: int
    model: str
    prompt_variant: str


class EvalRunOut(ORM):
    id: int
    template_id: int
    template_version: int
    model: str
    prompt_variant: str
    review_threshold: float
    documents: int
    skipped: int
    field_accuracy: float
    document_accuracy: float
    stp_rate: float
    escaped_error_rate: float
    avg_latency_ms: float
    p95_latency_ms: float
    total_cost_usd: float
    cost_per_1k_docs_usd: float
    created_at: datetime


class EvalRunDetail(EvalRunOut):
    per_field: dict[str, float]
    rows: list[dict[str, Any]]


class StatsOut(BaseModel):
    documents: int
    by_status: dict[str, int]
    stp_rate: float
    open_tasks: int
    avg_confidence: float
    total_cost_usd: float
    avg_corrections: float
    element_counts: dict[str, int]
