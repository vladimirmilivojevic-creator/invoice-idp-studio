"""JSON schema, prompts, parsing model answers and the rules baseline."""

import json

import pytest

from app.baseline import extract_with_rules
from app.extraction import build_prompt, json_schema, parse_output
from app.seed import CREDIT_NOTE_FIELDS, INVOICE_FIELDS
from app.services import read_pdf
from tests.conftest import sample_bytes


def test_json_schema_is_strict_and_nullable():
    schema = json_schema(INVOICE_FIELDS)
    fields = schema["properties"]["extractedFields"]
    assert fields["additionalProperties"] is False
    assert fields["required"] == [f["name"] for f in INVOICE_FIELDS]
    assert fields["properties"]["netAmount"]["type"] == ["number", "null"]
    assert fields["properties"]["invoiceNumber"]["type"] == ["string", "null"]
    assert "Not the order" in fields["properties"]["invoiceNumber"]["description"]
    assert schema["properties"]["fieldConfidence"]["properties"]["iban"]["maximum"] == 1


def test_prompt_variants():
    system, user = build_prompt("v1-basic", INVOICE_FIELDS, "TEXT")
    assert "invoiceNumber, invoiceDate" in user and "Nordhafen" not in system
    system, user = build_prompt("v2-field-prompts", INVOICE_FIELDS, "TEXT")
    assert "Nordhafen Logistik GmbH is the customer" in system
    assert "- dueDate (date): The payment due date" in user
    assert "<<<\nTEXT\n>>>" in user
    with pytest.raises(ValueError):
        build_prompt("v9", INVOICE_FIELDS, "TEXT")


def test_parse_output_normalizes_values():
    raw = {
        "extractedFields": {"invoiceDate": "03.11.2026", "netAmount": "1.234,50", "iban": "de89 3704"},
        "fieldConfidence": {"invoiceDate": 0.9, "netAmount": "high"},
    }
    values, confidence = parse_output(raw, INVOICE_FIELDS)
    assert values["invoiceDate"] == "2026-11-03"
    assert values["netAmount"] == 1234.5
    assert values["iban"] == "DE893704"
    assert values["invoiceNumber"] is None
    assert confidence["invoiceDate"] == 0.9
    assert confidence["netAmount"] == 0.0  # not a number
    assert confidence["iban"] == 0.0


def test_parse_output_accepts_json_text_with_fences():
    text = "```json\n" + json.dumps({"extractedFields": {"currency": "EUR"}, "fieldConfidence": {}}) + "\n```"
    values, _ = parse_output(text, INVOICE_FIELDS)
    assert values["currency"] == "EUR"


def test_rules_baseline_reads_a_simple_invoice():
    text, pages = read_pdf(sample_bytes("inv-01-elbstrand.pdf"))
    assert pages == 1
    values = extract_with_rules(text, INVOICE_FIELDS)["extractedFields"]
    assert values["invoiceNumber"] == "ES-2026-10417"
    assert values["supplierVatId"] == "DE812334556"
    assert values["totalAmount"] == 761.12


def test_rules_baseline_falls_for_the_customer_vat_id():
    text, _ = read_pdf(sample_bytes("inv-02-kranich.pdf"))
    output = extract_with_rules(text, INVOICE_FIELDS)
    assert output["extractedFields"]["supplierVatId"] == "DE298765431"  # Nordhafen's own VAT ID
    assert output["fieldConfidence"]["purchaseOrderNumber"] == 0.0


def test_rules_baseline_credit_note():
    text, _ = read_pdf(sample_bytes("cn-02-kranich.pdf"))
    values = extract_with_rules(text, CREDIT_NOTE_FIELDS)["extractedFields"]
    assert values["creditNoteNumber"] == "GS-26-00417"
    assert values["totalAmount"] == 1190.0
    assert values["originalInvoiceNumber"] == "RE-26-08812"
