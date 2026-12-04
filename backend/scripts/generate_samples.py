"""Generate the labelled sample set: synthetic supplier invoices and credit notes as PDFs.

Every document is addressed to the fictional customer Nordhafen Logistik GmbH (Hamburg).
The documents are built to contain the traps real accounts-payable teams see:
the customer's own VAT ID next to the supplier's, order and delivery-note numbers next to
the invoice number, German/French number formats, US dates, reverse charge, mixed VAT rates,
a wrong total, an IBAN typo, a resent duplicate and a two-page invoice.

The ground truth (what is printed on each document) is written to app/samples/labels.json.

Run once:  uv run python scripts/generate_samples.py
"""

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from fpdf import FPDF

OUT_DIR = Path(__file__).resolve().parent.parent / "app" / "samples"

CUSTOMER = [
    "Nordhafen Logistik GmbH",
    "Accounts Payable",
    "Am Sandtorkai 12",
    "20457 Hamburg, Germany",
]
CUSTOMER_VAT = "DE298765431"  # a distractor: the customer's VAT ID is on every invoice


# ---------------------------------------------------------------- formatting helpers


def iban_with_checksum(country: str, bban: str) -> str:
    rearranged = bban + country + "00"
    digits = "".join(str(int(ch, 36)) for ch in rearranged)
    check = 98 - int(digits) % 97
    return f"{country}{check:02d}{bban}"


def group4(text: str) -> str:
    return " ".join(text[i : i + 4] for i in range(0, len(text), 4))


def money(amount: float, style: str) -> str:
    whole, cents = f"{abs(amount):,.2f}".split(".")
    sign = "-" if amount < 0 else ""
    if style == "en":
        return f"{sign}{whole}.{cents}"
    if style == "de":
        return f"{sign}{whole.replace(',', '.')},{cents}"
    if style == "fr":
        return f"{sign}{whole.replace(',', ' ')},{cents}"
    return f"{sign}{abs(amount):.2f}"


MONTHS_EN = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
MONTHS_DE = [
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
]


def fmt_date(d: date, style: str) -> str:
    return {
        "iso": d.isoformat(),
        "de": d.strftime("%d.%m.%Y"),
        "fr": d.strftime("%d/%m/%Y"),
        "us": d.strftime("%m/%d/%Y"),
        "long_en": f"{d.day} {MONTHS_EN[d.month - 1]} {d.year}",
        "long_de": f"{d.day}. {MONTHS_DE[d.month - 1]} {d.year}",
    }[style]


LABELS = {
    "en": {
        "title": "INVOICE",
        "number": "Invoice No.",
        "date": "Invoice date",
        "due": "Due date",
        "po": "PO number",
        "customer_no": "Customer No.",
        "delivery": "Delivery note",
        "order": "Order No.",
        "net": "Subtotal (net)",
        "vat": "VAT",
        "total": "Total due",
        "desc": "Description",
        "qty": "Qty",
        "price": "Unit price",
        "amount": "Amount",
        "bank": "Bank details",
        "vat_id": "VAT ID",
        "bill_to": "Bill to",
        "page": "Page",
    },
    "de": {
        "title": "RECHNUNG",
        "number": "Rechnungsnummer",
        "date": "Rechnungsdatum",
        "due": "Zahlbar bis",
        "po": "Ihre Bestellnummer",
        "customer_no": "Kundennummer",
        "delivery": "Lieferschein-Nr.",
        "order": "Auftragsnummer",
        "net": "Summe netto",
        "vat": "zzgl. USt.",
        "total": "Gesamtbetrag",
        "desc": "Bezeichnung",
        "qty": "Menge",
        "price": "Einzelpreis",
        "amount": "Betrag",
        "bank": "Bankverbindung",
        "vat_id": "USt-IdNr.",
        "bill_to": "Rechnungsempfänger",
        "page": "Seite",
    },
    "fr": {
        "title": "FACTURE",
        "number": "Facture n°",
        "date": "Date de facture",
        "due": "Date d'échéance",
        "po": "Bon de commande",
        "customer_no": "N° client",
        "delivery": "Bon de livraison",
        "order": "Commande",
        "net": "Total HT",
        "vat": "TVA",
        "total": "Total TTC",
        "desc": "Désignation",
        "qty": "Qté",
        "price": "Prix unitaire",
        "amount": "Montant",
        "bank": "Coordonnées bancaires",
        "vat_id": "N° TVA",
        "bill_to": "Facturé à",
        "page": "Page",
    },
    "nl": {
        "title": "FACTUUR",
        "number": "Factuurnummer",
        "date": "Factuurdatum",
        "due": "Vervaldatum",
        "po": "Inkoopordernummer",
        "customer_no": "Klantnummer",
        "delivery": "Pakbon",
        "order": "Order",
        "net": "Subtotaal",
        "vat": "BTW",
        "total": "Totaal te betalen",
        "desc": "Omschrijving",
        "qty": "Aantal",
        "price": "Prijs",
        "amount": "Bedrag",
        "bank": "Bankgegevens",
        "vat_id": "BTW-nummer",
        "bill_to": "Factuuradres",
        "page": "Pagina",
    },
}


