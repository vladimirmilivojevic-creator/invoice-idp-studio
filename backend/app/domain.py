"""Pure business rules: no database, no HTTP. Everything here is easy to unit test.

1. normalize what a model returned (dates, amounts, IBANs ...)
2. check it with deterministic rules (totals add up, IBAN checksum, VAT ID format ...)
3. turn model confidence + rule results into one document confidence
4. decide: book straight through, or send to a human review task
"""

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

# Element ids in frontend/public/bpmn/invoice-idp.bpmn. Every document records the ones it passed.
START = "invoice_received"
CLASSIFY = "classify_document"
EXTRACT = "extract_data"
VALIDATE = "validate_fields"
CONFIDENCE_GATEWAY = "confidence_gateway"
REVIEW = "review_extraction"
REVIEW_GATEWAY = "review_gateway"
MERGE = "merge_gateway"
POST_TO_ERP = "post_to_erp"
BOOKED = "invoice_booked"
REJECTED = "invoice_rejected"

PATH_TO_REVIEW = [START, CLASSIFY, EXTRACT, VALIDATE, CONFIDENCE_GATEWAY, REVIEW]
PATH_STRAIGHT_THROUGH = [START, CLASSIFY, EXTRACT, VALIDATE, CONFIDENCE_GATEWAY, MERGE, POST_TO_ERP, BOOKED]
PATH_AFTER_APPROVAL = [REVIEW_GATEWAY, MERGE, POST_TO_ERP, BOOKED]
PATH_AFTER_REJECTION = [REVIEW_GATEWAY, REJECTED]

# A field that breaks a rule cannot be more confident than this, whatever the model says.
RULE_FAILURE_CONFIDENCE_CAP = 0.3

CREDIT_NOTE_WORDS = ("credit note", "credit memo", "gutschrift", "avoir", "creditnota")

# Which fields identify a document, for the duplicate check (same supplier, same number).
DEDUPE_FIELDS = {"invoice": ("supplierVatId", "invoiceNumber"), "credit_note": ("supplierVatId", "creditNoteNumber")}

CURRENCIES = {"EUR", "USD", "GBP", "CHF", "CZK", "PLN", "SEK", "DKK", "NOK", "HUF", "RON", "RSD", "JPY", "CAD"}

VAT_ID_PATTERNS = {
    "AT": r"ATU\d{8}",
    "BE": r"BE[01]\d{9}",
    "CZ": r"CZ\d{8,10}",
    "DE": r"DE\d{9}",
    "DK": r"DK\d{8}",
    "ES": r"ES[0-9A-Z]\d{7}[0-9A-Z]",
    "FR": r"FR[0-9A-Z]{2}\d{9}",
    "GB": r"GB(\d{9}|\d{12})",
    "IE": r"IE\d{7}[A-Z]{1,2}|IE\d[A-Z+*]\d{5}[A-Z]",
    "IT": r"IT\d{11}",
    "NL": r"NL\d{9}B\d{2}",
    "PL": r"PL\d{10}",
}


@dataclass(frozen=True)
class Issue:
    field: str
    rule: str
    message: str

    def as_dict(self) -> dict[str, str]:
        return {"field": self.field, "rule": self.rule, "message": self.message}


# ------------------------------------------------------------------ normalization

_DATE_FORMATS = ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%Y/%m/%d")


