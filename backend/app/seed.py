"""Deterministic demo data: users, templates, the labelled set, an inbox of processed invoices and eval runs.

python -m app.seed           # seed an empty database
python -m app.seed --reset   # drop everything and seed again (the nightly demo reset)
"""

import asyncio
import hashlib
import sys
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import llm
from app.config import settings
from app.db import Base, SessionLocal, engine, utcnow
from app.evals import run_eval
from app.models import Extraction, ReviewTask, Template, TemplateVersion, TestCase, User
from app.security import hash_password
from app.services import complete_review, create_document, load_labels, read_pdf

DEMO_PASSWORD = "demo1234"
USERS = [
    ("builder@nordhafen.example", "Lena Hartmann", "builder"),
    ("reviewer@nordhafen.example", "Jonas Weber", "reviewer"),
]

# The model the templates publish with. Chosen on the evaluation bench: the best accuracy per cost.
DEFAULT_MODEL = "gemini-3.5-flash-lite"

INVOICE_FIELDS = [
    {
        "name": "invoiceNumber",
        "type": "string",
        "required": True,
        "prompt": "The invoice number assigned by the supplier. Not the order, customer or delivery note number.",
    },
    {"name": "invoiceDate", "type": "date", "required": True, "prompt": "The date the invoice was issued."},
    {
        "name": "dueDate",
        "type": "date",
        "required": False,
        "prompt": "The payment due date, only if a date is printed. Do not calculate it from payment terms.",
    },
    {
        "name": "supplierName",
        "type": "string",
        "required": True,
        "prompt": "Legal name of the company that issued the invoice.",
    },
    {
        "name": "supplierVatId",
        "type": "vatId",
        "required": True,
        "prompt": "VAT ID of the supplier. Never the VAT ID of the customer, Nordhafen Logistik GmbH.",
    },
    {"name": "iban", "type": "iban", "required": False, "prompt": "IBAN of the supplier's bank account."},
    {"name": "currency", "type": "currency", "required": True, "prompt": "ISO 4217 currency code, e.g. EUR."},
    {"name": "netAmount", "type": "number", "required": True, "prompt": "Total amount before VAT."},
    {
        "name": "vatAmount",
        "type": "number",
        "required": True,
        "prompt": "Total VAT amount; the sum of all VAT rates. 0 for reverse charge.",
    },
    {"name": "totalAmount", "type": "number", "required": True, "prompt": "Gross amount to pay, including VAT."},
    {
        "name": "purchaseOrderNumber",
        "type": "string",
        "required": False,
        "prompt": "The customer's purchase order (PO) number, if printed.",
    },
]

CREDIT_NOTE_FIELDS = [
    {
        "name": "creditNoteNumber",
        "type": "string",
        "required": True,
        "prompt": "The number of the credit note (also called credit memo, Gutschrift or avoir).",
    },
    {"name": "issueDate", "type": "date", "required": True, "prompt": "The date the credit note was issued."},
    {
        "name": "originalInvoiceNumber",
        "type": "string",
        "required": False,
        "prompt": "The number of the invoice this credit note refers to.",
    },
    {
        "name": "supplierName",
        "type": "string",
        "required": True,
        "prompt": "Legal name of the company that issued the credit note.",
    },
    {
        "name": "supplierVatId",
        "type": "vatId",
        "required": True,
        "prompt": "VAT ID of the supplier. Never the VAT ID of the customer, Nordhafen Logistik GmbH.",
    },
    {"name": "currency", "type": "currency", "required": True, "prompt": "ISO 4217 currency code, e.g. EUR."},
    {
        "name": "totalAmount",
        "type": "number",
        "required": True,
        "prompt": "Total amount credited, including VAT, as a positive number.",
    },
]

# Processed into the inbox, in this order. The other samples stay available for "Process a sample".
INBOX = [
    "inv-01-elbstrand.pdf",
    "inv-02-kranich.pdf",
    "inv-03-hafenblick.pdf",
    "inv-04-polder.pdf",
    "inv-05-lumen.pdf",
    "inv-06-cloudline.pdf",
    "inv-07-donau.pdf",
    "inv-08-moreau.pdf",
    "inv-09-vltava.pdf",
    "inv-10-elbstrand.pdf",
    "inv-11-nordlicht.pdf",
    "inv-12-brueckner.pdf",
    "cn-01-elbstrand.pdf",
    "cn-02-kranich.pdf",
    "inv-15-elbstrand-copy.pdf",
    "inv-16-maaskant.pdf",
]
# Review tasks left open for the demo reviewer, and the decisions the seeded reviewer already took.
LEAVE_OPEN = {"inv-11-nordlicht.pdf", "inv-12-brueckner.pdf", "inv-15-elbstrand-copy.pdf"}
REVIEW_COMMENTS = {
    "inv-06-cloudline.pdf": "US supplier without an EU VAT ID. Checked with the AP lead: OK to book.",
}


