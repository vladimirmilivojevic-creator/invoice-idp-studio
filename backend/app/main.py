"""Invoice IDP Studio API: LLM document extraction with an evaluation bench and human review."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.routers import auth, documents, evaluations, review, templates
from app.seed import seed_demo
from app.services import ProcessError

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Local development only. Production runs "alembic upgrade head" and the seed from CI.
    if settings.auto_create_tables:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    if settings.seed_demo_data:
        async with SessionLocal() as db:
            await seed_demo(db)
    yield


app = FastAPI(
    title="Invoice IDP Studio API",
    version="1.0.0",
    description="Upload invoices, extract fields with an LLM into a JSON schema, check them with rules, "
    "send low-confidence results to a human review task, and compare models and prompts on a labelled set.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex or None,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ProcessError)
async def process_error_handler(request: Request, exc: ProcessError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


for router in (auth.router, documents.router, review.router, templates.router, evaluations.router):
    app.include_router(router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    return {"status": "ok"}