# ---------------------------------------------------------------- document specs


@dataclass
class Line:
    description: str
    qty: float
    unit_price: float
    vat_rate: float


@dataclass
class Supplier:
    name: str
    address: list[str]
    vat_id: str | None
    iban: str | None
    bic: str | None = None
    vat_printed: str | None = None  # how the VAT ID is printed, if different (e.g. with spaces)


@dataclass
class Doc:
    file: str
    kind: str  # "invoice" | "credit_note"
    lang: str
    layout: str  # "classic" | "letter" | "table" | "compact"
    supplier: Supplier
    number: str
    issued: date
    currency: str = "EUR"
    lines: list[Line] = field(default_factory=list)
    due: date | None = None
    payment_terms: str | None = None
    po: str | None = None
    date_style: str = "iso"
    money_style: str = "en"
    distractors: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    total_offset: float = 0.0  # a supplier calculation error printed on the document
    iban_printed: str | None = None  # a typo in the printed IBAN
    stamp: str | None = None
    original_invoice: str | None = None  # credit notes
    credit_amount: float | None = None
    negative_amount: bool = False


def de_iban(account: str) -> str:
    return iban_with_checksum("DE", "37040044" + account)


ELBSTRAND = Supplier(
    "Elbstrand Office Supply GmbH",
    ["Spaldingstraße 140", "20097 Hamburg"],
    "DE812334556",
    de_iban("0532013100"),
    "COBADEFFXXX",
    vat_printed="DE 812 334 556",
)
KRANICH = Supplier(
    "Kranich Tank & Flotte GmbH",
    ["Industriestraße 7", "28199 Bremen"],
    "DE276154093",
    de_iban("0611220400"),
    "COBADEFFXXX",
)
HAFENBLICK = Supplier(
    "Hafenblick Catering GmbH", ["Große Elbstraße 27", "22767 Hamburg"], "DE301447268", de_iban("0718830200")
)
POLDER = Supplier(
    "Polder Freight B.V.",
    ["Waalhaven Zuidzijde 21", "3089 JH Rotterdam, Netherlands"],
    "NL853207164B01",
    "NL91ABNA0417164300",
    "ABNANL2A",
)
LUMEN = Supplier(
    "Lumen Cloud Hosting Ltd",
    ["4 Grand Canal Quay", "Dublin 2, D02 X576, Ireland"],
    "IE9825613N",
    "IE29AIBK93115212345678",
    "AIBKIE2D",
)
CLOUDLINE = Supplier(
    "Cloudline Analytics Inc.", ["500 Howard Street, Suite 300", "San Francisco, CA 94105, USA"], None, None
)
DONAU = Supplier(
    "Donau Fuhrpark Service GmbH",
    ["Handelskai 94", "1200 Wien, Österreich"],
    "ATU68241357",
    "AT611904300234573201",
    "BKAUATWW",
)
MOREAU = Supplier(
    "Atelier Moreau SARL",
    ["18 rue de la Logistique", "69007 Lyon, France"],
    "FR40303265045",
    "FR1420041010050500013M02606",
    "PSSTFRPPLYO",
)
VLTAVA = Supplier(
    "Vltava Packaging s.r.o.",
    ["Na Florenci 15", "110 00 Praha 1, Czech Republic"],
    "CZ27082440",
    "CZ6508000000192000145399",
    "GIBACZPX",
)
NORDLICHT = Supplier(
    "Nordlicht Gebäudereinigung GmbH", ["Wandsbeker Chaussee 58", "22089 Hamburg"], "DE287346159", de_iban("0822094100")
)
BRUECKNER = Supplier(
    "Brueckner Pallet Systems GmbH", ["Am Hafen 3", "21614 Buxtehude"], "DE314578902", de_iban("0935147700")
)
THAMES = Supplier(
    "Thames Gate Consulting Ltd",
    ["21 Bermondsey Street", "London SE1 2EG, United Kingdom"],
    "GB284917365",
    "GB29NWBK60161331926819",
    "NWBKGB2L",
)
SPEICHER = Supplier(
    "Hotel Speicherstadt Hamburg GmbH", ["Kehrwieder 5", "20457 Hamburg"], "DE299384712", de_iban("0447120900")
)
MAAS = Supplier(
    "Maaskant Container Services B.V.",
    ["Europaweg 875", "3199 LD Maasvlakte, Netherlands"],
    "NL860114327B01",
    iban_with_checksum("NL", "RABO0123456789"),
    "RABONL2U",
)


