"""Test setup.

Tests use SQLite by default (no services needed). CI runs the same tests against PostgreSQL by
setting DATABASE_URL. Every test starts from the same seeded database, so tests are independent.

Model answers come from a test recordings folder built from the labels: one prompt variant answers
perfectly, the other makes typical mistakes. No test ever calls a real model API.
"""

import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

import pytest

RECORDINGS = Path(tempfile.mkdtemp(prefix="recordings-"))

# Settings are read at import time, so configure the environment first.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test.db")
os.environ["DB_POOL"] = "false"
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["SEED_DEMO_DATA"] = "false"  # the fixtures below seed the database
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["RECORDINGS_DIR"] = str(RECORDINGS)

from fastapi.testclient import TestClient  # noqa: E402

from app import llm  # noqa: E402
from app.config import settings  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import DEFAULT_MODEL, seed_demo  # noqa: E402
from app.services import load_labels  # noqa: E402

PASSWORD = "demo1234"
IS_SQLITE = os.environ["DATABASE_URL"].startswith("sqlite")
SQLITE_FILE = Path("test.db")
SQLITE_TEMPLATE = Path("test-template.db")


def sha_of(filename: str) -> str:
    return hashlib.sha256((settings.samples_dir / filename).read_bytes()).hexdigest()


def write_test_recordings() -> None:
    """v2 answers exactly what is printed; v1 confuses the customer's VAT ID and calculates due dates."""
    labels = load_labels()
    perfect, sloppy = {}, {}
    for filename, label in labels.items():
        expected = label["expected"]
        confidence = dict.fromkeys(expected, 0.95)
        perfect[sha_of(filename)] = {
            "output": {"extractedFields": expected, "fieldConfidence": confidence},
            "latency_ms": 1200,
            "input_tokens": 1500,
            "output_tokens": 220,
        }
        wrong = dict(expected, supplierVatId="DE298765431")
        sloppy[sha_of(filename)] = {
            "output": {"extractedFields": wrong, "fieldConfidence": dict.fromkeys(expected, 0.9)},
            "latency_ms": 900,
            "input_tokens": 600,
            "output_tokens": 200,
        }
    for variant, responses in (("v2-field-prompts", perfect), ("v1-basic", sloppy)):
        path = RECORDINGS / f"{DEFAULT_MODEL}__{variant}.json"
        path.write_text(json.dumps({"model": DEFAULT_MODEL, "responses": responses}), encoding="utf-8")
    llm.load_recordings.cache_clear()


async def _reset_and_seed() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        await seed_demo(db)


@pytest.fixture(scope="session")
def seeded_template():
    """With SQLite we seed once and copy the file for every test (much faster)."""
    write_test_recordings()
    if IS_SQLITE:
        asyncio.run(_reset_and_seed())
        shutil.copy(SQLITE_FILE, SQLITE_TEMPLATE)
        yield
        SQLITE_TEMPLATE.unlink(missing_ok=True)
    else:
        yield
    shutil.rmtree(RECORDINGS, ignore_errors=True)


@pytest.fixture
def client(seeded_template):
    if IS_SQLITE:
        shutil.copy(SQLITE_TEMPLATE, SQLITE_FILE)
    else:
        asyncio.run(_reset_and_seed())
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    """For tests that need to look at the database directly."""

    def run(coro_factory):
        async def runner():
            async with SessionLocal() as db:
                return await coro_factory(db)

        return asyncio.run(runner())

    return run


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def builder(client):
    return login(client, "builder@nordhafen.example")


@pytest.fixture
def reviewer(client):
    return login(client, "reviewer@nordhafen.example")


def sample_bytes(filename: str) -> bytes:
    return (settings.samples_dir / filename).read_bytes()
