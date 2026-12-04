"""A rules baseline: label lookups and regular expressions, no model.

It is the yardstick for the evaluation bench ("is the LLM worth its cost?") and the fallback
when no recorded response and no API key are available. It is deliberately simple, so it
shows the typical failures of template-free rules: it takes the first VAT ID on the page
(often the customer's), misses values printed below their label, and cannot read German
month names.
"""

import re
from typing import Any

from app.domain import parse_amount, parse_date

LABELS = {
    "invoiceNumber": [
        "invoice no",
        "invoice number",
        "invoice #",
        "rechnungsnummer",
        "rechnung nr",
        "facture n°",
        "factuurnummer",
    ],
    "creditNoteNumber": ["credit note no", "memo no", "gutschrift-nr", "avoir n°"],
    "invoiceDate": ["invoice date", "rechnungsdatum", "date de facture", "factuurdatum"],
    "issueDate": ["date", "datum"],
    "dueDate": ["due date", "zahlbar bis", "date d'échéance", "vervaldatum"],
    "purchaseOrderNumber": ["po number", "bestellnummer", "bon de commande", "inkoopordernummer"],
    "originalInvoiceNumber": ["original invoice", "zu rechnung nr", "facture d'origine"],
    "netAmount": ["subtotal", "summe netto", "total ht", "subtotaal", "net amount"],
    "totalAmount": [
        "total due",
        "gesamtbetrag",
        "total ttc",
        "totaal te betalen",
        "credit amount",
        "gutschriftsbetrag",
        "montant de l'avoir",
        "total credit",
    ],
}
AMOUNT = re.compile(r"-?\d{1,3}(?:[ .,]\d{3})*[.,]\d{2}(?!\d)")
VAT_ID = re.compile(r"\b(?:ATU\d{8}|[A-Z]{2}(?: ?\d){8,12}(?:B\d{2}|[A-Z]{1,2})?)\b")
VAT_ID_LABELS = ("vat id", "ust-idnr", "n° tva", "btw-nummer")
IBAN = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")
CURRENCY = re.compile(r"\b(EUR|USD|GBP|CHF|CZK|PLN)\b")
VAT_LINE = re.compile(r"\b(vat|ust|mwst|tva|btw)\b.*%", re.IGNORECASE)
FOUND_CONFIDENCE = 0.7


def value_after_label(lines: list[str], labels: list[str]) -> str | None:
    """Find "<label>: value" on one line and return the value."""
    for line in lines:
        lowered = line.casefold()
        for label in labels:
            if lowered.startswith(label) or f" {label}" in lowered:
                rest = line[lowered.index(label) + len(label) :].lstrip(" .:#")
                if rest:
                    return rest.strip()
    return None


def first_amount(text: str | None) -> float | None:
    if not text:
        return None
    match = AMOUNT.search(text)
    return parse_amount(match.group()) if match else None


def extract_with_rules(text: str, fields: list[dict[str, Any]]) -> dict[str, Any]:
    """Return the same shape as a model answer: extractedFields + fieldConfidence."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    found: dict[str, Any] = {}

    for name, labels in LABELS.items():
        raw = value_after_label(lines, labels)
        if raw is None:
            continue
        if name.endswith("Date"):
            found[name] = parse_date(raw)
        elif name.endswith("Amount"):
            found[name] = first_amount(raw)
        else:
            found[name] = raw.split()[0]

    if lines:
        found["supplierName"] = lines[0].split(" - ")[0]
    for line in lines:
        if any(label in line.casefold() for label in VAT_ID_LABELS) and (match := VAT_ID.search(line)):
            found["supplierVatId"] = match.group().replace(" ", "")
            break
    if match := IBAN.search(text):
        found["iban"] = match.group().replace(" ", "")
    if match := CURRENCY.search(text):
        found["currency"] = match.group()
    vat_lines = [line for line in lines if VAT_LINE.search(line) and "idnr" not in line.casefold()]
    if vat_lines:
        amounts = [first_amount(line) or 0.0 for line in vat_lines]
        found["vatAmount"] = round(sum(abs(a) for a in amounts), 2)
    for key in ("totalAmount", "netAmount"):
        if isinstance(found.get(key), float):
            found[key] = abs(found[key])

    names = [f["name"] for f in fields]
    values = {name: found.get(name) for name in names}
    confidence = {name: FOUND_CONFIDENCE if values[name] is not None else 0.0 for name in names}
    return {"extractedFields": values, "fieldConfidence": confidence}