async def seed_templates(db: AsyncSession, builder: User) -> dict[str, Template]:
    invoice = Template(
        doc_type="invoice",
        name="Supplier invoice",
        description="Incoming supplier invoices for accounts payable (EN, DE, FR, NL).",
    )
    credit = Template(
        doc_type="credit_note",
        name="Credit note",
        description="Credit notes and credit memos that refer to an earlier invoice.",
    )
    db.add_all([invoice, credit])
    await db.flush()
    db.add_all(
        [
            TemplateVersion(
                template_id=invoice.id,
                version=1,
                fields=INVOICE_FIELDS,
                model=DEFAULT_MODEL,
                prompt_variant="v1-basic",
                review_threshold=0.8,
                published_by_id=builder.id,
                note="First version: field names only.",
            ),
            TemplateVersion(
                template_id=invoice.id,
                version=2,
                fields=INVOICE_FIELDS,
                model=DEFAULT_MODEL,
                prompt_variant="v2-field-prompts",
                review_threshold=0.8,
                published_by_id=builder.id,
                note="Field prompts and output rules, after the eval bench showed a US date read "
                "day-first and a German date returned as printed instead of ISO.",
            ),
            TemplateVersion(
                template_id=credit.id,
                version=1,
                fields=CREDIT_NOTE_FIELDS,
                model=DEFAULT_MODEL,
                prompt_variant="v2-field-prompts",
                review_threshold=0.8,
                published_by_id=builder.id,
                note="Credit notes with field prompts.",
            ),
        ]
    )
    await db.flush()
    return {"invoice": invoice, "credit_note": credit}


async def seed_demo(db: AsyncSession) -> bool:
    """Seed an empty database. Returns False if there is data already."""
    if await db.scalar(select(func.count()).select_from(User)):
        return False

    users = [User(email=e, full_name=n, role=r, password_hash=hash_password(DEMO_PASSWORD)) for e, n, r in USERS]
    db.add_all(users)
    await db.flush()
    builder, reviewer = users
    templates = await seed_templates(db, builder)

    labels = load_labels()
    for filename, label in labels.items():
        content = (settings.samples_dir / filename).read_bytes()
        text, _ = read_pdf(content)
        db.add(
            TestCase(
                template_id=templates[label["docType"]].id,
                filename=filename,
                sha256=hashlib.sha256(content).hexdigest(),
                text=text,
                expected=label["expected"],
                source="labelled_set",
            )
        )
    await db.commit()

    # The inbox: documents arrived over the last few days.
    start = utcnow() - timedelta(days=4)
    for i, filename in enumerate(INBOX):
        arrived = start + timedelta(hours=5 * i)
        content = (settings.samples_dir / filename).read_bytes()
        document = await create_document(
            db, filename=filename, content=content, source="sample", user=reviewer, allow_live=False
        )
        document.created_at = arrived
        if document.completed_at:
            document.completed_at = arrived + timedelta(seconds=4)
        for extraction in (await db.scalars(select(Extraction).where(Extraction.document_id == document.id))).all():
            extraction.created_at = arrived
        task = await db.scalar(select(ReviewTask).where(ReviewTask.document_id == document.id))
        if task is not None:
            task.created_at = arrived
        await db.commit()

        if task is None or filename in LEAVE_OPEN:
            continue
        # The seeded reviewer corrects the fields to what is printed on the document, then approves.
        await complete_review(
            db, task, reviewer, "approved", labels[filename]["expected"], REVIEW_COMMENTS.get(filename, "")
        )
        task.completed_at = document.completed_at = arrived + timedelta(hours=2)
        await db.commit()

    # Evaluation runs for every recorded model + prompt, and the rules baseline.
    for template in templates.values():
        choices = [*llm.recorded_sets(), (llm.BASELINE, "none")]
        for model, prompt in choices:
            if model in llm.MODELS:
                try:
                    await run_eval(db, template, model, prompt, builder)
                except ValueError:
                    continue  # nothing recorded for this template's documents
    return True


async def reset_and_seed() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        await seed_demo(db)


async def main(reset: bool) -> None:  # pragma: no cover - command line entry point
    if reset:
        # keep the Alembic version table: drop_all/create_all only touch our own tables
        await reset_and_seed()
    else:
        async with SessionLocal() as db:
            print("Seeded demo data." if await seed_demo(db) else "Database already has data; nothing to do.")
    await engine.dispose()


if __name__ == "__main__":  # pragma: no cover
    asyncio.run(main("--reset" in sys.argv))
