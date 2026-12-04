"""Human review tasks: the queue of low-confidence documents and the decision on each one."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app import services
from app.deps import DB, Reviewer
from app.models import ReviewTask
from app.routers.documents import task_out
from app.schemas import ReviewCompleteIn, ReviewTaskOut

router = APIRouter(prefix="/api/review-tasks", tags=["human review"])


def with_relations():
    return select(ReviewTask).options(
        selectinload(ReviewTask.document), selectinload(ReviewTask.extraction), selectinload(ReviewTask.completed_by)
    )


async def load_task(db: DB, task_id: int) -> ReviewTask:
    task = await db.scalar(with_relations().where(ReviewTask.id == task_id).execution_options(populate_existing=True))
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Review task not found")
    return task


@router.get("", response_model=list[ReviewTaskOut])
async def list_tasks(
    db: DB, user: Reviewer, task_status: Annotated[Literal["open", "completed"], Query(alias="status")] = "open"
) -> list[ReviewTaskOut]:
    newest_first = ReviewTask.created_at.asc() if task_status == "open" else ReviewTask.completed_at.desc()
    tasks = (await db.scalars(with_relations().where(ReviewTask.status == task_status).order_by(newest_first))).all()
    return [task_out(t, t.document, t.extraction) for t in tasks]


@router.get("/{task_id}", response_model=ReviewTaskOut)
async def get_task(task_id: int, db: DB, user: Reviewer) -> ReviewTaskOut:
    task = await load_task(db, task_id)
    return task_out(task, task.document, task.extraction)


@router.post("/{task_id}/complete", response_model=ReviewTaskOut)
async def complete_task(task_id: int, body: ReviewCompleteIn, db: DB, user: Reviewer) -> ReviewTaskOut:
    task = await load_task(db, task_id)
    await services.complete_review(db, task, user, body.decision, body.fields, body.comment)
    task = await load_task(db, task_id)
    return task_out(task, task.document, task.extraction)
