"""Extraction models: recorded responses (demo mode), live LLM APIs and the rules baseline.

Which one answers, in order:
1. "rules-baseline"            -> regular expressions, no model
2. a recorded response exists   -> replay it (same output, latency and token counts as the real call)
3. an API key is configured     -> call the model live (Gemini, or any OpenAI-compatible API)
4. otherwise                    -> rules baseline, with a note saying why
"""

import base64
import json
import time
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import httpx

from app.baseline import extract_with_rules
from app.config import settings
from app.extraction import build_prompt, json_schema

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
BASELINE = "rules-baseline"


@dataclass(frozen=True)
class ModelInfo:
    id: str
    label: str
    provider: str  # "gemini" | "openai" | "rules"
    input_usd_per_m: float  # list price per 1M tokens, paid tier
    output_usd_per_m: float  # output price includes thinking tokens


# List prices from the provider pricing pages (checked December 2026). The free tier costs nothing,
# but the bench shows what the same volume would cost on the paid tier.
MODELS: dict[str, ModelInfo] = {
    m.id: m
    for m in [
        ModelInfo("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite", "gemini", 0.25, 1.50),
        ModelInfo("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite", "gemini", 0.30, 2.50),
        ModelInfo("gemini-3.8-flash", "Gemini 3.8 Flash", "gemini", 0.75, 3.75),
        ModelInfo("gemini-4-hydrogen", "Gemini 4 Hydrogen", "gemini", 1.50, 7.50),
        ModelInfo(BASELINE, "Rules baseline (no LLM)", "rules", 0.0, 0.0),
    ]
}


@dataclass
class ModelResponse:
    output: dict[str, Any]
    model: str
    mode: str  # "replay" | "live" | "rules"
    latency_ms: int
    input_tokens: int = 0
    output_tokens: int = 0
    note: str = ""

    @property
    def cost_usd(self) -> float:
        info = MODELS.get(self.model)
        if info is None:
            return 0.0
        cost = self.input_tokens * info.input_usd_per_m + self.output_tokens * info.output_usd_per_m
        return round(cost / 1_000_000, 6)


class LLMError(RuntimeError):
    pass


# ------------------------------------------------------------------ recorded responses


def recording_path(model: str, prompt_variant: str) -> Path:
    return settings.recordings_dir / f"{model}__{prompt_variant}.json"


@cache
def load_recordings(model: str, prompt_variant: str) -> dict[str, Any]:
    path = recording_path(model, prompt_variant)
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))["responses"]


def recorded(model: str, prompt_variant: str, sha256: str) -> ModelResponse | None:
    entry = load_recordings(model, prompt_variant).get(sha256)
    if entry is None:
        return None
    return ModelResponse(
        output=entry["output"],
        model=model,
        mode="replay",
        latency_ms=entry["latency_ms"],
        input_tokens=entry["input_tokens"],
        output_tokens=entry["output_tokens"],
    )


def recorded_sets() -> list[tuple[str, str]]:
    """(model, prompt variant) pairs that have a recordings file."""
    pairs = []
    for path in sorted(settings.recordings_dir.glob("*__*.json")):
        model, _, variant = path.stem.partition("__")
        pairs.append((model, variant))
    return pairs


# ------------------------------------------------------------------ live providers

# Tests swap this for httpx.MockTransport, so no test ever calls a real API.
http_transport: httpx.AsyncBaseTransport | None = None


def live_available(model: str) -> bool:
    info = MODELS.get(model)
    if info is None:
        return False
    return (
        bool(settings.gemini_api_key)
        if info.provider == "gemini"
        else (info.provider == "openai" and bool(settings.openai_api_key))
    )


async def _post(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
    async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds, transport=http_transport) as client:
        response = await client.post(url, headers=headers, json=body)
    if response.status_code >= 400:
        raise LLMError(f"{response.status_code}: {response.text[:300]}")
    return response.json()


async def call_gemini(model: str, system: str, user: str, schema: dict, pdf: bytes | None = None) -> ModelResponse:
    parts: list[dict[str, Any]] = [{"text": user}]
    if pdf is not None:  # scanned PDF without a text layer: let the model read the pages
        parts.insert(0, {"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf).decode()}})
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        },
    }
    started = time.perf_counter()
    data = await _post(GEMINI_URL.format(model=model), {"x-goog-api-key": settings.gemini_api_key}, body)
    latency = int((time.perf_counter() - started) * 1000)
    try:
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"] if not p.get("thought"))
        output = json.loads(text)
    except (KeyError, IndexError, json.JSONDecodeError) as exc:
        raise LLMError(f"Unexpected Gemini response: {str(data)[:300]}") from exc
    usage = data.get("usageMetadata", {})
    return ModelResponse(
        output=output,
        model=model,
        mode="live",
        latency_ms=latency,
        input_tokens=usage.get("promptTokenCount", 0),
        output_tokens=usage.get("candidatesTokenCount", 0) + usage.get("thoughtsTokenCount", 0),
    )


async def call_openai_compatible(model: str, system: str, user: str, schema: dict) -> ModelResponse:
    """OpenAI Chat Completions with strict JSON schema output. Works with OpenAI and OpenRouter."""
    body = {
        "model": model,
        "temperature": 0,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "extraction", "strict": True, "schema": schema},
        },
    }
    started = time.perf_counter()
    data = await _post(
        f"{settings.openai_base_url}/chat/completions", {"Authorization": f"Bearer {settings.openai_api_key}"}, body
    )
    latency = int((time.perf_counter() - started) * 1000)
    try:
        output = json.loads(data["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        raise LLMError(f"Unexpected response: {str(data)[:300]}") from exc
    usage = data.get("usage", {})
    return ModelResponse(
        output=output,
        model=model,
        mode="live",
        latency_ms=latency,
        input_tokens=usage.get("prompt_tokens", 0),
        output_tokens=usage.get("completion_tokens", 0),
    )


async def call_live(model: str, prompt_variant: str, fields: list[dict], text: str, pdf: bytes | None = None):
    system, user = build_prompt(prompt_variant, fields, text)
    schema = json_schema(fields)
    if MODELS[model].provider == "gemini":
        return await call_gemini(model, system, user, schema, pdf if not text.strip() else None)
    return await call_openai_compatible(model, system, user, schema)


# ------------------------------------------------------------------ the one entry point


def run_baseline(text: str, fields: list[dict], note: str = "") -> ModelResponse:
    started = time.perf_counter()
    output = extract_with_rules(text, fields)
    return ModelResponse(output, BASELINE, "rules", int((time.perf_counter() - started) * 1000), note=note)


async def extract(
    *,
    model: str,
    prompt_variant: str,
    fields: list[dict],
    text: str,
    sha256: str,
    pdf: bytes | None = None,
    allow_live: bool = True,
    fallback: bool = True,
) -> ModelResponse | None:
    """Return the model answer for one document. None only when fallback=False and nothing can answer."""
    if model == BASELINE:
        return run_baseline(text, fields)
    if (replay := recorded(model, prompt_variant, sha256)) is not None:
        return replay
    if allow_live and live_available(model):
        try:
            return await call_live(model, prompt_variant, fields, text, pdf)
        except (LLMError, httpx.HTTPError) as exc:
            if not fallback:
                raise
            return run_baseline(text, fields, note=f"{model} failed ({exc}); used the rules baseline instead.")
    if not fallback:
        return None
    reason = "the daily live-call limit is reached" if live_available(model) else "no API key is configured"
    return run_baseline(
        text, fields, note=f"No recorded {model} response for this file and {reason}: used the rules baseline instead."
    )
