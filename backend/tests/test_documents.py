"""The document process through the API: upload, routing, details, re-extraction and test cases."""

import asyncio
import json

import httpx

from app import llm
from app.config import settings
from tests.conftest import sample_bytes


def upload(client, headers, filename, content, **form):
    return client.post(
        "/api/documents", headers=headers, files={"file": (filename, content, "application/pdf")}, data=form
    )


def test_seeded_inbox(client, reviewer):
    page = client.get("/api/documents", headers=reviewer).json()
    assert page["total"] == 16
    statuses = {d["filename"]: d["status"] for d in page["items"]}
    assert statuses["inv-01-elbstrand.pdf"] == "auto_approved"
    assert statuses["inv-06-cloudline.pdf"] == "approved"  # no VAT ID: a person approved it
    assert statuses["inv-11-nordlicht.pdf"] == "in_review"  # the printed total is wrong
    assert statuses["inv-12-brueckner.pdf"] == "in_review"  # IBAN typo
    assert statuses["inv-15-elbstrand-copy.pdf"] == "in_review"  # duplicate
    in_review = client.get("/api/documents?status=in_review&doc_type=invoice", headers=reviewer).json()
    assert in_review["total"] == 3 and all(d["review_task_id"] for d in in_review["items"])
    assert len(client.get("/api/documents?limit=5&offset=15", headers=reviewer).json()["items"]) == 1


def test_document_detail_has_path_extraction_and_expected_output(client, reviewer):
    doc_id = next(
        d["id"]
        for d in client.get("/api/documents", headers=reviewer).json()["items"]
        if d["filename"] == "inv-12-brueckner.pdf"
    )
    detail = client.get(f"/api/documents/{doc_id}", headers=reviewer).json()
    assert detail["path"][-1] == "review_extraction"
    extraction = detail["extractions"][0]
    assert extraction["mode"] == "replay" and extraction["template_version"] == 2
    assert {"field": "iban", "rule": "checksum"}.items() <= extraction["issues"][0].items()
    assert extraction["field_confidence"]["iban"] == 0.3
    assert detail["expected"]["iban"] == extraction["fields"]["iban"]
    assert detail["review_task"]["status"] == "open"
    assert [f["name"] for f in detail["fields"]][0] == "invoiceNumber"
    assert "Brueckner" in detail["text"]


def test_duplicate_is_detected(client, reviewer):
    items = client.get("/api/documents", headers=reviewer).json()["items"]
    doc_id = next(d["id"] for d in items if d["filename"] == "inv-15-elbstrand-copy.pdf")
    task = client.get(f"/api/documents/{doc_id}", headers=reviewer).json()["review_task"]
    assert any("same supplier and number as document" in r for r in task["reasons"])


def test_pdf_download(client, reviewer):
    response = client.get("/api/documents/1/file", headers=reviewer)
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf" and response.content.startswith(b"%PDF")
    assert client.get("/api/documents/999/file", headers=reviewer).status_code == 404
    assert client.get("/api/documents/999", headers=reviewer).status_code == 404


def test_upload_replays_a_known_document(client, reviewer):
    # the same bytes under another name: the recorded response is found by content hash
    response = upload(client, reviewer, "scan_0042.pdf", sample_bytes("inv-20-vltava.pdf"))
    assert response.status_code == 201, response.text
    doc = response.json()
    assert doc["status"] == "auto_approved" and doc["source"] == "upload"
    assert doc["path"][-1] == "invoice_booked"
    assert doc["final_fields"]["purchaseOrderNumber"] == "4500012345"
    assert doc["uploaded_by"] == "Jonas Weber"


def test_upload_with_another_model_uses_the_baseline_without_a_key(client, reviewer):
    doc = upload(client, reviewer, "x.pdf", sample_bytes("inv-14-hafenblick.pdf"), model="gemini-4-hydrogen").json()
    extraction = doc["extractions"][0]
    assert extraction["model"] == llm.BASELINE and extraction["prompt_variant"] == "none"
    assert "no API key" in extraction["note"]
    assert doc["status"] == "in_review"  # the baseline never reaches the 0.8 threshold


