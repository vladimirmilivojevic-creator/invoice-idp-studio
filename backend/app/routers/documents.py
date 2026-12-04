"""Documents: upload, sample inbox, details, the PDF itself, re-extraction, test cases and dashboard stats."""

from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.orm import defer, selectinload

from app import services
from app.config import settings
from app.deps import DB, Builder, CurrentUser, Reviewer
from app.models import Document, Extraction, ReviewTask, TestCase
from app.schemas import (
    DocumentDetail,
    DocumentOut,
    DocumentPage,
    ExtractionOut,
    RerunIn,
    ReviewTaskOut,
    SampleOut,
    StatsOut,
)

router = APIRouter(prefix="/api", tags=["documents"])


def extraction_out(extraction: Extraction) -> ExtractionOut:
    return ExtractionOut(
        id=extraction.id,
        model=extraction.model,
        prompt_variant=extraction.prompt_variant,
        mode=extraction.mode,
        template_version=extraction.template_version.version,
        fields=extraction.fields,
        field_confidence=extraction.field_confidence,
        issues=extraction.issues,
        confidence=extraction.confidence,
        latency_ms=extraction.latency_ms,
        input_tokens=extraction.input_tokens,
        output_tokens=extraction.output_tokens,
        cost_usd=extraction.cost_usd,
        note=extraction.note,
        created_at=extraction.created_at,
    )


def task_out(task: ReviewTask, document: Document, extraction: Extraction) -> ReviewTaskOut:
    return ReviewTaskOut(
        id=task.id,
        document_id=document.id,
        filename=document.filename,
        doc_type=document.doc_type,
        status=task.status,
        reasons=task.reasons,
        confidence=extraction.confidence,
        decision=task.decision,
        corrected_fields=task.corrected_fields,
        corrections=task.corrections,
        comment=task.comment,
        completed_by=task.completed_by.full_name if task.completed_by else None,
        created_at=task.created_at,
        completed_at=task.completed_at,
    )


def document_out(document: Document, task: ReviewTask | None) -> DocumentOut:
    routing = document.extractions[0] if document.extractions else None  # the extraction that decided the route
    return DocumentOut(
        id=document.id,
        filename=document.filename,
        doc_type=document.doc_type,
        status=document.status,
        source=document.source,
        confidence=routing.confidence if routing else None,
        model=routing.model if routing else None,
        review_task_id=task.id if task else None,
        created_at=document.created_at,
        completed_at=document.completed_at,
    )


async def document_detail(db: DB, document_id: int) -> DocumentDetail:
    document = await db.scalar(
        select(Document)
        .options(
            selectinload(Document.extractions).selectinload(Extraction.template_version),
            selectinload(Document.uploaded_by),
        )
        .where(Document.id == document_id)
        .execution_options(populate_existing=True)
    )
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    task = await db.scalar(
        select(ReviewTask).options(selectinload(ReviewTask.completed_by)).where(ReviewTask.document_id == document.id)
    )
    expected = await db.scalar(select(TestCase.expected).where(TestCase.sha256 == document.sha256).limit(1))
    routing = document.extractions[0] if document.extractions else None
    return DocumentDetail(
        **document_out(document, task).model_dump(),
        size_bytes=document.size_bytes,
        page_count=document.page_count,
        text=document.text,
        path=document.path,
        final_fields=document.final_fields,
        fields=routing.template_version.fields if routing else [],
        extractions=[extraction_out(e) for e in document.extractions],
        review_task=task_out(task, document, routing) if task and routing else None,
        expected=expected,
        uploaded_by=document.uploaded_by.full_name if document.uploaded_by else None,
    )


@router.get("/documents", response_model=DocumentPage)
async def list_documents(
    db: DB,
    user: CurrentUser,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    doc_type: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentPage:
    filters = []
    if status_filter:
        filters.append(Document.status == status_filter)
    if doc_type:
        filters.append(Document.doc_type == doc_type)
    total = await db.scalar(select(func.count()).select_from(Document).where(*filters))
    documents = (
        await db.scalars(
            select(Document)
            .options(selectinload(Document.extractions), defer(Document.text))
            .where(*filters)
            .order_by(Document.created_at.desc(), Document.id.desc())
            .limit(limit)
            .offset(offset)
        )
    ).all()
    tasks = {
        task.document_id: task
        for task in await db.scalars(select(ReviewTask).where(ReviewTask.document_id.in_([d.id for d in documents])))
    }
    return DocumentPage(items=[document_out(d, tasks.get(d.id)) for d in documents], total=total or 0)


@router.post("/documents", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
async def upload_document(
    db: DB,
    user: Reviewer,
    file: Annotated[UploadFile, File(description="A PDF, at most 4 MB")],
    model: Annotated[str | None, Form()] = None,
    prompt_variant: Annotated[str | None, Form()] = None,
) -> DocumentDetail:
    content = await file.read(settings.max_upload_bytes + 1)
    document = await services.create_document(
        db,
        filename=file.filename or "upload.pdf",
        content=content,
        source="upload",
        user=user,
        model=model,
        prompt_variant=prompt_variant,
    )
    return await document_detail(db, document.id)


@router.get("/samples", response_model=list[SampleOut])
async def list_samples(db: DB, user: CurrentUser) -> list[SampleOut]:
    processed = set(await db.scalars(select(Document.filename).where(Document.source == "sample")))
    return [
        SampleOut(filename=name, doc_type=label["docType"], processed=name in processed)
        for name, label in services.load_labels().items()
    ]


@router.post("/samples/{filename}/process", response_model=DocumentDetail, status_code=status.HTTP_201_CREATED)
async def process_sample(filename: str, db: DB, user: Reviewer) -> DocumentDetail:
    """Send one of the sample invoices through the process, as if it had just arrived by email."""
    if filename not in services.load_labels():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown sample")
    content = (settings.samples_dir / filename).read_bytes()
    document = await services.create_document(db, filename=filename, content=content, source="sample", user=user)
    return await document_detail(db, document.id)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
async def get_document(document_id: int, db: DB, user: CurrentUser) -> DocumentDetail:
    return await document_detail(db, document_id)


@router.get("/documents/{document_id}/file", response_class=Response)
async def get_document_file(document_id: int, db: DB, user: CurrentUser) -> Response:
    row = (await db.execute(select(Document.content, Document.filename).where(Document.id == document_id))).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    safe_name = "".join(ch for ch in row.filename if ch.isalnum() or ch in "-_.") or "document.pdf"
    return Response(
        row.content, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{safe_name}"'}
    )


@router.post("/documents/{document_id}/extractions", response_model=ExtractionOut, status_code=201)
async def rerun_document(document_id: int, body: RerunIn, db: DB, user: Builder) -> ExtractionOut:
    """Compare: run another model or prompt on this document. The process route does not change."""
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    extraction = await services.rerun_extraction(db, document, body.model, body.prompt_variant)
    await db.refresh(extraction, ["template_version"])
    return extraction_out(extraction)


@router.post("/documents/{document_id}/test-case", status_code=201)
async def save_as_test_case(document_id: int, db: DB, user: Builder) -> dict[str, int]:
    """Use the booked (human-checked) values as the expected output in the evaluation set."""
    document = await db.get(Document, document_id)
    if document is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    case = await services.save_test_case(db, document)
    return {"test_case_id": case.id}


@router.get("/stats", response_model=StatsOut)
async def stats(db: DB, user: CurrentUser) -> dict:
    return await services.process_stats(db)
