"""Evaluation bench: run a model + prompt against every labelled test document of a template.

Per test document (like Camunda IDP "Validate extraction"):
  pass    - every labelled field matches the expected output
  fail    - at least one field is wrong
  caution - no recorded response for this document, so it could not be evaluated

Per run: field accuracy, document accuracy, straight-through rate, escaped errors,
latency (average and p95) and cost. "Escaped errors" is the number that matters in production:
documents that were wrong but confident enough to skip human review.
"""

import math
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import domain, llm
from app.extraction import parse_output
from app.models import EvalRun, Template, TestCase, User
from app.services import ProcessError, check_model, latest_version


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile, e.g. pct=95 for p95."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return float(ordered[max(math.ceil(pct / 100 * len(ordered)) - 1, 0)])


def score_document(
    fields: list[dict[str, Any]], expected: dict[str, Any], values: dict[str, Any]
) -> tuple[int, list[dict[str, Any]]]:
    """How many labelled fields were compared, and which of them were wrong."""
    compared = [f for f in fields if f["name"] in expected]
    wrong = [
        {"field": f["name"], "expected": expected[f["name"]], "actual": values.get(f["name"])}
        for f in compared
        if not domain.values_match(f["type"], expected[f["name"]], values.get(f["name"]))
    ]
    return len(compared), wrong


def summarize(rows: list[dict[str, Any]], fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate per-document rows into the run metrics. Rows with status "caution" are not counted."""
    scored = [row for row in rows if row["status"] != "caution"]
    n = len(scored)
    if n == 0:
        raise ProcessError("No test document could be evaluated: there are no recorded responses for this choice")
    total_fields = sum(row["fields"] for row in scored)
    wrong_fields = sum(len(row["wrong"]) for row in scored)
    auto = [row for row in scored if row["auto_approved"]]
    latencies = [row["latency_ms"] for row in scored]
    cost = sum(row["cost_usd"] for row in scored)

    per_field: dict[str, float] = {}
    for f in fields:
        compared = [row for row in scored if f["name"] in row["compared_fields"]]
        if compared:
            correct = sum(f["name"] not in {w["field"] for w in row["wrong"]} for row in compared)
            per_field[f["name"]] = round(correct / len(compared), 3)

    return {
        "documents": n,
        "skipped": len(rows) - n,
        "field_accuracy": round((total_fields - wrong_fields) / total_fields, 3) if total_fields else 0.0,
        "document_accuracy": round(sum(row["status"] == "pass" for row in scored) / n, 3),
        "stp_rate": round(len(auto) / n, 3),
        "escaped_error_rate": round(sum(row["status"] == "fail" for row in auto) / n, 3),
        "avg_latency_ms": round(sum(latencies) / n, 1),
        "p95_latency_ms": percentile(latencies, 95),
        "total_cost_usd": round(cost, 6),
        "cost_per_1k_docs_usd": round(cost / n * 1000, 4),
        "per_field": per_field,
    }


async def run_eval(db: AsyncSession, template: Template, model: str, prompt_variant: str, user: User | None) -> EvalRun:
    prompt_variant = check_model(model, prompt_variant)
    version = await latest_version(db, template.doc_type)
    cases = (await db.scalars(select(TestCase).where(TestCase.template_id == template.id).order_by(TestCase.id))).all()
    if not cases:
        raise ProcessError("This template has no test cases yet")

    rows: list[dict[str, Any]] = []
    for case in cases:
        response = await llm.extract(
            model=model,
            prompt_variant=prompt_variant,
            fields=version.fields,
            text=case.text,
            sha256=case.sha256,
            allow_live=False,  # the bench replays recordings; recording new responses is a CLI step
            fallback=False,
        )
        if response is None:
            rows.append(
                {
                    "test_case_id": case.id,
                    "filename": case.filename,
                    "status": "caution",
                    "fields": 0,
                    "compared_fields": [],
                    "wrong": [],
                    "confidence": 0.0,
                    "has_issues": False,
                    "auto_approved": False,
                    "latency_ms": 0,
                    "cost_usd": 0.0,
                }
            )
            continue
        values, model_confidence = parse_output(response.output, version.fields)
        issues = domain.check_fields(values, version.fields)
        confidence = domain.document_confidence(
            domain.field_confidence(model_confidence, values, version.fields, issues), version.fields
        )
        compared, wrong = score_document(version.fields, case.expected, values)
        rows.append(
            {
                "test_case_id": case.id,
                "filename": case.filename,
                "status": "fail" if wrong else "pass",
                "fields": compared,
                "compared_fields": [f["name"] for f in version.fields if f["name"] in case.expected],
                "wrong": wrong,
                "confidence": confidence,
                "has_issues": bool(issues),
                "auto_approved": not domain.needs_review(confidence, version.review_threshold, issues),
                "latency_ms": response.latency_ms,
                "cost_usd": response.cost_usd,
            }
        )

    metrics = summarize(rows, version.fields)
    run = EvalRun(
        template_id=template.id,
        template_version=version.version,
        model=model,
        prompt_variant=prompt_variant,
        review_threshold=version.review_threshold,
        rows=rows,
        created_by_id=user.id if user else None,
        **metrics,
    )
    db.add(run)
    await db.commit()
    return run