def test_upload_live_model_and_daily_limit(client, reviewer, monkeypatch):
    answer = {"extractedFields": {"invoiceNumber": "H-77120"}, "fieldConfidence": {"invoiceNumber": 0.99}}
    body = {
        "candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}],
        "usageMetadata": {"promptTokenCount": 800, "candidatesTokenCount": 90},
    }
    monkeypatch.setattr(llm, "http_transport", httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "live_daily_limit", 1)
    first = upload(client, reviewer, "a.pdf", sample_bytes("inv-19-speicherstadt.pdf"), model="gemini-3.8-flash")
    assert first.json()["extractions"][0]["mode"] == "live"
    second = upload(client, reviewer, "b.pdf", sample_bytes("inv-19-speicherstadt.pdf"), model="gemini-3.8-flash")
    assert second.json()["extractions"][0]["mode"] == "rules"  # budget used up
    assert "daily live-call limit" in second.json()["extractions"][0]["note"]


def test_upload_rejects_bad_files(client, reviewer, monkeypatch):
    assert upload(client, reviewer, "a.txt", b"hello").json()["detail"] == "Only PDF files are supported"
    assert upload(client, reviewer, "a.pdf", b"%PDF-broken").json()["detail"] == "The file is not a readable PDF"
    monkeypatch.setattr(settings, "max_upload_bytes", 100)
    assert upload(client, reviewer, "a.pdf", sample_bytes("inv-01-elbstrand.pdf")).status_code == 400
    assert (
        upload(client, reviewer, "a.pdf", sample_bytes("inv-01-elbstrand.pdf"), model="gpt-unknown").status_code == 400
    )


def test_samples_and_processing_one(client, reviewer):
    samples = client.get("/api/samples", headers=reviewer).json()
    assert len(samples) == 24 and sum(s["processed"] for s in samples) == 16
    response = client.post("/api/samples/cn-03-lumen.pdf/process", headers=reviewer)
    assert response.status_code == 201
    doc = response.json()
    assert doc["doc_type"] == "credit_note" and doc["status"] == "auto_approved"
    assert doc["final_fields"]["originalInvoiceNumber"] == "LCH-INV-005521"
    assert client.post("/api/samples/nope.pdf/process", headers=reviewer).status_code == 404


def test_rerun_with_another_model_keeps_the_route(client, builder, reviewer):
    response = client.post(
        "/api/documents/1/extractions",
        headers=builder,
        json={"model": "gemini-3.5-flash-lite", "prompt_variant": "v1-basic"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["fields"]["supplierVatId"] == "DE298765431"  # v1 picks the customer's VAT ID
    detail = client.get("/api/documents/1", headers=builder).json()
    assert len(detail["extractions"]) == 2 and detail["status"] == "auto_approved"
    baseline = client.post(
        "/api/documents/1/extractions",
        headers=builder,
        json={"model": llm.BASELINE, "prompt_variant": "v2-field-prompts"},
    ).json()
    assert baseline["prompt_variant"] == "none"
    assert (
        client.post(
            "/api/documents/1/extractions", headers=reviewer, json={"model": llm.BASELINE, "prompt_variant": "none"}
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/documents/999/extractions", headers=builder, json={"model": llm.BASELINE, "prompt_variant": "none"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/documents/1/extractions", headers=builder, json={"model": "gemini-3.8-flash", "prompt_variant": "v7"}
        ).status_code
        == 400
    )


def test_save_as_test_case(client, builder):
    doc = client.post("/api/samples/inv-17-polder-nl.pdf/process", headers=builder).json()
    # already in the labelled set (same file) -> conflict
    assert client.post(f"/api/documents/{doc['id']}/test-case", headers=builder).status_code == 409

    async def drop_case():
        from sqlalchemy import delete

        from app.db import SessionLocal
        from app.models import TestCase

        async with SessionLocal() as db:
            await db.execute(delete(TestCase).where(TestCase.filename == "inv-17-polder-nl.pdf"))
            await db.commit()

    asyncio.run(drop_case())
    response = client.post(f"/api/documents/{doc['id']}/test-case", headers=builder)
    assert response.status_code == 201
    open_doc = next(d for d in client.get("/api/documents?status=in_review", headers=builder).json()["items"])
    assert client.post(f"/api/documents/{open_doc['id']}/test-case", headers=builder).status_code == 409
    assert client.post("/api/documents/999/test-case", headers=builder).status_code == 404


def test_stats(client, reviewer):
    stats = client.get("/api/stats", headers=reviewer).json()
    assert stats["documents"] == 16 and stats["open_tasks"] == 3
    assert stats["by_status"] == {"auto_approved": 12, "approved": 1, "in_review": 3}
    assert stats["stp_rate"] == 0.75
    assert stats["element_counts"]["invoice_received"] == 16
    assert stats["element_counts"]["review_extraction"] == 4
    assert stats["total_cost_usd"] > 0
