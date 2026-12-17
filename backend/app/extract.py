"""Evidence is keyed by field path. Row-level evidence applies to each cell."""

import re
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, Field

from .pages import InvalidFile as InvalidFile
from .pages import read_pages


class Party(BaseModel):
    name: str | None = None
    gstin: str | None = None


class Item(BaseModel):
    description: str
    quantity: Decimal | None
    unit: str | None
    unit_price: Decimal | None
    amount: Decimal | None


class Evidence(BaseModel):
    document_id: str
    page: int = Field(ge=1)
    bbox: list[float] | None
    anchor: str
    method: str


class Extraction(BaseModel):
    document_id: str
    document_type: str
    vendor: str | None = None
    invoice_number: str | None = None
    date: str | None = None
    currency: str | None = None
    seller: Party = Field(default_factory=Party)
    bill_to: Party = Field(default_factory=Party)
    consignee: Party = Field(default_factory=Party)
    manufacturer: Party = Field(default_factory=Party)
    gst_registrant: Party = Field(default_factory=Party)
    line_items: list[Item] = Field(default_factory=list)
    subtotal: Decimal | None = None
    tax: Decimal | None = None
    other_charges: Decimal | None = None
    total: Decimal | None = None
    referenced_document: str | None = None
    pages: list[dict]
    warnings: list[dict] = Field(default_factory=list)
    evidence: dict[str, Evidence] = Field(default_factory=dict)
    register_rows: list[dict] = Field(default_factory=list)
    reconciliation: dict = Field(default_factory=dict)


def decimal(value):
    if not value:
        return None
    return Decimal(value.replace(",", "").replace("(", "-").replace(")", ""))


num = r"[-(]?\d[\d,]*(?:\.\d+)?\)?"
money = r"(?:[A-Z]{3}\s+|[$₹€£]\s*)?(" + num + r")\s*$"
item = re.compile(
    r"^(.+?)\s+(?:\d{4,8}\s+)?("
    + num
    + r"|[A-Za-z]+)\s*([a-zA-Z]{0,6})\s+("
    + num
    + r")\s+(?:[\d.]+%\s+)?("
    + num
    + r")$",
    re.I,
)
tax_row = re.compile(
    r"^(\d+)\s+(.+?)\s+([a-z]{3} \d{4})\s+(.+?)\s+([A-Z0-9]{15}|Unregistered)\s+(.+?)\s+(\S+)\s+(\d+/\d+/\d+)\s+(\S+%)\s+("
    + num
    + r")\s+("
    + num
    + r")\s+("
    + num
    + r")$",
    re.I,
)


def proof(doc, p, l):
    return dict(
        document_id=doc,
        page=p["page"],
        bbox=l.get("bbox"),
        anchor=l["text"],
        method=l["method"],
    )


def columns(l):
    words = l.get("words", [])
    if len(words) < 2:
        return [l["text"]]
    gaps = [b["bbox"][0] - a["bbox"][2] for a, b in zip(words, words[1:])]
    if max(gaps) < 0.04:
        return [l["text"]]
    k = gaps.index(max(gaps)) + 1
    return [" ".join(a["text"] for a in group) for group in (words[:k], words[k:])]