def typo(iban: str) -> str:
    """Change one digit near the end, which breaks the IBAN checksum."""
    last = iban[-3]
    return iban[:-3] + ("7" if last != "7" else "4") + iban[-2:]


D = date
DOCS: list[Doc] = [
    Doc(
        "inv-01-elbstrand.pdf",
        "invoice",
        "en",
        "classic",
        ELBSTRAND,
        "ES-2026-10417",
        D(2026, 11, 2),
        due=D(2026, 12, 2),
        po="PO-NH-7731",
        lines=[
            Line("Copy paper A4, 80 g, box of 5 reams", 12, 24.90, 0.19),
            Line("Toner cartridge TN-2420", 4, 58.50, 0.19),
            Line("Archive boxes, pack of 20", 6, 17.80, 0.19),
        ],
        distractors={"customer_no": "K-20931"},
    ),
    Doc(
        "inv-02-kranich.pdf",
        "invoice",
        "de",
        "letter",
        KRANICH,
        "RE-26-08812",
        D(2026, 11, 3),
        due=D(2026, 11, 17),
        date_style="de",
        money_style="de",
        lines=[
            Line("Diesel, Tankkarte 7004 (Oktober)", 1, 6348.20, 0.19),
            Line("AdBlue 10 l Kanister", 14, 18.90, 0.19),
            Line("Kartengebühr", 1, 25.00, 0.19),
        ],
        distractors={"customer_no": "4400172", "delivery": "LS-554120"},
    ),
    Doc(
        "inv-03-hafenblick.pdf",
        "invoice",
        "de",
        "classic",
        HAFENBLICK,
        "HB-2026-1187",
        D(2026, 11, 4),
        due=D(2026, 11, 18),
        date_style="de",
        money_style="de",
        po="NH-4471",
        lines=[
            Line("Mittagsbuffet Betriebsversammlung, 85 Personen", 85, 21.50, 0.07),
            Line("Getränke (Softdrinks, Kaffee)", 1, 312.00, 0.19),
            Line("Servicepersonal, 6 Std.", 2, 210.00, 0.19),
        ],
        notes=["Speisen 7 % USt., Getränke und Service 19 % USt."],
    ),
    Doc(
        "inv-04-polder.pdf",
        "invoice",
        "en",
        "table",
        POLDER,
        "PF-264409",
        D(2026, 11, 3),
        due=D(2026, 12, 3),
        date_style="long_en",
        po="PO-NH-7790",
        lines=[
            Line("FTL Rotterdam - Hamburg, 13.6 m trailer", 3, 1280.00, 0.0),
            Line("Waiting time Rotterdam terminal (hours)", 4, 65.00, 0.0),
            Line("Fuel surcharge", 1, 214.40, 0.0),
        ],
        notes=["VAT reverse charged: Article 196, Council Directive 2006/112/EC."],
        distractors={"order": "RTM-88213"},
    ),
    Doc(
        "inv-05-lumen.pdf",
        "invoice",
        "en",
        "compact",
        LUMEN,
        "LCH-INV-005521",
        D(2026, 11, 1),
        due=D(2026, 11, 15),
        date_style="long_en",
        lines=[
            Line("Managed Kubernetes cluster, 3 nodes (November)", 1, 1450.00, 0.0),
            Line("Object storage, 4 TB", 4, 38.00, 0.0),
            Line("Premium support", 1, 299.00, 0.0),
        ],
        notes=["Reverse charge - customer to account for VAT."],
    ),
    Doc(
        "inv-06-cloudline.pdf",
        "invoice",
        "en",
        "classic",
        CLOUDLINE,
        "CL-118204",
        D(2026, 11, 5),
        due=D(2026, 12, 5),
        currency="USD",
        date_style="us",
        lines=[Line("Cloudline Analytics Team plan, 25 seats (annual)", 25, 96.00, 0.0)],
        notes=["Payment by card or ACH. Sales tax not applicable for customers outside the US."],
    ),
    Doc(
        "inv-07-donau.pdf",
        "invoice",
        "de",
        "letter",
        DONAU,
        "2026/DF/0934",
        D(2026, 11, 6),
        due=D(2026, 12, 6),
        date_style="de",
        money_style="de",
        po="NH-4503",
        lines=[
            Line("Wartung Sattelzugmaschine W-12345K", 1, 1180.00, 0.20),
            Line("Bremsbeläge Hinterachse", 2, 214.60, 0.20),
            Line("Arbeitszeit Mechaniker (Std.)", 5.5, 96.00, 0.20),
        ],
        distractors={"customer_no": "AT-55817"},
    ),
    Doc(
        "inv-08-moreau.pdf",
        "invoice",
        "fr",
        "classic",
        MOREAU,
        "FA-2026-00318",
        D(2026, 11, 7),
        due=D(2026, 12, 7),
        date_style="fr",
        money_style="fr",
        lines=[
            Line("Housses de protection pour palettes", 400, 3.85, 0.20),
            Line("Étiquettes logistiques, rouleau de 1 000", 30, 22.40, 0.20),
        ],
        distractors={"customer_no": "C-0912"},
    ),
    Doc(
        "inv-09-vltava.pdf",
        "invoice",
        "en",
        "table",
        VLTAVA,
        "VP-26-11-0277",
        D(2026, 11, 9),
        due=D(2026, 12, 9),
        po="PO-NH-7802",
        date_style="de",
        lines=[
            Line("Corrugated boxes 600x400x400, double wall", 1500, 1.12, 0.0),
            Line("Stretch film 23 my, 500 mm", 48, 14.75, 0.0),
            Line("Edge protectors 35x35x1200", 600, 0.38, 0.0),
            Line("Pallet delivery Praha - Hamburg", 1, 390.00, 0.0),
        ],
        notes=["Intra-Community supply, reverse charge."],
    ),
    Doc(
        "inv-10-elbstrand.pdf",
        "invoice",
        "en",
        "classic",
        ELBSTRAND,
        "ES-2026-10588",
        D(2026, 11, 10),
        due=D(2026, 12, 10),
        po="PO-NH-7815",
        lines=[Line("Ergonomic office chair, model Hanse", 3, 289.00, 0.19), Line("Monitor arm, dual", 3, 74.90, 0.19)],
        distractors={"customer_no": "K-20931"},
    ),
    Doc(
        "inv-11-nordlicht.pdf",
        "invoice",
        "de",
        "classic",
        NORDLICHT,
        "NGR-11-2026-044",
        D(2026, 11, 10),
        due=D(2026, 11, 24),
        date_style="de",
        money_style="de",
        lines=[
            Line("Unterhaltsreinigung Lager Halle 3 (November)", 1, 2150.00, 0.19),
            Line("Glasreinigung Büroetage", 1, 480.00, 0.19),
        ],
        total_offset=10.00,
    ),  # printed total is 10.00 too high
    Doc(
        "inv-12-brueckner.pdf",
        "invoice",
        "en",
        "compact",
        BRUECKNER,
        "BPS-26-3301",
        D(2026, 11, 11),
        due=D(2026, 12, 11),
        po="PO-NH-7820",
        lines=[
            Line("Euro pallets EPAL 1, new", 200, 16.40, 0.19),
            Line("Delivery Buxtehude - Hamburg", 1, 95.00, 0.19),
        ],
        iban_printed=typo(BRUECKNER.iban),
    ),
    Doc(
        "inv-13-kranich.pdf",
        "invoice",
        "de",
        "table",
        KRANICH,
        "RE-26-09140",
        D(2026, 11, 12),
        due=D(2026, 11, 26),
        date_style="de",
        money_style="de",
        lines=[
            Line(f"Tankvorgang Station {s}, Karte 70{n:02d}", 1, a, 0.19)
            for n, (s, a) in enumerate(
                [
                    ("Bremen-Hemelingen", 412.30),
                    ("Hamburg-Billbrook", 388.15),
                    ("Hannover-Laatzen", 401.92),
                    ("Kassel-Ost", 356.44),
                    ("Würzburg", 422.10),
                    ("Nürnberg-Feucht", 398.75),
                    ("München-Freimann", 415.60),
                    ("Augsburg", 290.18),
                    ("Ulm-West", 377.21),
                    ("Stuttgart-Zuffenhausen", 402.66),
                    ("Karlsruhe", 366.09),
                    ("Mannheim", 391.47),
                    ("Frankfurt-Ost", 418.33),
                    ("Kassel-Nord", 344.80),
                    ("Göttingen", 375.12),
                    ("Hildesheim", 309.95),
                    ("Hamburg-Moorfleet", 433.40),
                    ("Bremen-Nord", 287.64),
                    ("Osnabrück", 362.58),
                    ("Münster", 341.27),
                    ("Dortmund-Ost", 405.89),
                    ("Köln-Eifeltor", 398.02),
                    ("Duisburg", 371.66),
                    ("Bremen-Hemelingen", 401.38),
                    ("Hamburg-Billbrook", 419.73),
                    ("Lübeck", 268.41),
                    ("Kiel", 255.30),
                    ("Flensburg", 301.17),
                ],
                start=1,
            )
        ],
        distractors={"customer_no": "4400172"},
    ),
    Doc(
        "inv-14-hafenblick.pdf",
        "invoice",
        "de",
        "letter",
        HAFENBLICK,
        "HB-2026-1203",
        D(2026, 11, 13),
        payment_terms="Zahlbar innerhalb von 30 Tagen nach Rechnungsdatum ohne Abzug.",
        date_style="long_de",
        money_style="de",
        lines=[
            Line("Frühstück Fahrerschulung, 24 Personen", 24, 14.50, 0.07),
            Line("Kaffee und Wasser", 1, 96.00, 0.19),
        ],
    ),
    Doc(
        "inv-15-elbstrand-copy.pdf",
        "invoice",
        "en",
        "compact",
        ELBSTRAND,
        "ES-2026-10588",
        D(2026, 11, 10),
        due=D(2026, 12, 10),
        po="PO-NH-7815",
        stamp="COPY - sent again on 20 Nov 2026",
        lines=[Line("Ergonomic office chair, model Hanse", 3, 289.00, 0.19), Line("Monitor arm, dual", 3, 74.90, 0.19)],
        distractors={"customer_no": "K-20931"},
    ),
    Doc(
        "inv-16-maaskant.pdf",
        "invoice",
        "en",
        "classic",
        MAAS,
        "INV/2026/0042",
        D(2026, 11, 14),
        due=D(2026, 12, 14),
        date_style="long_en",
        po="PO-NH-7841",
        lines=[Line("Container storage, 40 ft, 14 days", 2, 210.00, 0.0), Line("Lift on / lift off", 4, 55.00, 0.0)],
        distractors={"order": "SO-2026-0042"},
        notes=["VAT reverse charged (BTW verlegd)."],
    ),
    Doc(
        "inv-17-polder-nl.pdf",
        "invoice",
        "nl",
        "classic",
        POLDER,
        "PF-264511",
        D(2026, 11, 16),
        due=D(2026, 11, 30),
        date_style="de",
        money_style="de",
        lines=[
            Line("Groupage Rotterdam - Hamburg, 6 pallets", 6, 118.00, 0.0),
            Line("Laadklep toeslag", 1, 45.00, 0.0),
        ],
        notes=["BTW verlegd naar afnemer."],
    ),
    Doc(
        "inv-18-thames.pdf",
        "invoice",
        "en",
        "letter",
        THAMES,
        "TGC-0172",
        D(2026, 11, 17),
        due=D(2026, 12, 17),
        currency="GBP",
        date_style="long_en",
        lines=[
            Line("Customs process review workshop (2 days)", 2, 1650.00, 0.0),
            Line("Travel expenses", 1, 412.60, 0.0),
        ],
        notes=["Outside the scope of UK VAT - reverse charge applies."],
    ),
    Doc(
        "inv-19-speicherstadt.pdf",
        "invoice",
        "de",
        "compact",
        SPEICHER,
        "H-77120",
        D(2026, 11, 18),
        due=D(2026, 11, 18),
        date_style="de",
        money_style="de",
        lines=[
            Line("Übernachtung Einzelzimmer, 2 Nächte", 2, 129.00, 0.07),
            Line("Frühstück", 2, 22.00, 0.19),
            Line("Parkplatz", 2, 18.00, 0.19),
        ],
        notes=["Bereits bezahlt per Kreditkarte."],
    ),
    Doc(
        "inv-20-vltava.pdf",
        "invoice",
        "en",
        "table",
        VLTAVA,
        "VP-26-11-0301",
        D(2026, 11, 19),
        due=D(2026, 12, 19),
        po="4500012345",
        date_style="de",
        lines=[
            Line("Corrugated boxes 400x300x300", 2000, 0.84, 0.0),
            Line("Packing tape, printed, 66 m", 120, 2.95, 0.0),
        ],
        notes=["Early payment: 2 % discount if paid within 10 days.", "Intra-Community supply, reverse charge."],
    ),
    # credit notes
    Doc(
        "cn-01-elbstrand.pdf",
        "credit_note",
        "en",
        "classic",
        ELBSTRAND,
        "ES-CN-2026-0091",
        D(2026, 11, 12),
        original_invoice="ES-2026-10417",
        credit_amount=139.28,
        notes=["Reason: returned goods (2 toner cartridges)."],
    ),
    Doc(
        "cn-02-kranich.pdf",
        "credit_note",
        "de",
        "letter",
        KRANICH,
        "GS-26-00417",
        D(2026, 11, 14),
        original_invoice="RE-26-08812",
        credit_amount=1190.00,
        negative_amount=True,
        date_style="de",
        money_style="de",
        notes=["Grund: Preisdifferenz Diesel Oktober laut Rahmenvertrag."],
    ),
    Doc(
        "cn-03-lumen.pdf",
        "credit_note",
        "en",
        "compact",
        LUMEN,
        "LCH-CM-000318",
        D(2026, 11, 20),
        original_invoice="LCH-INV-005521",
        credit_amount=145.00,
        date_style="long_en",
        notes=["SLA service credit for the outage on 12 November 2026."],
    ),
    Doc(
        "cn-04-moreau.pdf",
        "credit_note",
        "fr",
        "classic",
        MOREAU,
        "AV-2026-0027",
        D(2026, 11, 21),
        original_invoice="FA-2026-00318",
        credit_amount=228.00,
        date_style="fr",
        money_style="fr",
        notes=["Motif : 50 housses endommagées à la livraison."],
    ),
]


