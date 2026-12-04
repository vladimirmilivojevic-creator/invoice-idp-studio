"""Extraction templates (versioned), the available models and the prompt variants."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app import llm, services
from app.deps import DB, Builder, CurrentUser
from app.extraction import PROMPT_VARIANTS, json_schema
from app.models import Template, TemplateVersion, TestCase
from app.schemas import ModelOut, PublishVersionIn, TemplateDetail, TemplateOut, TemplateVersionOut

router = APIRouter(prefix="/api", tags=["templates"])


def version_out(version: TemplateVersion) -> TemplateVersionOut:
    return TemplateVersionOut(
        id=version.id,
        version=version.version,
        fields=version.fields,
        model=version.model,
        prompt_variant=version.prompt_variant,
        review_threshold=version.review_threshold,
        note=version.note,
        published_by=version.published_by.full_name if version.published_by else None,
        published_at=version.published_at,
    )


async def load_templates(db: DB, template_id: int | None = None) -> list[Template]:
    query = select(Template).options(selectinload(Template.versions).selectinload(TemplateVersion.published_by))
    if template_id is not None:
        query = query.where(Template.id == template_id)
    return list((await db.scalars(query.order_by(Template.id).execution_options(populate_existing=True))).all())


async def template_out(db: DB, template: Template) -> TemplateOut:
    cases = await db.scalar(select(func.count()).select_from(TestCase).where(TestCase.template_id == template.id))
    return TemplateOut(
        id=template.id,
        doc_type=template.doc_type,
        name=template.name,
        description=template.description,
        latest=version_out(template.versions[-1]),
        versions=len(template.versions),
        test_cases=cases or 0,
    )


@router.get("/templates", response_model=list[TemplateOut])
async def list_templates(db: DB, user: CurrentUser) -> list[TemplateOut]:
    return [await template_out(db, t) for t in await load_templates(db)]


@router.get("/templates/{template_id}", response_model=TemplateDetail)
async def get_template(template_id: int, db: DB, user: CurrentUser) -> TemplateDetail:
    templates = await load_templates(db, template_id)
    if not templates:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    template = templates[0]
    summary = await template_out(db, template)
    return TemplateDetail(
        **summary.model_dump(),
        history=[version_out(v) for v in reversed(template.versions)],
        json_schema=json_schema(template.versions[-1].fields),
    )


@router.post("/templates/{template_id}/versions", response_model=TemplateVersionOut, status_code=201)
async def publish(template_id: int, body: PublishVersionIn, db: DB, user: Builder) -> TemplateVersionOut:
    template = await db.get(Template, template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    version = await services.publish_version(db, template, body, user)
    await db.refresh(version, ["published_by"])
    return version_out(version)


@router.get("/models", response_model=list[ModelOut])
async def list_models(user: CurrentUser) -> list[ModelOut]:
    recorded: dict[str, list[str]] = {}
    for model, variant in llm.recorded_sets():
        recorded.setdefault(model, []).append(variant)
    return [
        ModelOut(
            id=m.id,
            label=m.label,
            provider=m.provider,
            input_usd_per_m=m.input_usd_per_m,
            output_usd_per_m=m.output_usd_per_m,
            live=llm.live_available(m.id),
            recorded_prompts=recorded.get(m.id, []),
        )
        for m in llm.MODELS.values()
    ]


@router.get("/prompt-variants")
async def list_prompt_variants(user: CurrentUser) -> dict[str, str]:
    return PROMPT_VARIANTS
