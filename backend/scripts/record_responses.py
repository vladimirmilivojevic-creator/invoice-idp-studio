"""Record real model responses for the sample documents, so the demo can replay them without an API key.

Reads GEMINI_API_KEY from the environment or backend/.env. Run from the backend folder:

    uv run python scripts/record_responses.py --list-models
    uv run python scripts/record_responses.py --model gemini-3.5-flash-lite --prompt v2-field-prompts

The output goes to app/recordings/<model>__<prompt>.json. The script is resumable: documents that
already have a response are skipped, so it can be run again after a free-tier quota resets.
"""

import argparse
import asyncio
import hashlib
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.seed import CREDIT_NOTE_FIELDS, INVOICE_FIELDS  # noqa: E402
from app.services import load_labels, read_pdf  # noqa: E402

FIELDS = {"invoice": INVOICE_FIELDS, "credit_note": CREDIT_NOTE_FIELDS}
RATE_LIMIT_WAIT_SECONDS = 65
ATTEMPTS = 4


def list_models() -> None:
    response = httpx.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        params={"pageSize": 200},
        headers={"x-goog-api-key": settings.gemini_api_key},
        timeout=30,
    )
    response.raise_for_status()
    for model in response.json().get("models", []):
        if "generateContent" in model.get("supportedGenerationMethods", []):
            print(f"{model['name'].removeprefix('models/'):45} {model.get('displayName', '')}")


async def record(model: str, prompt_variant: str, delay: float, limit: int | None) -> None:
    path = llm.recording_path(model, prompt_variant)
    data = (
        json.loads(path.read_text(encoding="utf-8"))
        if path.exists()
        else {"model": model, "prompt_variant": prompt_variant, "responses": {}}
    )
    responses = data["responses"]
    done = 0

    for filename, label in load_labels().items():
        content = (settings.samples_dir / filename).read_bytes()
        sha = hashlib.sha256(content).hexdigest()
        if sha in responses:
            continue
        if limit is not None and done >= limit:
            break
        text, _ = read_pdf(content)
        for attempt in range(ATTEMPTS):
            try:
                answer = await llm.call_live(model, prompt_variant, FIELDS[label["docType"]], text)
                break
            except (llm.LLMError, httpx.HTTPError) as exc:
                # 429 = rate limit, 5xx = model overloaded: both are worth waiting for
                retry = str(exc)[:3] in {"429", "500", "503"} or isinstance(exc, httpx.TimeoutException)
                if not retry or attempt == ATTEMPTS - 1:
                    print(f"{filename}: stopped ({str(exc)[:200]}). Run the script again later to continue.")
                    return
                print(f"{filename}: {str(exc)[:3] or 'timeout'}, waiting {RATE_LIMIT_WAIT_SECONDS} s")
                time.sleep(RATE_LIMIT_WAIT_SECONDS)
        responses[sha] = {
            "filename": filename,
            "output": answer.output,
            "latency_ms": answer.latency_ms,
            "input_tokens": answer.input_tokens,
            "output_tokens": answer.output_tokens,
        }
        data["recorded_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        # write after every document, so an interrupted run keeps what it has
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
        done += 1
        print(f"{filename}: {answer.latency_ms} ms, {answer.input_tokens}+{answer.output_tokens} tokens")
        time.sleep(delay)

    print(f"{path.name}: {len(responses)} of {len(load_labels())} documents recorded")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list-models", action="store_true", help="show the Gemini models this key can use")
    parser.add_argument("--model", help="model id, e.g. gemini-3.5-flash-lite")
    parser.add_argument("--prompt", default="v2-field-prompts", help="prompt variant")
    parser.add_argument("--delay", type=float, default=13, help="seconds between calls (free tier: ~5 per minute)")
    parser.add_argument("--limit", type=int, help="record at most this many documents in this run")
    args = parser.parse_args()

    if not settings.gemini_api_key:
        sys.exit("GEMINI_API_KEY is not set (put it in backend/.env)")
    if args.list_models:
        list_models()
        return
    if args.model not in llm.MODELS or llm.MODELS[args.model].provider != "gemini":
        sys.exit(f"Add the model to MODELS in app/llm.py first: {args.model}")
    asyncio.run(record(args.model, args.prompt, args.delay, args.limit))


if __name__ == "__main__":
    main()
