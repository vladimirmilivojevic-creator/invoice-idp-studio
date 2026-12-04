<div align="center">

# Invoice IDP Studio

**Intelligent document processing for supplier invoices: LLM extraction into a JSON schema, simple rules,
human review for low-confidence results, and an evaluation bench that compares models and prompts.**

[![CI](https://github.com/vladimirmilivojevic-creator/invoice-idp-studio/actions/workflows/ci.yml/badge.svg)](https://github.com/vladimirmilivojevic-creator/invoice-idp-studio/actions/workflows/ci.yml)
![Coverage](https://img.shields.io/badge/coverage-98%25-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-async-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

### [▶ Open the live demo](https://invoice-idp-studio.vercel.app)

[API docs (Swagger)](https://invoice-idp-studio-api.vercel.app/docs) · [How it works](#how-it-works) · [Evaluation results](#evaluation-results) · [Run locally](#run-locally)

<img src="docs/demo.gif" alt="A reviewer processes an invoice, sees its path through the BPMN process and approves a review task; the builder opens the eval bench and moves the review threshold" width="960">

</div>

## Try it in 30 seconds

| Role | Log in as | What to try |
|---|---|---|
| **Reviewer** (accounts payable) | *Log in as Reviewer* button, or `reviewer@nordhafen.example` / `demo1234` | Inbox → **Process** a sample from the mailbox → open a **review task**, correct a field, **Approve and book** |
| **Builder** (template author) | *Log in as Builder* button, or `builder@nordhafen.example` / `demo1234` | **Eval bench** → open a run → move the **review threshold** · **Templates** → edit a field prompt → **Publish version** · on a document: **Compare models** |

> [!NOTE]
> The demo runs on **recorded model responses**: every sample PDF was sent once to the real model API, and the answer —
> output, latency and token counts — is replayed from `backend/app/recordings/`. No API key is set on the server, so the
> demo costs nothing and anyone can click around. Costs in the app are what the same calls would cost at the providers'
> paid list prices. The database is reset every night at 02:30 UTC.

## Highlights

<table>
<tr>
<td width="50%" valign="top">

**Extraction templates per document type**<br>
Fields with a type, a prompt each and a *required* flag, plus the model, prompt style and review threshold. Publishing
creates a new version; every extraction remembers the version it used.

</td>
<td width="50%" valign="top">

**Structured outputs**<br>
The template becomes a JSON schema (`extractedFields` + `fieldConfidence`). The model must answer in that schema, so
there is no free-text parsing — only value normalization (dates, amounts, IBAN, VAT ID).

</td>
</tr>
<tr>
<td valign="top">

**Rules that overrule the model**<br>
Required fields, formats, IBAN checksum, VAT ID per country, net + VAT = total, due date after issue date, duplicates.
A failed rule caps the field's confidence; the document's confidence is its weakest required field.

</td>
<td valign="top">

**Human review**<br>
Below the threshold or with any rule issue, the document becomes a review task: the PDF next to the fields, the
reasons, and the fields to check highlighted. Corrections are counted and can become new test cases.

</td>
</tr>
<tr>
<td valign="top">

**Evaluation bench**<br>
Every model and prompt against a labelled set: field and document accuracy, straight-through rate, **escaped errors**,
average and p95 latency, cost per 1,000 documents, accuracy per field, and a what-if view for the review threshold.

</td>
<td valign="top">

**BPMN view of the flow**<br>
The process is a Camunda 8 BPMN model (service tasks with job types, a user task, FEEL conditions). Each document
records its path by element ID, and the UI highlights it; a test keeps the code and the model in step.

</td>
</tr>
</table>

### Screenshots

| Inbox | Document: fields, confidence, path through the process |
|---|---|
| [![Inbox](docs/screenshots/inbox.png)](docs/screenshots/inbox.png) | [![Document](docs/screenshots/document.png)](docs/screenshots/document.png) |
| **Review task** | **Eval run with the threshold what-if** |
| [![Review task](docs/screenshots/review.png)](docs/screenshots/review.png) | [![Eval run](docs/screenshots/eval-run.png)](docs/screenshots/eval-run.png) |

## How it works

The demo company is **Nordhafen Logistik GmbH**, a fictional logistics company in Hamburg. Suppliers in Germany,
Austria, the Netherlands, France, the Czech Republic, Ireland, the UK and the US send invoices and credit notes in
different layouts, languages and number formats. 24 labelled sample PDFs (20 invoices, 4 credit notes) include the
usual traps: the customer's own VAT ID on the page, payment terms instead of a due date, a wrong checksum, totals that
don't add up, a duplicate, US dates, two pages, and reverse charge.

[![BPMN process](docs/screenshots/process.png)](docs/screenshots/process.png)

```mermaid
flowchart LR
    U[Browser<br>Next.js 16 · React 19<br>TanStack Query · bpmn-js · Recharts] -->|JWT, JSON| A[FastAPI<br>Python 3.12, async]
    A --> D[(PostgreSQL<br>SQLAlchemy 2 · Alembic)]
    A --> L{LLM layer}
    L -->|demo mode| R[Recorded responses<br>JSON files in the repo]
    L -->|API key set| G[Gemini API /<br>OpenAI-compatible API]
    L -->|no model| B[Rules baseline<br>regex + labels]
```

```mermaid
sequenceDiagram
    actor R as Reviewer
    participant W as Web app
    participant A as API
    participant M as Model (recorded or live)
    R->>W: upload PDF / process a sample
    W->>A: POST /api/documents
    A->>A: read the PDF text, classify (invoice / credit note)
    A->>M: template fields as a JSON schema + document text
    M-->>A: extractedFields + fieldConfidence
    A->>A: normalize, check rules and duplicates, score confidence
    alt confident and no rule issues
        A->>A: auto-approve, path: post_to_erp → invoice_booked
    else
        A->>A: create a review task
        R->>W: correct fields, approve or reject
        W->>A: POST /api/review-tasks/{id}/complete
    end
    A-->>W: document with fields, issues, path through the BPMN model
```

### Domain rules

| Rule | Check | Effect |
|---|---|---|
| `required` | a required field is null | field confidence 0 |
| `format` | date, number, ISO 4217 currency, VAT ID pattern per country | field confidence ≤ 0.3 |
| `checksum` | IBAN mod-97 | field confidence ≤ 0.3 |
| `totals` | \|net + VAT − total\| ≤ 0.02 | net, VAT and total ≤ 0.3 |
| `dates` | due date not before invoice date | due date ≤ 0.3 |
| `duplicate` | same supplier VAT ID and document number as an earlier, not rejected document | number ≤ 0.3 |

Document confidence = the minimum over required fields. A document goes **straight through** only if its confidence is
at or above the template's review threshold (0.80 by default) **and** no rule reported an issue; everything else
becomes a review task. The rules live in [`backend/app/domain.py`](backend/app/domain.py) as plain functions.

### Evaluation results

Recorded runs against the labelled set, the same rules and the 0.80 threshold as production
(cost = paid list price; the recordings were made on the free tier):

| Documents | Model | Prompt | Field accuracy | All fields right | Straight-through | Escaped errors | Avg / p95 latency | Cost per 1,000 docs |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Invoices (20) | Gemini 3.5 Flash-Lite | `v2-field-prompts` | **100.0%** | 100% | 85% | 0% | 3.0 s / 6.2 s | $1.05 |
| Invoices (20) | Gemini 3.1 Flash-Lite | `v2-field-prompts` | 99.1% | 95% | 85% | 0% | 1.8 s / 2.8 s | **$0.68** |
| Invoices (20) | Gemini 3.5 Flash-Lite | `v1-basic` | 98.6% | 90% | 80% | 0% | 2.2 s / 5.2 s | $0.95 |
| Invoices (8 of 20) | Gemini 4 Hydrogen | `v2-field-prompts` | 100.0% | 100% | 88% | 0% | 23.1 s / 55.2 s | $8.72 |
| Invoices (20) | Rules baseline (no LLM) | — | 87.3% | 30% | 0% | 0% | — | $0 |
| Credit notes (4) | Gemini 3.5 Flash-Lite | `v2-field-prompts` | 100.0% | 100% | 100% | 0% | 4.4 s / 6.7 s | $0.72 |
| Credit notes (4) | Gemini 3.1 Flash-Lite | `v2-field-prompts` | 100.0% | 100% | 100% | 0% | 1.7 s / 2.3 s | $0.47 |
| Credit notes (4) | Gemini 3.5 Flash-Lite | `v1-basic` | 100.0% | 100% | 100% | 0% | 2.0 s / 4.5 s | $0.63 |
| Credit notes (4) | Rules baseline (no LLM) | — | 92.9% | 50% | 0% | 0% | — | $0 |

What the numbers say:

- **The prompt matters.** With field names only (`v1-basic`), the same model read the US date `11/05/2026` as 11 May
  and returned `13. November 2026` instead of an ISO date. The field prompts and output rules fixed both.
- **A cheaper model is nearly as good.** Gemini 3.1 Flash-Lite misses only that US date, at about two thirds of the
  cost and half the latency.
- **A bigger model buys nothing here.** Gemini 4 Hydrogen (a reasoning model) was right on the invoices recorded so
  far, but about eight times slower and eight times more expensive. Only 8 of 20 invoices are recorded yet; the others
  show as *caution* (not evaluated), like Camunda IDP's test case results.
- **Self-reported confidence doesn't help.** The model returned 1.0 for the wrong US date too. That invoice went to
  review only because the US supplier has no EU VAT ID, a required field — the escaped-error rate is 0% partly by luck.
  The next rule to add is a date plausibility check.
- **The rules baseline** finds most fields with regular expressions and labels, but gets all fields right on only
  30% of invoices. It reports a fixed confidence of 0.7, below the threshold, so every document goes to a person.

*Escaped errors* are documents that had at least one wrong field and still would have skipped review — the errors that
would reach the ERP. They matter more than accuracy alone.

## Tech stack

| Layer | Technology |
|---|---|
| API | FastAPI (async), Pydantic v2, SQLAlchemy 2 (async, asyncpg / aiosqlite), Alembic, PyJWT + bcrypt, httpx, pypdf |
| LLM | Gemini API with `responseJsonSchema`, any OpenAI-compatible API with `json_schema` (strict), recorded responses, rules baseline |
| Web | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, TanStack Query 5, bpmn-js 18, Recharts 3 |
| Process | BPMN 2.0 model for Camunda 8 (`zeebe:taskDefinition`, `zeebe:userTask`, FEEL conditions) |
| Tests | pytest + pytest-cov (85% gate), `httpx.MockTransport` for model APIs, Playwright end-to-end |
| Tooling | uv, Ruff, ESLint, Prettier, Docker, docker compose, GitHub Actions |
| Hosting (free) | Vercel (web, and the API as a Python function in Frankfurt), Neon PostgreSQL (Frankfurt) |

## API overview

Full reference: [Swagger UI](https://invoice-idp-studio-api.vercel.app/docs). Every route except login and health needs
a bearer token.

| Method | Path | Role | Purpose |
|---|---|---|---|
| `POST` | `/api/auth/login` | — | OAuth2 password form, returns a JWT |
| `GET` | `/api/auth/me` | any | current user |
| `GET` / `POST` | `/api/documents` | any | list documents (filter by status, paged) / upload a PDF (max 4 MB) |
| `GET` | `/api/documents/{id}` · `/file` | any | fields, issues, extractions, review task, path · the PDF |
| `POST` | `/api/documents/{id}/extractions` | builder | run another model or prompt on the same document |
| `POST` | `/api/documents/{id}/test-case` | builder | save a reviewed document as a labelled test case |
| `GET` / `POST` | `/api/samples` · `/api/samples/{file}/process` | any | sample mailbox |
| `GET` | `/api/review-tasks` · `/{id}` | any | open and completed review tasks |
| `POST` | `/api/review-tasks/{id}/complete` | reviewer | corrected fields + approve or reject |
| `GET` / `POST` | `/api/templates` · `/{id}` · `/{id}/versions` | any / builder | templates, versions, publish a new version |
| `GET` | `/api/models` · `/api/prompt-variants` | any | models with prices and availability, prompt styles |
| `GET` / `POST` | `/api/evals` · `/{id}` | any / builder | eval runs, run an evaluation |
| `GET` | `/api/stats` · `/health` | any / — | inbox KPIs · health check |

## CI and deployment

```mermaid
flowchart LR
    P[push / pull request] --> B[Backend<br>Ruff · alembic upgrade + check<br>pytest on PostgreSQL 16]
    P --> F[Frontend<br>ESLint · tsc · Prettier · next build]
    B --> E[End-to-end<br>Playwright against<br>API + web app]
    F --> E
    P --> K[Docker<br>docker compose build]
    M[push to main] --> V[Vercel deploys<br>web + API]
    M --> S[Demo database workflow<br>migrations + seed on Neon]
    N[every night 02:30 UTC] --> S
```

<details>
<summary><h2 id="run-locally">Run locally</h2></summary>

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 20+. No database server or API key needed:
locally the API uses SQLite and the recorded responses.

```bash
# API: http://localhost:8000/docs
cd backend
uv sync
AUTO_CREATE_TABLES=true SEED_DEMO_DATA=true uv run uvicorn app.main:app --reload

# Web app: http://localhost:3000
cd frontend
npm install
npm run dev
```

Tests:

```bash
cd backend && uv run pytest                      # unit + API tests with coverage
cd backend && uv run ruff check . && uv run ruff format --check .
cd frontend && npm run lint && npm run typecheck
cd frontend && npm run build && npx playwright test   # starts the API on a fresh SQLite database
```

Full stack with PostgreSQL: `docker compose up --build`.

Record new model responses (needs `GEMINI_API_KEY` in `backend/.env`; the free tier is enough):

```bash
cd backend
uv run python scripts/record_responses.py --list-models
uv run python scripts/record_responses.py --model gemini-3.5-flash-lite --prompt v2-field-prompts
```

The script is resumable and waits on rate limits. Regenerate the sample PDFs and labels with
`uv run python scripts/generate_samples.py`.

</details>

## Design decisions

- **Rules next to the model.** The model reports a confidence of 1.0 for almost every field, also when it is wrong. A
  model's self-reported confidence is a starting point, not a decision. Deterministic rules are cheap, explainable and
  catch exactly the mistakes language models make: arithmetic, swapped IDs, a mistyped IBAN.
- **Minimum, not average.** One wrong total makes the whole invoice wrong; an average would hide it.
- **Escaped errors as the main metric.** Accuracy says how often the model is right; escaped errors say how often a
  wrong document reaches the ERP. The threshold what-if turns that into a decision with data.
- **Recorded responses.** Replaying real answers keyed by the PDF's SHA-256 makes the demo free and reproducible, keeps
  the original latency and token counts, and keeps CI away from external APIs. The trade-off: a new schema or prompt
  needs a new recording — which is what the bench is for.
- **The BPMN model is the source of the path.** The backend runs the steps itself and records element IDs from the
  model; `tests/test_bpmn.py` parses the XML and checks every recorded path follows real sequence flows. The same file
  deploys to Camunda 8, where `idp-classify`, `idp-extract` and `idp-validate` would be job workers.
- **Versioned templates.** Publishing never edits a version in place, so every extraction and eval run can be traced to
  the exact fields, prompt and threshold it used.

### Bugs worth telling

- **OpenTelemetry broke every request.** `opentelemetry-api` 1.46 moved its logs module, FastAPI 0.165 still expected
  the old layout, and every request crashed. The first test run showed it; the fix is a pinned upper bound in
  `pyproject.toml` with a comment saying when to remove it.
- **The approve button that didn't navigate.** The end-to-end test caught that approving a review task left the user
  on the task. After the mutation, the task query refetched as *completed*, the form unmounted, and React Query never
  ran the component's per-call `onSuccess`. Fixed by awaiting `mutateAsync` and navigating afterwards.
- **An empty JWT secret in production.** The first live login returned 500: `HMAC key must not be empty`. The secret
  was missing from the deployment's environment. Since then every deploy ends with a smoke test: health, login through
  the API and a CORS preflight.

## Roadmap

- [x] Extraction templates with versions, structured outputs, rules, review tasks
- [x] Evaluation bench with escaped errors, cost per 1,000 documents and the threshold what-if
- [x] BPMN view, demo mode, tests, CI, live demo
- [ ] Line items (array in the schema + rule: sum of lines = net amount)
- [ ] Classification with an LLM classification template instead of keywords
- [ ] Confidence calibration per field from eval data
- [ ] Run the process on Camunda 8 with job workers and a Tasklist user task
- [ ] More providers behind the same interface (Bedrock, Azure AI Foundry, Vertex AI)

---

<div align="center">

Built by **Vladimir Milivojevic** · [GitHub](https://github.com/vladimirmilivojevic-creator) · MIT License<br>
<sub>An independent project, not affiliated with Camunda. The sample company, suppliers and documents are fictional.</sub>

</div>
