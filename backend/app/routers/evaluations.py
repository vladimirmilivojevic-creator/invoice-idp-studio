"""Evaluation bench: run a model + prompt against the labelled test cases and compare runs."""

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.deps import DB, Builder, CurrentUser
from app.evals import run_eval
from app.models import EvalRun, Template
from app.schemas import EvalRunDetail, EvalRunIn, EvalRunOut

router = APIRouter(prefix="/api/evals", tags=["evaluation bench"])


@router.get("", response_model=list[EvalRunOut])
async def list_runs(db: DB, user: CurrentUser, template_id: int | None = None) -> list[EvalRun]:
    query = select(EvalRun).order_by(EvalRun.created_at.desc(), EvalRun.id.desc())
    if template_id is not None:
        query = query.where(EvalRun.template_id == template_id)
    return list((await db.scalars(query)).all())


@router.post("", response_model=EvalRunDetail, status_code=status.HTTP_201_CREATED)
async def create_run(body: EvalRunIn, db: DB, user: Builder) -> EvalRun:
    template = await db.get(Template, body.template_id)
    if template is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Template not found")
    return await run_eval(db, template, body.model, body.prompt_variant, user)


@router.get("/{run_id}", response_model=EvalRunDetail)
async def get_run(run_id: int, db: DB, user: CurrentUser) -> EvalRun:
    run = await db.get(EvalRun, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Evaluation run not found")
    return run