# ---------------------------------------------------------------- totals and labels


def totals(doc: Doc) -> tuple[float, float, float, dict[float, float]]:
    net = round(sum(line.qty * line.unit_price for line in doc.lines), 2)
    by_rate: dict[float, float] = {}
    for line in doc.lines:
        by_rate[line.vat_rate] = by_rate.get(line.vat_rate, 0) + line.qty * line.unit_price
    vat_by_rate = {rate: round(base * rate, 2) for rate, base in by_rate.items()}
    vat = round(sum(vat_by_rate.values()), 2)
    return net, vat, round(net + vat + doc.total_offset, 2), vat_by_rate


def labels_for(doc: Doc) -> dict:
    if doc.kind == "credit_note":
        return {
            "creditNoteNumber": doc.number,
            "issueDate": doc.issued.isoformat(),
            "originalInvoiceNumber": doc.original_invoice,
            "supplierName": doc.supplier.name,
            "supplierVatId": doc.supplier.vat_id,
            "currency": doc.currency,
            "totalAmount": doc.credit_amount,
        }
    net, vat, total, _ = totals(doc)
    iban = doc.iban_printed or doc.supplier.iban
    return {
        "invoiceNumber": doc.number,
        "invoiceDate": doc.issued.isoformat(),
        "dueDate": doc.due.isoformat() if doc.due else None,
        "supplierName": doc.supplier.name,
        "supplierVatId": doc.supplier.vat_id,
        "iban": iban,
        "currency": doc.currency,
        "netAmount": net,
        "vatAmount": vat,
        "totalAmount": total,
        "purchaseOrderNumber": doc.po,
    }


