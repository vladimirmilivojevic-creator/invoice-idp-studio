"""Versioned extraction templates, models and prompt variants."""

from app.seed import INVOICE_FIELDS


def test_list_and_detail(client, reviewer):
    templates = client.get("/api/templates", headers=reviewer).json()
    invoice = next(t for t in templates if t["doc_type"] == "invoice")
    assert invoice["latest"]["version"] == 2 and invoice["versions"] == 2 and invoice["test_cases"] == 20
    detail = client.get(f"/api/templates/{invoice['id']}", headers=reviewer).json()
    assert [v["version"] for v in detail["history"]] == [2, 1]
    assert detail["history"][0]["published_by"] == "Lena Hartmann"
    assert "extractedFields" in detail["json_schema"]["properties"]
    assert client.get("/api/templates/99", headers=reviewer).status_code == 404


def test_publish_new_version(client, builder):
    fields = [*INVOICE_FIELDS, {"name": "paymentTerms", "type": "string", "prompt": "Payment terms as printed."}]
    response = client.post(
        "/api/templates/1/versions",
        headers=builder,
        json={
            "fields": fields,
            "model": "gemini-3.8-flash",
            "prompt_variant": "v2-field-prompts",
            "review_threshold": 0.9,
            "note": "Stricter threshold",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["version"] == 3 and response.json()["published_by"] == "Lena Hartmann"
    detail = client.get("/api/templates/1", headers=builder).json()
    assert detail["latest"]["review_threshold"] == 0.9
    assert "paymentTerms" in detail["json_schema"]["properties"]["extractedFields"]["properties"]


def test_publish_validation(client, builder):
    base = {"model": "gemini-3.8-flash", "prompt_variant": "v2-field-prompts", "review_threshold": 0.8}
    bad_name = [{"name": "invoice number", "type": "string", "prompt": "The number"}]
    assert (
        client.post("/api/templates/1/versions", headers=builder, json={**base, "fields": bad_name}).status_code == 422
    )
    twice = [INVOICE_FIELDS[0], INVOICE_FIELDS[0]]
    assert client.post("/api/templates/1/versions", headers=builder, json={**base, "fields": twice}).status_code == 422
    assert (
        client.post(
            "/api/templates/1/versions", headers=builder, json={**base, "model": "nope", "fields": INVOICE_FIELDS}
        ).status_code
        == 400
    )
    assert (
        client.post("/api/templates/9/versions", headers=builder, json={**base, "fields": INVOICE_FIELDS}).status_code
        == 404
    )


def test_models_and_prompt_variants(client, reviewer):
    models = {m["id"]: m for m in client.get("/api/models", headers=reviewer).json()}
    assert models["gemini-3.5-flash-lite"]["recorded_prompts"] == ["v1-basic", "v2-field-prompts"]
    assert models["rules-baseline"]["provider"] == "rules" and models["gemini-3.8-flash"]["live"] is False
    variants = client.get("/api/prompt-variants", headers=reviewer).json()
    assert set(variants) == {"v1-basic", "v2-field-prompts"}
