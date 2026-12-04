"""Model providers with mocked HTTP: no test calls a real API."""

import asyncio
import json

import httpx
import pytest

from app import llm
from app.config import settings
from app.seed import DEFAULT_MODEL, INVOICE_FIELDS
from tests.conftest import sha_of

ANSWER = {"extractedFields": {"invoiceNumber": "X-1"}, "fieldConfidence": {"invoiceNumber": 0.9}}


@pytest.fixture
def mock_http(monkeypatch):
    """Install a fake HTTP transport; returns the list of requests it received."""
    requests: list[httpx.Request] = []

    def install(handler):
        def recording_handler(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            return handler(request)

        monkeypatch.setattr(llm, "http_transport", httpx.MockTransport(recording_handler))
        return requests

    yield install


def gemini_ok(request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "candidates": [
                {"content": {"parts": [{"text": "thinking...", "thought": True}, {"text": json.dumps(ANSWER)}]}}
            ],
            "usageMetadata": {"promptTokenCount": 1000, "candidatesTokenCount": 100, "thoughtsTokenCount": 50},
        },
    )


def run(coro):
    return asyncio.run(coro)


def test_gemini_call_uses_structured_output(mock_http, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    requests = mock_http(gemini_ok)
    response = run(
        llm.extract(
            model="gemini-3.8-flash",
            prompt_variant="v2-field-prompts",
            fields=INVOICE_FIELDS,
            text="INVOICE X-1",
            sha256="new",
        )
    )
    assert response.mode == "live" and response.output == ANSWER
    assert response.input_tokens == 1000 and response.output_tokens == 150  # thinking is billed as output
    assert response.cost_usd == pytest.approx((1000 * 0.75 + 150 * 3.75) / 1_000_000, abs=1e-6)
    body = json.loads(requests[0].content)
    assert requests[0].headers["x-goog-api-key"] == "test-key"
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "extractedFields" in body["generationConfig"]["responseJsonSchema"]["properties"]


def test_gemini_reads_scanned_pdfs_as_documents(mock_http, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    requests = mock_http(gemini_ok)
    run(
        llm.extract(
            model="gemini-3.8-flash",
            prompt_variant="v1-basic",
            fields=INVOICE_FIELDS,
            text="",
            sha256="scan",
            pdf=b"%PDF-1.4",
        )
    )
    parts = json.loads(requests[0].content)["contents"][0]["parts"]
    assert parts[0]["inline_data"]["mime_type"] == "application/pdf"


def test_openai_compatible_call(mock_http, monkeypatch):
    monkeypatch.setitem(llm.MODELS, "test/open-model", llm.ModelInfo("test/open-model", "Open", "openai", 0, 0))
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    requests = mock_http(
        lambda r: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(ANSWER)}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )
    )
    response = run(
        llm.extract(
            model="test/open-model",
            prompt_variant="v2-field-prompts",
            fields=INVOICE_FIELDS,
            text="INVOICE",
            sha256="new",
        )
    )
    assert response.output == ANSWER and response.output_tokens == 5
    body = json.loads(requests[0].content)
    assert body["response_format"]["json_schema"]["strict"] is True
    assert requests[0].headers["authorization"] == "Bearer sk-test"


def test_api_error_falls_back_to_the_baseline(mock_http, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    mock_http(lambda r: httpx.Response(429, json={"error": "quota"}))
    response = run(
        llm.extract(
            model="gemini-3.8-flash",
            prompt_variant="v2-field-prompts",
            fields=INVOICE_FIELDS,
            text="Invoice No.: A-7",
            sha256="new",
        )
    )
    assert response.model == llm.BASELINE and "429" in response.note
    with pytest.raises(llm.LLMError):
        run(
            llm.extract(
                model="gemini-3.8-flash",
                prompt_variant="v2-field-prompts",
                fields=INVOICE_FIELDS,
                text="x",
                sha256="new",
                fallback=False,
            )
        )


def test_malformed_answer_is_an_error(mock_http, monkeypatch):
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    mock_http(lambda r: httpx.Response(200, json={"candidates": []}))
    with pytest.raises(llm.LLMError):
        run(
            llm.extract(
                model="gemini-3.8-flash",
                prompt_variant="v1-basic",
                fields=INVOICE_FIELDS,
                text="x",
                sha256="new",
                fallback=False,
            )
        )
    monkeypatch.setitem(llm.MODELS, "test/open-model", llm.ModelInfo("test/open-model", "Open", "openai", 0, 0))
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    mock_http(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "not json"}}]}))
    with pytest.raises(llm.LLMError):
        run(
            llm.extract(
                model="test/open-model",
                prompt_variant="v1-basic",
                fields=INVOICE_FIELDS,
                text="x",
                sha256="new",
                fallback=False,
            )
        )


def test_replay_and_fallback_without_key(seeded_template):
    sha = sha_of("inv-01-elbstrand.pdf")
    replay = run(
        llm.extract(model=DEFAULT_MODEL, prompt_variant="v2-field-prompts", fields=INVOICE_FIELDS, text="", sha256=sha)
    )
    assert replay.mode == "replay" and replay.latency_ms == 1200
    assert (
        run(
            llm.extract(
                model="gemini-4-hydrogen",
                prompt_variant="v2-field-prompts",
                fields=INVOICE_FIELDS,
                text="",
                sha256=sha,
                fallback=False,
            )
        )
        is None
    )
    fallback = run(
        llm.extract(
            model="gemini-4-hydrogen", prompt_variant="v2-field-prompts", fields=INVOICE_FIELDS, text="", sha256=sha
        )
    )
    assert fallback.model == llm.BASELINE and "no API key" in fallback.note
    assert (DEFAULT_MODEL, "v2-field-prompts") in llm.recorded_sets()


def test_cost_and_availability():
    assert llm.ModelResponse({}, "unknown-model", "live", 1, 100, 100).cost_usd == 0.0
    assert not llm.live_available("unknown-model")
    assert not llm.live_available(llm.BASELINE)