# ---------------------------------------------------------------- PDF rendering


class InvoicePDF(FPDF):
    def __init__(self, doc: Doc):
        super().__init__(format="A4")
        self.doc = doc
        self.set_auto_page_break(auto=True, margin=22)
        self.set_margins(18, 16, 18)

    def footer(self):
        d, s = self.doc, self.doc.supplier
        lab = LABELS[d.lang]
        self.set_y(-18)
        self.set_font("Helvetica", size=7)
        self.set_text_color(110)
        parts = [s.name]
        if s.vat_id:
            parts.append(f"{lab['vat_id']}: {s.vat_printed or s.vat_id}")
        iban = d.iban_printed or s.iban
        if iban:
            parts.append(f"IBAN {group4(iban)}" + (f"  BIC {s.bic}" if s.bic else ""))
        self.cell(0, 4, "  |  ".join(parts), align="C", new_x="LMARGIN", new_y="NEXT")
        self.cell(0, 4, f"{lab['page']} {self.page_no()}/{{nb}}", align="C")
        self.set_text_color(0)


def text(pdf: FPDF, value: str, size: float = 9, bold: bool = False, h: float = 4.6, align: str = "L", w: float = 0):
    pdf.set_font("Helvetica", "B" if bold else "", size)
    pdf.cell(w, h, value, align=align, new_x="LMARGIN" if w == 0 else "RIGHT", new_y="NEXT" if w == 0 else "TOP")


