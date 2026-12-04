"""Unit tests for the pure business rules."""

import pytest

from app import domain
from app.domain import Issue

INVOICE = [
    {"name": "invoiceNumber", "type": "string", "required": True, "prompt": "n"},
    {"name": "invoiceDate", "type": "date", "required": True, "prompt": "d"},
    {"name": "dueDate", "type": "date", "required": False, "prompt": "d"},
    {"name": "supplierVatId", "type": "vatId", "required": True, "prompt": "v"},
    {"name": "iban", "type": "iban", "required": False, "prompt": "i"},
    {"name": "currency", "type": "currency", "required": True, "prompt": "c"},
    {"name": "netAmount", "type": "number", "required": True, "prompt": "a"},
    {"name": "vatAmount", "type": "number", "required": True, "prompt": "a"},
    {"name": "totalAmount", "type": "number", "required": True, "prompt": "a"},
]
GOOD = {
    "invoiceNumber": "RE-1",
    "invoiceDate": "2026-11-03",
    "dueDate": "2026-12-03",
    "supplierVatId": "DE812334556",
    "iban": "DE89370400440532013000",
    "currency": "EUR",
    "netAmount": 100.0,
    "vatAmount": 19.0,
    "totalAmount": 119.0,
}


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-11-03", "2026-11-03"),
        ("03.11.2026", "2026-11-03"),
        ("03/11/2026", "2026-11-03"),
        ("3 November 2026", "2026-11-03"),
        ("November 3, 2026", "2026-11-03"),
        ("next Tuesday", None),
        (None, None),
    ],
)
def test_parse_date(raw, expected):
    assert domain.parse_date(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (1234.5, 1234.5),
        ("1,234.56", 1234.56),
        ("1.234,56", 1234.56),
        ("1 234,56", 1234.56),
        ("-1.190,00 EUR", -1190.0),
        ("1,234", 1234.0),
        ("12,5", 12.5),
        ("n/a", None),
        (True, None),
    ],
)
def test_parse_amount(raw, expected):
    assert domain.parse_amount(raw) == expected


def test_normalize_value_by_type():
    assert domain.normalize_value("number", "-1.190,00") == 1190.0  # amounts are stored positive
    assert domain.normalize_value("iban", "de89 3704 0044 0532 0130 00") == "DE89370400440532013000"
    assert domain.normalize_value("vatId", "DE 812 334 556") == "DE812334556"
    assert domain.normalize_value("currency", "€") == "EUR"
    assert domain.normalize_value("date", "03.11.2026") == "2026-11-03"
    assert domain.normalize_value("date", "soon") == "soon"
    assert domain.normalize_value("string", "  Elbstrand   GmbH ") == "Elbstrand GmbH"
    assert domain.normalize_value("string", "null") is None
    assert domain.normalize_value("number", "abc") == "abc"


def test_values_match():
    assert domain.values_match("string", "Elbstrand Office Supply GmbH", "elbstrand office supply GmbH.")
    assert domain.values_match("number", 119.0, 119.004)
    assert not domain.values_match("number", 119.0, 119.05)
    assert not domain.values_match("number", 119.0, "119")
    assert domain.values_match("date", "2026-11-03", "03.11.2026")
    assert domain.values_match("string", None, None)
    assert not domain.values_match("string", None, "x")


def test_iban_and_vat_id():
    assert domain.iban_is_valid("DE89 3704 0044 0532 0130 00")
    assert not domain.iban_is_valid("DE89370400440532013001")  # one digit off
    assert not domain.iban_is_valid("not an iban")
    assert domain.vat_id_is_valid("ATU68241357")
    assert domain.vat_id_is_valid("NL853207164B01")
    assert not domain.vat_id_is_valid("DE12345")
    assert domain.vat_id_is_valid("XY123456")  # unknown country: generic format


def test_check_fields_accepts_a_good_invoice():
    assert domain.check_fields(GOOD, INVOICE) == []


def test_check_fields_finds_each_rule():
    bad = dict(
        GOOD,
        invoiceNumber=None,
        invoiceDate="later",
        dueDate="2026-10-01",
        currency="EURO",
        iban="DE89370400440532013001",
        supplierVatId="DE1",
        totalAmount=120.0,
    )
    rules = {(i.field, i.rule) for i in domain.check_fields(bad, INVOICE)}
    assert ("invoiceNumber", "required") in rules
    assert ("invoiceDate", "format") in rules
    assert ("currency", "format") in rules
    assert ("iban", "checksum") in rules
    assert ("supplierVatId", "format") in rules
    assert ("totalAmount", "totals") in rules and ("netAmount", "totals") in rules

    late = domain.check_fields(dict(GOOD, dueDate="2026-10-01"), INVOICE)
    assert [i.rule for i in late] == ["dates"]
    assert [i.rule for i in domain.check_fields(dict(GOOD, netAmount="lots"), INVOICE)] == ["format"]


def test_confidence_rules_overrule_the_model():
    issues = [Issue("iban", "checksum", "bad")]
    values = dict(GOOD, dueDate=None)
    confidence = domain.field_confidence(dict.fromkeys(GOOD, 0.99), values, INVOICE, issues)
    assert confidence["iban"] == domain.RULE_FAILURE_CONFIDENCE_CAP
    assert confidence["invoiceNumber"] == 0.99
    # dueDate is optional, so a null keeps the model's confidence
    assert confidence["dueDate"] == 0.99
    # iban is optional, so the document confidence comes from the required fields
    assert domain.document_confidence(confidence, INVOICE) == 0.99

    missing = domain.field_confidence({"invoiceNumber": 1.5}, {"invoiceNumber": None}, INVOICE[:1], [])
    assert missing == {"invoiceNumber": 0.0}
    assert domain.document_confidence({}, []) == 0.0


def test_needs_review():
    assert domain.needs_review(0.95, 0.8, []) == []
    reasons = domain.needs_review(0.5, 0.8, [Issue("iban", "checksum", "bad")])
    assert reasons[0].startswith("confidence 0.50")
    assert reasons[1] == "checksum: bad"


def test_classify_and_dedupe():
    assert domain.classify_text("GUTSCHRIFT Nr. 1") == "credit_note"
    assert domain.classify_text("Credit memo") == "credit_note"
    assert domain.classify_text("INVOICE") == "invoice"
    assert domain.dedupe_key("invoice", GOOD) == "invoice|DE812334556|RE1"
    assert domain.dedupe_key("invoice", dict(GOOD, invoiceNumber=None)) is None
    assert domain.dedupe_key("receipt", GOOD) is None
