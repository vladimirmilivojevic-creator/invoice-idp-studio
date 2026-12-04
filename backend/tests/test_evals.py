"""Evaluation bench: metrics on the labelled set."""

import pytest

from app.evals import percentile, summarize
from app.services import ProcessError


def test_seeded_runs_compare_prompts(client, builder):
    runs = client.get("/api/evals?template_id=1", headers=builder).json()
    by_choice = {(r["model"], r["prompt_variant"]): r for r in runs}
    good = by_choice[("gemini-3.5-flash-lite", "v2-field-prompts")]
    sloppy = by_choice[("gemini-3.5-flash-lite", "v1-basic")]
    baseline = by_choice[("rules-baseline", "none")]
    assert good["field_accuracy"] == 1.0 and good["document_accuracy"] == 1.0
    assert good["escaped_error_rate"] == 0.0
    # v1 picks the customer's VAT ID everywhere: 1 of 11 fields wrong, every document wrong ...
    assert sloppy["document_accuracy"] < 0.1 and 0.85 < sloppy["field_accuracy"] < 0.95
    # ... and confident enough to skip review: these are escaped errors
    assert sloppy["escaped_error_rate"] > 0.5
    assert baseline["stp_rate"] == 0.0 and baseline["total_cost_usd"] == 0.0
    assert good["cost_per_1k_docs_usd"] > 0


def test_run_detail_and_new_run(client, builder):
    response = client.post(
        "/api/evals",
        headers=builder,
        json={"template_id": 2, "model": "gemini-3.5-flash-lite", "prompt_variant": "v1-basic"},
    )
    assert response.status_code == 201, response.text
    run = response.json()
    assert run["documents"] == 4 and run["skipped"] == 0
    assert run["per_field"]["supplierVatId"] == 0.0 and run["per_field"]["creditNoteNumber"] == 1.0
    row = run["rows"][0]
    assert row["status"] == "fail" and row["wrong"][0]["field"] == "supplierVatId"
    detail = client.get(f"/api/evals/{run['id']}", headers=builder).json()
    assert detail["rows"] == run["rows"]
    assert client.get("/api/evals/999", headers=builder).status_code == 404


def test_run_without_recordings_is_refused(client, builder):
    response = client.post(
        "/api/evals",
        headers=builder,
        json={"template_id": 1, "model": "gemini-4-hydrogen", "prompt_variant": "v2-field-prompts"},
    )
    assert response.status_code == 400 and "no recorded responses" in response.json()["detail"]
    assert (
        client.post(
            "/api/evals", headers=builder, json={"template_id": 9, "model": "rules-baseline", "prompt_variant": "none"}
        ).status_code
        == 404
    )


def test_percentile_and_caution_rows():
    assert percentile([], 95) == 0.0
    assert percentile([100, 200, 300, 400], 95) == 400
    assert percentile([100, 200, 300, 400], 50) == 200
    fields = [{"name": "a", "type": "string"}]
    caution = {
        "status": "caution",
        "fields": 0,
        "compared_fields": [],
        "wrong": [],
        "auto_approved": False,
        "latency_ms": 0,
        "cost_usd": 0.0,
    }
    with pytest.raises(ProcessError):
        summarize([caution], fields)
    passed = {
        "status": "pass",
        "fields": 1,
        "compared_fields": ["a"],
        "wrong": [],
        "auto_approved": True,
        "latency_ms": 10,
        "cost_usd": 0.001,
    }
    metrics = summarize([passed, caution], fields)
    assert metrics["documents"] == 1 and metrics["skipped"] == 1 and metrics["per_field"] == {"a": 1.0}