def meta_rows(doc: Doc) -> list[tuple[str, str]]:
    lab = LABELS[doc.lang]
    if doc.kind == "credit_note":
        number_label = {"en": "Credit note No.", "de": "Gutschrift-Nr.", "fr": "Avoir n°"}[doc.lang]
        if doc.layout == "compact":
            number_label = "Memo No."
        ref_label = {"en": "Original invoice", "de": "zu Rechnung Nr.", "fr": "Facture d'origine"}[doc.lang]
        date_label = {"en": "Date", "de": "Datum", "fr": "Date"}[doc.lang]
        return [
            (number_label, doc.number),
            (date_label, fmt_date(doc.issued, doc.date_style)),
            (ref_label, doc.original_invoice or ""),
        ]
    rows = [(lab["number"], doc.number), (lab["date"], fmt_date(doc.issued, doc.date_style))]
    for key in ("order", "delivery", "customer_no"):
        if key in doc.distractors:
            rows.append((lab[key], doc.distractors[key]))
    if doc.po:
        rows.append((lab["po"], doc.po))
    if doc.due:
        rows.append((lab["due"], fmt_date(doc.due, doc.date_style)))
    return rows


def draw_parties(pdf: InvoicePDF):
    doc, s = pdf.doc, pdf.doc.supplier
    lab = LABELS[doc.lang]
    if doc.layout == "letter":
        # DIN 5008 style: small sender line above the customer address window
        pdf.set_font("Helvetica", size=7)
        pdf.cell(0, 4, f"{s.name} - {s.address[0]} - {s.address[1]}", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1)
        for i, line in enumerate(CUSTOMER):
            text(pdf, line, 10, bold=i == 0)
        text(pdf, f"{lab['vat_id']}: {CUSTOMER_VAT}", 8)
        pdf.ln(4)
        return
    top = pdf.get_y()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, s.name, new_x="LMARGIN", new_y="NEXT")
    for line in s.address:
        text(pdf, line, 9)
    if s.vat_id and doc.layout != "compact":
        text(pdf, f"{lab['vat_id']}: {s.vat_printed or s.vat_id}", 9)
    # customer block on the right
    pdf.set_xy(120, top + 2)
    pdf.set_font("Helvetica", "B", 8)
    pdf.cell(70, 4, lab["bill_to"].upper(), new_x="LEFT", new_y="NEXT")
    for i, line in enumerate(CUSTOMER):
        pdf.set_font("Helvetica", "B" if i == 0 else "", 9)
        pdf.cell(70, 4.6, line, new_x="LEFT", new_y="NEXT")
    pdf.set_font("Helvetica", size=9)
    pdf.cell(70, 4.6, f"{lab['vat_id']}: {CUSTOMER_VAT}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(6)


def title_text(doc: Doc) -> str:
    if doc.kind == "credit_note":
        if doc.layout == "compact":
            return "CREDIT MEMO"
        return {"en": "CREDIT NOTE", "de": "GUTSCHRIFT", "fr": "AVOIR"}[doc.lang]
    return LABELS[doc.lang]["title"]


def draw_meta(pdf: InvoicePDF):
    doc = pdf.doc
    pdf.set_font("Helvetica", "B", 18 if doc.layout != "compact" else 14)
    pdf.cell(0, 10, title_text(doc), new_x="LMARGIN", new_y="NEXT")
    if doc.stamp:
        pdf.set_text_color(200, 30, 30)
        text(pdf, doc.stamp, 11, bold=True, h=6)
        pdf.set_text_color(0)
    rows = meta_rows(doc)
    if doc.layout == "table":
        # labels in one row, values below
        width = (pdf.w - 36) / len(rows)
        pdf.set_fill_color(235, 238, 243)
        pdf.set_font("Helvetica", "B", 8)
        for label, _ in rows:
            pdf.cell(width, 6, label, border=1, fill=True)
        pdf.ln()
        pdf.set_font("Helvetica", size=9)
        for _, value in rows:
            pdf.cell(width, 6, value, border=1)
        pdf.ln(9)
    else:
        for label, value in rows:
            pdf.set_font("Helvetica", size=9)
            pdf.cell(42, 5, f"{label}:")
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 5, value, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5)