def parse(pages, doc):
    top = pages[0]["transcription"][:500].lower()
    kind = next(
        (
            k
            for k, pat in [
                ("credit_note", "credit note"),
                ("register", "invoice register|tax line register"),
                ("registration", "gst registration|registrant profile"),
                ("agreement", "agreement|contract terms"),
                ("notice", "incident notice|service notice"),
                ("receiving_log", "receiving packet|receiving desk"),
                ("invoice", r"invoice|qty|supplier|taxable amount"),
            ]
            if re.search(pat, top)
        ),
        "other",
    )
    out = Extraction(document_id=doc, document_type=kind, pages=pages)

    def mark(path, ev):
        out.evidence[path] = Evidence.model_validate(ev)

    def put(path, value, ev):
        obj = out
        *parents, key = path.split(".")
        for parent in parents:
            obj = getattr(obj, parent)
        if getattr(obj, key) is None and value is not None:
            setattr(obj, key, value)
            mark(path, ev)

    def flag(code, msg, ev, **kw):
        mark("warnings." + str(len(out.warnings)), ev)
        out.warnings.append(dict(code=code, message=msg, evidence=ev, **kw))

    def reconcile(label, printed, expected, ev):
        expected = expected.quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        out.reconciliation[label] = dict(
            printed=str(printed),
            calculated=str(expected),
            difference=str(printed - expected),
        )
        if printed != expected:
            flag(
                "mismatch",
                label + " differs from calculated amount",
                ev,
                **out.reconciliation[label],
            )

    first = next(proof(doc, p, l) for p in pages for l in p["lines"])
    mark("document_type", first)
    charges = []
    taxes = []
    table = False
    header = None
    for p in out.pages:
        for review in p["review"]:
            flag(
                "needs_review",
                "Check unclear or handwritten region",
                proof(doc, p, review),
            )
        role = "gst_registrant" if kind == "registration" else "seller"
        for i, l in enumerate(p["lines"]):
            s = l["text"]
            ev = proof(doc, p, l)

            def find(pattern):
                return re.search(pattern, s, re.I)

            if kind == "register":
                if find(r"counterparty.*gstin"):
                    header = s
                row = tax_row.match(s)
                if row:
                    path = "register_rows." + str(len(out.register_rows))
                    mark(path, ev)
                    record = dict(
                        zip(
                            (
                                "row",
                                "section",
                                "period",
                                "party",
                                "gstin",
                                "place",
                                "number",
                                "date",
                                "rate",
                                "taxable",
                                "tax",
                                "gross",
                            ),
                            row.groups(),
                        )
                    )
                    if record["gstin"].lower() == "unregistered":
                        record["gstin"] = None
                    out.register_rows.append(dict(record, header=header, evidence=ev))
                continue
            if kind == "receiving_log":
                if find(r"description.*qty"):
                    header = s
                elif header and (
                    find(r"\s(?:\d+\??|[^\s]{1,3})\s+(accepted|review|count check)\b")
                    or "|" in s
                    and l["method"] == "handwritten"
                ):
                    mark("register_rows." + str(len(out.register_rows)), ev)
                    out.register_rows.append(
                        dict(header=header, text=s, evidence=ev, **l.get("cells", {}))
                    )
                if find(r"struck.out|not legible|illegible"):
                    flag(
                        "needs_review", "Inspect ambiguous mark. No value assigned.", ev
                    )
                continue
            if kind not in ("invoice", "credit_note", "registration"):
                continue
            if find(r"^(supplier|seller|billed from|vendor)\b"):
                role = "seller"
                if find(r"bill to") and i + 1 < len(p["lines"]):
                    nxt = p["lines"][i + 1]
                    split = columns(nxt)
                    if len(split) == 2:
                        for name, value in zip(["seller", "bill_to"], split):
                            put(name + ".name", value, proof(doc, p, nxt))
            if find(r"^(buyer|bill to)\b"):
                role = "bill_to"
            if find(r"^(consignee|ship to)\b"):
                role = "consignee"
            if m := find(
                r"^(?:legal name|name|supplier|vendor|seller|bill to|consignee)\s*:\s*(.+?)(?=\s+(?:Document no|Name:|GSTIN|Invoice no)|$)"
            ):
                put(role + ".name", m[1], ev)
            if m := find(r"^Name:\s*.+?\sName:\s*(.+)$"):
                put("consignee.name", m[1], ev)
            if m := find(
                r"\b(?:manufacturer|manufactured by)\s*:\s*(.+?)(?=\s+GSTIN|$)"
            ):
                put("manufacturer.name", m[1], ev)
                if s.lower().startswith("manufacturer"):
                    role = "manufacturer"
            if m := find(r"\bGSTIN(?: sample)?\s*[:#-]\s*([a-z0-9-]+)"):
                assigned = "manufacturer" if find(r"manufacturer.*gstin") else role
                put(assigned + ".gstin", m[1], ev)
                if l["method"] == "ocr":
                    flag("needs_review", "Verify OCR identifier against source", ev)
            if kind == "registration":
                continue
            if m := find(
                r"(?:document no\.?|^(?:tax )?invoice(?: number| no\.?| #)?|^credit note)\s*[:#]?\s*([a-z0-9/-]*\d[a-z0-9/-]*)\b|^([a-z0-9/-]*\d[a-z0-9/-]*)\s*\|"
            ):
                put("invoice_number", m[1] or m[2], ev)
            if m := find(r"original invoice(?: no\.?)?\s*:\s*([\w/-]+)"):
                if kind == "credit_note" or not find(r"PO\s*/"):
                    put("referenced_document", m[1], ev)
            if m := find(
                r"\b(\d{1,2}[ /.-](?:[a-z]{3,9}|\d{1,2})[ /.-]\d{2,4}|\d{4}-\d{2}-\d{2})\b"
            ):
                put("date", m[1], ev)
            if m := find(r"\b(INR|USD|EUR|GBP|AED|CAD|AUD|JPY|SGD)\b|₹"):
                put("currency", "INR" if m[0] == "₹" else m[0].upper(), ev)
            if find(
                r"(description|item|product|particulars).*(qty|quantity|rate|unit price|units|unit cost)"
            ):
                table = True
                header = s
                continue
            if find(
                r"^(page sub|tax and|sub.?total|net taxable|amount due|balance due|total|printed total|grand total|handling|freight)"
            ):
                table = False
            if m := find(r"^page sub.?total[^0-9]*([\d,]+\.\d{2})"):
                p["page_subtotal"] = str(decimal(m[1]))
                mark(f"pages.{p['page'] - 1}.page_subtotal", ev)
            if table and (m := item.match(s)):
                desc, q, u, price, amount = m.groups()
                if q.isalpha():
                    if not find(r"\d{4,8}\s+[A-Za-z]+\s"):
                        continue
                    q, u = None, None
                    flag("needs_review", "Quantity and unit unclear", ev)
                index = len(out.line_items)
                path = f"line_items.{index}"
                entry = Item(
                    description=desc,
                    quantity=decimal(q),
                    unit=u or None,
                    unit_price=decimal(price),
                    amount=decimal(amount),
                )
                mark(path, ev)
                for key, v in entry.model_dump().items():
                    if v is not None:
                        mark(path + "." + key, ev)
                out.line_items.append(entry)
                if entry.quantity is not None:
                    reconcile(path, entry.amount, entry.quantity * entry.unit_price, ev)
                continue
            if not (m := find(money)):
                continue
            value = decimal(m[1])
            if find(r"^(?:sub.?total|net taxable value|taxable amount)\b"):
                put("subtotal", value, ev)
            elif find(
                r"^(?:grand total|amount due|balance due|printed total|total(?: amount| due| payable)?|invoice total|net payable)\s*(?:as printed)?\s*:?\s*"
                + money
            ):
                put("total", value, ev)
            elif find(r"^(?:[ics]?gst|tax|vat|sales tax)\b"):
                taxes.append((value, ev))
            elif find(
                r"^(?:handling|freight|shipping|delivery charges|other charges|carriage|discount|round off)\b"
            ):
                charges.append((value, ev))
    if out.seller.name:
        put("vendor", out.seller.name, out.evidence["seller.name"])
    if kind in ("invoice", "credit_note"):
        for key, parts in [("tax", taxes), ("other_charges", charges)]:
            if parts:
                put(key, sum(x[0] for x in parts), parts[0][1])
                for i, (_, ev) in enumerate(parts):
                    mark(f"{key}.{i}", ev)
        rows = (
            sum((i.amount for i in out.line_items), Decimal(0))
            if out.line_items
            else None
        )
        if rows is not None and out.subtotal is not None:
            reconcile(
                "subtotal", out.subtotal, rows, out.evidence["subtotal"].model_dump()
            )
        base = out.subtotal if out.subtotal is not None else rows
        if out.total is None:
            flag(
                "missing_total",
                "Final invoice total not found",
                proof(doc, pages[-1], pages[-1]["lines"][-1])
                if pages[-1]["lines"]
                else first,
            )
        elif base is not None:
            reconcile(
                "total",
                out.total,
                base + (out.tax or 0) + (out.other_charges or 0),
                out.evidence["total"].model_dump(),
            )
        if not out.line_items:
            flag("needs_review", "No line items recognized", first)
    return Extraction.model_validate(out.model_dump()).model_dump(mode="json")


def extract(data, mime, doc):
    return parse(read_pages(data, mime), doc)
