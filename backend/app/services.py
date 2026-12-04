"""The document process, shared by the API, the seed script and the tests.

upload -> classify -> extract (LLM) -> validate (rules) -> confident? -> book  |  human review task
"""

import hashlib
import json
from collections import Counter
from datetime import timedelta
from io import BytesIO
from typing import Any

from pypdf import PdfReader
from pypdf.errors import PyPdfError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import domain, llm
from app.config import settings
from app.db import utcnow
from app.extraction import PROMPT_VARIANTS, parse_output
from app.models import Document, Extraction, ReviewTask, Template, TemplateVersion, TestCase, User
from app.schemas import PublishVersionIn

NO_PROMPT = "none"  # the rules baseline has no prompt


class ProcessError(ValueError):
    """A request that cannot be done (bad file, wrong state). Routers turn it into HTTP 400/409."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def load_labels() -> dict[str, dict[str, Any]]:
    """The labelled sample set: file name -> document type and expected output."""
    return json.loads((settings.samples_dir / "labels.json").read_text(encoding="utf-8"))


def read_pdf(content: bytes) -> tuple[str, int]:
    """Text layer and page count. A scanned PDF has no text layer and returns ""."""
    if len(content) > settings.max_upload_bytes:
        raise ProcessError("The file is larger than 4 MB")
    if not content.startswith(b"%PDF"):
        raise ProcessError("Only PDF files are supported")
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise ProcessError("Password-protected PDFs are not supported")
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip(), len(reader.pages)
    except PyPdfError as exc:
        raise ProcessError("The file is not a readable PDF") from exc


def check_model(model: str, prompt_variant: str) -> str:
    """Validate a model + prompt choice and return the prompt variant to store."""
    if model not in llm.MODELS:
        raise ProcessError(f"Unknown model: {model}")
    if model == llm.BASELINE:
        return NO_PROMPT
    if prompt_variant == NO_PROMPT:  # switching from the baseline to an LLM: use the full prompt
        return "v2-field-prompts"
    if prompt_variant not in PROMPT_VARIANTS:
        raise ProcessError(f"Unknown prompt variant: {prompt_variant}")
    return prompt_variant


async def latest_version(db: AsyncSession, doc_type: str) -> TemplateVersion:
    version = await db.scalar(
        select(TemplateVersion)
        .join(Template)
        .where(Template.doc_type == doc_type)
        .order_by(TemplateVersion.version.desc())
        .limit(1)
    )
    if version is None:
        raise ProcessError(f"No published template for document type {doc_type!r}")
    return version


async def live_calls_left(db: AsyncSession) -> bool:
    """A daily budget for live model calls, so a public demo cannot drain a free-tier key."""
    since = utcnow() - timedelta(days=1)
    used = await db.scalar(
        select(func.count()).select_from(Extraction).where(Extraction.mode == "live", Extraction.created_at >= since)
    )
    return (used or 0) < settings.live_daily_limit


async def find_duplicate(db: AsyncSession, document: Document, key: str | None) -> Document | None:
    if key is None:
        return None
    return await db.scalar(
        select(Document)
        .where(Document.dedupe_key == key, Document.id != document.id, Document.status != "rejected")
        .order_by(Document.id)
        .limit(1)
    )


async def run_extraction(
    db: AsyncSession,
    document: Document,
    version: TemplateVersion,
    model: str,
    prompt_variant: str,
    pdf: bytes | None = None,
    allow_live: bool = True,
) -> Extraction:
    """Ask the model, clean the answer, check it with the rules and score the confidence."""
    response = await llm.extract(
        model=model,
        prompt_variant=prompt_variant,
        fields=version.fields,
        text=document.text,
        sha256=document.sha256,
        pdf=pdf,
        allow_live=allow_live and await live_calls_left(db),
    )
    assert response is not None  # fallback=True always answers
    values, model_confidence = parse_output(response.output, version.fields)
    issues = domain.check_fields(values, version.fields)

    duplicate = await find_duplicate(db, document, domain.dedupe_key(document.doc_type, values))
    if duplicate is not None:
        number_field = domain.DEDUPE_FIELDS[document.doc_type or ""][1]
        message = f"same supplier and number as document #{duplicate.id} ({duplicate.filename})"
        issues.append(domain.Issue(number_field, "duplicate", message))

    confidence = domain.field_confidence(model_confidence, values, version.fields, issues)
    extraction = Extraction(
        document_id=document.id,
        template_version_id=version.id,
        model=response.model,
        prompt_variant=NO_PROMPT if response.model == llm.BASELINE else prompt_variant,
        mode=response.mode,
        fields=values,
        field_confidence=confidence,
        issues=[issue.as_dict() for issue in issues],
        confidence=domain.document_confidence(confidence, version.fields),
        latency_ms=response.latency_ms,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        cost_usd=response.cost_usd,
        note=response.note,
    )
    db.add(extraction)
    await db.flush()
    return extraction


async def create_document(
    db: AsyncSession,
    *,
    filename: str,
    content: bytes,
    source: str,
    user: User | None,
    model: str | None = None,
    prompt_variant: str | None = None,
    allow_live: bool = True,
) -> Document:
    """Store an incoming PDF and run it through the whole process."""
    text, pages = read_pdf(content)
    document = Document(
        filename=filename[:255],
        sha256=hashlib.sha256(content).hexdigest(),
        content=content,
        size_bytes=len(content),
        page_count=pages,
        text=text,
        source=source,
        status="processing",
        path=[domain.START],
        uploaded_by_id=user.id if user else None,
    )
    db.add(document)
    await db.flush()

    document.doc_type = domain.classify_text(text)
    version = await latest_version(db, document.doc_type)
    if model:
        prompt_variant = check_model(model, prompt_variant or version.prompt_variant)
    extraction = await run_extraction(
        db,
        document,
        version,
        model or version.model,
        prompt_variant or version.prompt_variant,
        pdf=None if text else content,
        allow_live=allow_live,
    )

    issues = [domain.Issue(**issue) for issue in extraction.issues]
    reasons = domain.needs_review(extraction.confidence, version.review_threshold, issues)
    document.dedupe_key = domain.dedupe_key(document.doc_type, extraction.fields)
    if reasons:
        document.status = "in_review"
        document.path = list(domain.PATH_TO_REVIEW)
        db.add(ReviewTask(document_id=document.id, extraction_id=extraction.id, reasons=reasons))
    else:
        document.status = "auto_approved"
        document.path = list(domain.PATH_STRAIGHT_THROUGH)
        document.final_fields = extraction.fields
        document.completed_at = utcnow()
    await db.commit()
    return document


async def rerun_extraction(db: AsyncSession, document: Document, model: str, prompt_variant: str) -> Extraction:
    """Try another model or prompt on the same document. Only for comparison: the routing does not change."""
    prompt_variant = check_model(model, prompt_variant)
    if document.doc_type is None:
        raise ProcessError("The document has not been classified")
    version = await latest_version(db, document.doc_type)
    pdf = None
    if not document.text:
        pdf = await db.scalar(select(Document.content).where(Document.id == document.id))
    extraction = await run_extraction(db, document, version, model, prompt_variant, pdf=pdf)
    await db.commit()
    return extraction


async def complete_review(
    db: AsyncSession, task: ReviewTask, user: User, decision: str, fields: dict[str, Any], comment: str = ""
) -> ReviewTask:
    """A person approves (with corrections) or rejects. Approved documents continue to the ERP booking."""
    if task.status != "open":
        raise ProcessError("This task is already completed", 409)
    extraction = await db.get(Extraction, task.extraction_id)
    document = await db.get(Document, task.document_id)
    assert extraction is not None and document is not None
    version = await db.get(TemplateVersion, extraction.template_version_id)
    assert version is not None

    types = {f["name"]: f["type"] for f in version.fields}
    unknown = sorted(set(fields) - set(types))
    if unknown:
        raise ProcessError(f"Unknown fields: {', '.join(unknown)}")
    corrected = {
        name: domain.normalize_value(kind, fields[name] if name in fields else extraction.fields.get(name))
        for name, kind in types.items()
    }
    task.corrections = sum(
        not domain.values_match(kind, extraction.fields.get(name), corrected[name]) for name, kind in types.items()
    )

    now = utcnow()
    if decision == "approved":
        document.status = "approved"
        document.final_fields = corrected
        document.dedupe_key = domain.dedupe_key(document.doc_type, corrected)
        document.path = document.path + domain.PATH_AFTER_APPROVAL
    else:
        document.status = "rejected"
        document.path = document.path + domain.PATH_AFTER_REJECTION
    document.completed_at = now

    task.status = "completed"
    task.decision = decision
    task.corrected_fields = corrected
    task.comment = comment
    task.completed_by_id = user.id
    task.completed_at = now
    await db.commit()
    return task


async def save_test_case(db: AsyncSession, document: Document) -> TestCase:
    """Turn a booked document into labelled data for the evaluation bench (like "Save as test case")."""
    if document.status not in ("approved", "auto_approved") or not document.final_fields:
        raise ProcessError("Only booked documents can become test cases", 409)
    template = await db.scalar(select(Template).where(Template.doc_type == document.doc_type))
    assert template is not None
    exists = await db.scalar(
        select(TestCase.id).where(TestCase.template_id == template.id, TestCase.sha256 == document.sha256)
    )
    if exists:
        raise ProcessError("This document is already a test case", 409)
    case = TestCase(
        template_id=template.id,
        filename=document.filename,
        sha256=document.sha256,
        text=document.text,
        expected=document.final_fields,
        source="review",
        document_id=document.id,
    )
    db.add(case)
    await db.commit()
    return case


async def publish_version(
    db: AsyncSession, template: Template, data: PublishVersionIn, user: User | None
) -> TemplateVersion:
    """Templates are versioned like Camunda IDP templates: publishing never changes an old version."""
    prompt_variant = check_model(data.model, data.prompt_variant)
    current = await db.scalar(
        select(func.max(TemplateVersion.version)).where(TemplateVersion.template_id == template.id)
    )
    version = TemplateVersion(
        template_id=template.id,
        version=(current or 0) + 1,
        fields=[f.model_dump() for f in data.fields],
        model=data.model,
        prompt_variant=prompt_variant,
        review_threshold=data.review_threshold,
        note=data.note,
        published_by_id=user.id if user else None,
    )
    db.add(version)
    await db.commit()
    return version


async def process_stats(db: AsyncSession) -> dict[str, Any]:
    """Dashboard numbers and how many documents passed each BPMN element."""
    rows = (await db.execute(select(Document.status, Document.path))).all()
    by_status = Counter(status for status, _ in rows)
    elements = Counter(element for _, path in rows for element in path)

    first_extraction = select(func.min(Extraction.id)).group_by(Extraction.document_id)
    avg_confidence = await db.scalar(select(func.avg(Extraction.confidence)).where(Extraction.id.in_(first_extraction)))
    total_cost = await db.scalar(select(func.sum(Extraction.cost_usd)))
    open_tasks = await db.scalar(select(func.count()).select_from(ReviewTask).where(ReviewTask.status == "open"))
    avg_corrections = await db.scalar(select(func.avg(ReviewTask.corrections)).where(ReviewTask.status == "completed"))
    return {
        "documents": len(rows),
        "by_status": dict(by_status),
        "stp_rate": round(by_status["auto_approved"] / len(rows), 3) if rows else 0.0,
        "open_tasks": open_tasks or 0,
        "avg_confidence": round(avg_confidence or 0.0, 3),
        "total_cost_usd": round(total_cost or 0.0, 6),
        "avg_corrections": round(float(avg_corrections or 0.0), 2),
        "element_counts": dict(elements),
    }