def draw_lines(pdf: InvoicePDF):
    doc = pdf.doc
    lab = LABELS[doc.lang]
    widths = [92, 18, 32, 32]
    pdf.set_font("Helvetica", "B", 9)
    pdf.set_fill_color(235, 238, 243)
    for w, head, align in zip(widths, [lab["desc"], lab["qty"], lab["price"], lab["amount"]], "LRRR", strict=True):
        pdf.cell(w, 7, head, border="B", align=align, fill=doc.layout == "table")
    pdf.ln()
    pdf.set_font("Helvetica", size=9)
    for line in doc.lines:
        qty = f"{line.qty:g}" if doc.money_style == "en" else f"{line.qty:g}".replace(".", ",")
        values = [
            line.description,
            qty,
            money(line.unit_price, doc.money_style),
            money(line.qty * line.unit_price, doc.money_style),
        ]
        for w, value, align in zip(widths, values, "LRRR", strict=True):
            pdf.cell(w, 6, value, align=align)
        pdf.ln()
    pdf.ln(3)


def draw_totals(pdf: InvoicePDF):
    doc = pdf.doc
    lab = LABELS[doc.lang]
    net, _vat, total, vat_by_rate = totals(doc)
    cur = doc.currency
    rows: list[tuple[str, str, bool]] = [(lab["net"], f"{money(net, doc.money_style)} {cur}", False)]
    for rate, amount in sorted(vat_by_rate.items()):
        pct = f"{rate * 100:g}"
        if rate == 0:
            label = {"en": "VAT 0 % (reverse charge)", "de": "USt. 0 %", "fr": "TVA 0 %", "nl": "BTW verlegd"}[doc.lang]
        else:
            label = f"{lab['vat']} {pct} %" if doc.lang != "en" else f"VAT {pct}%"
        rows.append((label, f"{money(amount, doc.money_style)} {cur}", False))
    rows.append((lab["total"], f"{money(total, doc.money_style)} {cur}", True))
    for label, value, bold in rows:
        pdf.set_x(100)
        pdf.set_font("Helvetica", "B" if bold else "", 10 if bold else 9)
        pdf.cell(52, 6, label, align="R")
        pdf.cell(40, 6, value, align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)