def parse_date(value: Any) -> str | None:
    """Return an ISO date (YYYY-MM-DD) or None. Ambiguous 03/11/2026 is read day-first (European)."""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip().rstrip(".")
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def parse_amount(value: Any) -> float | None:
    """Accept 1234.5, "1,234.50", "1.234,50", "1 234,50", "-119.00 EUR". Return a float rounded to cents."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return round(float(value), 2)
    text = re.sub(r"[^\d,.\-]", "", str(value))
    if not re.search(r"\d", text):
        return None
    if "," in text and "." in text:
        # whichever separator comes last is the decimal separator
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        whole, _, decimals = text.rpartition(",")
        text = f"{whole.replace(',', '')}.{decimals}" if len(decimals) != 3 else text.replace(",", "")
    try:
        return round(float(text), 2)
    except ValueError:
        return None


def compact(value: Any) -> str:
    return re.sub(r"[\s.\-]", "", str(value)).upper()


def normalize_value(field_type: str, value: Any) -> Any:
    """Bring a raw model value into the canonical form for its field type. Unparseable values stay as text."""
    if value is None or (isinstance(value, str) and value.strip() in ("", "null", "None", "N/A")):
        return None
    if field_type == "date":
        return parse_date(value) or str(value).strip()
    if field_type == "number":
        amount = parse_amount(value)
        return abs(amount) if amount is not None else str(value).strip()
    if field_type in ("iban", "vatId"):
        return compact(value)
    if field_type == "currency":
        text = str(value).strip().upper()
        return {"€": "EUR", "$": "USD", "£": "GBP"}.get(text, text)
    return " ".join(str(value).split())


def _comparable_text(value: Any) -> str:
    return re.sub(r"[^\w]+", " ", str(value).casefold()).strip()


def values_match(field_type: str, expected: Any, actual: Any) -> bool:
    """Field-level comparison used by the evaluation bench."""
    if expected is None or actual is None:
        return expected is None and actual is None
    if field_type == "number":
        return isinstance(actual, int | float) and abs(float(expected) - float(actual)) <= 0.01
    if field_type == "string":
        return _comparable_text(expected) == _comparable_text(actual)
    return normalize_value(field_type, expected) == normalize_value(field_type, actual)


# ------------------------------------------------------------------ rules


def iban_is_valid(iban: str) -> bool:
    """ISO 13616 mod-97 check."""
    iban = compact(iban)
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
        return False
    rearranged = iban[4:] + iban[:4]
    return int("".join(str(int(ch, 36)) for ch in rearranged)) % 97 == 1


def vat_id_is_valid(vat_id: str) -> bool:
    vat_id = compact(vat_id)
    pattern = VAT_ID_PATTERNS.get(vat_id[:2], r"[A-Z]{2}[0-9A-Z]{2,13}")
    return re.fullmatch(pattern, vat_id) is not None


def check_fields(values: dict[str, Any], fields: list[dict[str, Any]]) -> list[Issue]:
    """Deterministic checks. Each failed check names the field it blames."""
    issues: list[Issue] = []
    for f in fields:
        name, value = f["name"], values.get(f["name"])
        if value is None:
            if f.get("required"):
                issues.append(Issue(name, "required", f"{name} is required but was not found"))
            continue
        kind = f["type"]
        if kind == "date" and parse_date(value) is None:
            issues.append(Issue(name, "format", f"{value!r} is not a valid date"))
        elif kind == "number" and not isinstance(value, int | float):
            issues.append(Issue(name, "format", f"{value!r} is not a number"))
        elif kind == "currency" and value not in CURRENCIES:
            issues.append(Issue(name, "format", f"{value!r} is not a known ISO 4217 currency"))
        elif kind == "iban" and not iban_is_valid(value):
            issues.append(Issue(name, "checksum", "IBAN checksum (mod 97) failed: a digit is probably wrong"))
        elif kind == "vatId" and not vat_id_is_valid(value):
            issues.append(Issue(name, "format", f"{value!r} does not look like a VAT ID for its country"))

    net, vat, total = (values.get(k) for k in ("netAmount", "vatAmount", "totalAmount"))
    if all(isinstance(v, int | float) for v in (net, vat, total)) and abs(net + vat - total) > 0.02:
        message = f"net {net:.2f} + VAT {vat:.2f} = {net + vat:.2f}, but total is {total:.2f}"
        issues += [Issue(k, "totals", message) for k in ("netAmount", "vatAmount", "totalAmount")]

    issued, due = parse_date(values.get("invoiceDate")), parse_date(values.get("dueDate"))
    if issued and due and due < issued:
        issues.append(Issue("dueDate", "dates", "due date is before the invoice date"))
    return issues


def dedupe_key(doc_type: str | None, values: dict[str, Any]) -> str | None:
    keys = DEDUPE_FIELDS.get(doc_type or "")
    if not keys or any(values.get(k) in (None, "") for k in keys):
        return None
    return "|".join([doc_type or ""] + [compact(values[k]) for k in keys])


# ------------------------------------------------------------------ confidence and routing


def field_confidence(
    model_confidence: dict[str, float], values: dict[str, Any], fields: list[dict[str, Any]], issues: list[Issue]
) -> dict[str, float]:
    """Start from the model's own confidence, then let the rules overrule it."""
    blamed = {issue.field for issue in issues}
    result: dict[str, float] = {}
    for f in fields:
        name = f["name"]
        confidence = min(max(float(model_confidence.get(name, 0.0) or 0.0), 0.0), 1.0)
        if values.get(name) is None and f.get("required"):
            confidence = 0.0
        if name in blamed:
            confidence = min(confidence, RULE_FAILURE_CONFIDENCE_CAP)
        result[name] = round(confidence, 3)
    return result


def document_confidence(confidences: dict[str, float], fields: list[dict[str, Any]]) -> float:
    """The weakest required field decides: one bad total makes the whole invoice uncertain."""
    required = [confidences[f["name"]] for f in fields if f.get("required") and f["name"] in confidences]
    pool = required or list(confidences.values())
    return round(min(pool), 3) if pool else 0.0


def needs_review(confidence: float, threshold: float, issues: list[Issue]) -> list[str]:
    """Reasons to send the document to a person. An empty list means it can be booked straight through."""
    reasons = sorted({f"{issue.rule}: {issue.message}" for issue in issues})
    if confidence < threshold:
        reasons.insert(0, f"confidence {confidence:.2f} is below the review threshold {threshold:.2f}")
    return reasons


def classify_text(text: str) -> str:
    """Pick the template by keywords. Cheap, explainable and good enough for two document types."""
    lowered = text.casefold()
    return "credit_note" if any(word in lowered for word in CREDIT_NOTE_WORDS) else "invoice"