def draw_credit_amount(pdf: InvoicePDF):
    doc = pdf.doc
    label = {"en": "Credit amount (incl. VAT)", "de": "Gutschriftsbetrag brutto", "fr": "Montant de l'avoir TTC"}[
        doc.lang
    ]
    if doc.layout == "compact":
        label = "Total credit"
    amount = -doc.credit_amount if doc.negative_amount else doc.credit_amount
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(60, 8, label)
    pdf.cell(0, 8, f"{money(amount, doc.money_style)} {doc.currency}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)


def draw_footer_text(pdf: InvoicePDF):
    doc, s = pdf.doc, pdf.doc.supplier
    lab = LABELS[doc.lang]
    for note in doc.notes:
        text(pdf, note, 9)
    if doc.payment_terms:
        text(pdf, doc.payment_terms, 9)
    iban = doc.iban_printed or s.iban
    if iban and doc.kind == "invoice":
        pdf.ln(2)
        text(pdf, lab["bank"], 9, bold=True)
        text(pdf, f"IBAN: {group4(iban)}" + (f"    BIC: {s.bic}" if s.bic else ""), 9)
    if doc.layout == "compact" and s.vat_id:
        text(pdf, f"{lab['vat_id']}: {s.vat_printed or s.vat_id}", 9)


def render(doc: Doc) -> bytes:
    pdf = InvoicePDF(doc)
    pdf.set_title(f"{title_text(doc).title()} {doc.number}")
    pdf.set_author(doc.supplier.name)
    pdf.add_page()
    draw_parties(pdf)
    draw_meta(pdf)
    if doc.kind == "credit_note":
        draw_credit_amount(pdf)
    else:
        draw_lines(pdf)
        draw_totals(pdf)
    draw_footer_text(pdf)
    return bytes(pdf.output())


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    labels = {}
    for doc in DOCS:
        (OUT_DIR / doc.file).write_bytes(render(doc))
        labels[doc.file] = {"docType": doc.kind, "expected": labels_for(doc)}
    (OUT_DIR / "labels.json").write_text(json.dumps(labels, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(DOCS)} documents to {OUT_DIR}")


if __name__ == "__main__":
    main()
