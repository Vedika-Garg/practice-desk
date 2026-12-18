"""Scoped exact vector ranking, PostgreSQL FTS and cited extractive answers."""

import json
import re
import threading
import time
from collections import OrderedDict
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import text

from .documents import DB, Workspace, boundary, params, require_found, router
from .extract import proof
from .provider import Local, provider


def passages(data):
    doc = data["document_id"]
    for p in data["pages"]:
        lines = p["lines"]
        section = ""
        heading = ""
        i = 0
        while i < len(lines):
            l = lines[i]
            s = l["text"]
            i += 1
            if l["method"] == "review" or not s:
                continue
            if re.match(r"^\d+\.\s+\D", s) and len(s) < 125:
                section = s
            if (
                re.match(r"^\d+\.\d+\s", s)
                or re.search(
                    r"(?i)(description|counterparty).*(qty|quantity|gstin|amount)", s
                )
                or s.isupper()
                and len(s) < 100
                and not re.search(r"\d{3}", s)
            ):
                heading = s
            ev = proof(doc, p, l)
            if (
                data["document_type"] in ("agreement", "notice", "other")
                and len(s) > 45
            ):
                while i < len(lines) and len(s) < 800 and not re.search(r"[.!?]$", s):
                    nxt = lines[i]
                    if (
                        re.match(r"^\d+\.", nxt["text"]) and not s.endswith("Section")
                    ) or nxt["method"] != l["method"]:
                        break
                    s += " " + nxt["text"]
                    ev["anchor"] += "\n" + nxt["text"]
                    if ev["bbox"] and nxt["bbox"]:
                        a, b = ev["bbox"], nxt["bbox"]
                        ev["bbox"] = [
                            min(a[0], b[0]),
                            min(a[1], b[1]),
                            max(a[2], b[2]),
                            max(a[3], b[3]),
                        ]
                    i += 1
            context = " · ".join(
                dict.fromkeys(k for k in [data["document_type"], section, heading] if k)
            )
            yield dict(
                page=p["page"], passage=s, heading=context, evidence=json.dumps(ev)
            )


def build_index(data):
    items = list(passages(data))
    ai = provider()
    vectors = ai.embed([(c["heading"] + "\n" + c["passage"])[:3000] for c in items])
    return [
        dict(c, embedding=json.dumps(v), model=ai.model)
        for c, v in zip(items, vectors, strict=True)
    ]


class Question(BaseModel):
    question: str = Field(min_length=2, max_length=600, pattern=r"\S")
    document_id: UUID | None = None
    conversation: UUID


class ContextCache:
    def __init__(self):
        self.entries = OrderedDict()
        self.lock = threading.Lock()

    def get(self, key):
        with self.lock:
            item = self.entries.get(key)
            if item and time.monotonic() < item[0]:
                self.entries.move_to_end(key)
                return item[1]
            self.entries.pop(key, None)

    def put(self, key, value):
        with self.lock:
            self.entries[key] = (time.monotonic() + 300, value)
            while len(self.entries) > 256:
                self.entries.popitem(last=False)


cache = ContextCache()
NOT_FOUND = "Not found in the indexed documents"
STOP = set(
    "a an the who which how when is was were does do did what of our for on in to and or by with it at this that please tell me from any about has have are all there where i my give show us can document indexed documents state listed says say stated use uses".split()
)
groups = [
    {
        "supplied",
        "supply",
        "supplier",
        "vendor",
        "seller",
        "sold",
        "distributor",
        "billed",
    },
    {"manufacturer", "manufactured", "manufactures", "manufacture", "maker", "made"},
    {
        "deadline",
        "days",
        "day",
        "within",
        "filing",
        "claim",
        "remedy",
        "period",
        "time",
    },
    {"late", "delayed", "delay"},
    {"cold", "temperature", "controlled", "chilled"},
    {"shoes", "footwear", "boots", "shoe"},
    {"total", "amount", "due", "payable"},
    {"gstin", "registration", "registrant", "gstins"},
    {"buyer", "customer", "bill", "billed"},
]


def tokens(q):
    return set(re.findall(r"[a-z0-9]+", re.sub(r"['\u2019]s\b", "", q.lower()))) - STOP


def terms(q):
    words = tokens(q)
    return words | set().union(*(g for g in groups if g & words))


def retrieve(db, scope, q, doc, ai):
    w = terms(q)
    if not w:
        return [], False
    ids = re.findall(r"\b(?:[a-z]+[\w]*-\d[\w-]*|[a-z0-9]{14,16})\b", q.lower())
    ids = [i for i in ids if any(c.isdigit() for c in i)]
    try:
        vec = ai.embed([q], query=True)[0]
        fallback = False
    except Exception:
        vec = None
        fallback = True
    args = params(
        scope,
        doc=doc,
        ts=" | ".join(sorted(w)),
        v=json.dumps(vec) if vec else None,
        model=ai.model,
        ids=ids,
    )
    # Pre-filter in SQL. Compute ranks per workspace before truncating either list.
    sql = """WITH eligible AS MATERIALIZED (
        SELECT c.id,c.document_id,c.passage,c.heading,c.page,c.evidence,d.filename,
            c.terms,c.embedding,c.model
        FROM chunks c JOIN documents d ON d.id=c.document_id AND d.firm_id=c.firm_id AND d.client_id=c.client_id
        WHERE c.firm_id=:firm AND c.client_id=:client AND d.status='Ready'
          AND (cast(:doc AS uuid) IS NULL OR c.document_id=:doc)
          AND NOT EXISTS (SELECT 1 FROM unnest(cast(:ids AS text[])) ident
          WHERE NOT EXISTS (SELECT 1 FROM chunks matched
             WHERE matched.firm_id=c.firm_id AND matched.client_id=c.client_id AND matched.document_id=c.document_id
             AND lower(matched.passage) ~ ('(^|[^a-z0-9_-])'||ident||'([^a-z0-9_-]|$)')))
    ), lexical AS (
        SELECT id,row_number() OVER(ORDER BY ts_rank_cd(terms,to_tsquery('simple',:ts)) DESC,id) AS r
        FROM eligible WHERE terms @@ to_tsquery('simple',:ts) ORDER BY r LIMIT 80
    ), semantic AS (
        SELECT id,row_number() OVER(ORDER BY embedding <=> cast(:v AS vector),id) AS r
        FROM eligible WHERE model=:model AND cast(:v AS vector) IS NOT NULL ORDER BY r LIMIT 80
    )
    SELECT e.id,e.document_id,e.passage,e.heading,e.page,e.evidence,e.filename,
        coalesce(1.0/(60+l.r),0)+coalesce(1.0/(60+s.r),0) AS score
    FROM eligible e LEFT JOIN lexical l USING(id) LEFT JOIN semantic s USING(id)
    WHERE l.r IS NOT NULL OR s.r IS NOT NULL ORDER BY score DESC,e.id LIMIT 80"""
    items = []
    for row in db.execute(text(sql), args).mappings():
        a = dict(row)
        a["id"] = str(a["id"])
        a["document_id"] = str(a["document_id"])
        a["score"] = float(a["score"])
        items.append(a)
    return items, fallback


def cite(row):
    return {
        k: row[k]
        for k in (
            "document_id",
            "filename",
            "page",
            "passage",
            "heading",
            "evidence",
            "id",
        )
    }


def supporting(db, scope, docs):
    if not docs:
        return []
    return (
        db.execute(
            text("""SELECT d.id,d.filename,e.data - 'pages' - 'register_rows' - 'line_items' - 'warnings' - 'reconciliation' AS fields
        FROM documents d JOIN extractions e ON d.id=e.document_id
        WHERE d.firm_id=:firm AND d.client_id=:client AND d.status='Ready'
        AND d.id=ANY(cast(:docs AS uuid[])) ORDER BY d.created_at,d.id"""),
            params(scope, docs=list(docs)),
        )
        .mappings()
        .all()
    )


def verified_fact(db, scope, row, path):
    evidence = row["fields"]["evidence"].get(path)
    if not evidence:
        return None
    result = (
        db.execute(
            text("""SELECT c.id,c.document_id,d.filename,c.page,c.heading,c.passage,c.evidence
      FROM chunks c JOIN documents d ON c.document_id=d.id AND c.client_id=d.client_id AND d.firm_id=c.firm_id
      WHERE d.status='Ready' AND c.firm_id=:firm AND c.client_id=:client AND d.id=:doc AND c.page=:page
      AND c.evidence->>'anchor'=:anchor LIMIT 1"""),
            params(
                scope, doc=row["id"], page=evidence["page"], anchor=evidence["anchor"]
            ),
        )
        .mappings()
        .first()
    )
    if not result:
        return None
    return dict(result, id=str(result["id"]), document_id=str(row["id"]))


def build_answer(db, scope, q, items, ai):
    words = terms(q)
    refs = []
    answers = []

    def add(row):
        if row and not any(x["id"] == row["id"] for x in refs):
            refs.append(cite(row))

    def result():
        return {"answer": "\n".join(answers) or NOT_FOUND, "citations": refs}

    if not items:
        return result()
    direct = tokens(q)
    deadline = "deadline" in words and bool(
        direct & {"deadline", "days", "claim", "remedy", "filing", "within", "period"}
    )
    if deadline:
        relevant = [
            x
            for x in items
            if re.search(
                r"(?i)deadline|within \d+ (?:calendar |business )?days", x["passage"]
            )
        ]
        unique = (
            direct
            - set().union(*groups)
            - set(
                "shipment shipments shipment's service notice agreement contract standard different apply applies request requests after supply".split()
            )
        )
        if unique and not any(
            unique & terms(x["passage"] + x["heading"]) for x in relevant
        ):
            return result()
        for x in relevant:
            s = x["passage"]
            if re.search(r"(?i)does not.*(?:state|change).*deadline", s):
                answers.append("The notice does not specify a filing deadline.")
                add(x)
                break
        overrides = [
            x
            for x in relevant
            if re.search(r"(?i)overrides?|supersedes?|takes precedence", x["passage"])
            and (
                direct
                & terms(x["passage"] + " " + x["heading"])
                - {"deadline", "days", "claim", "remedy"}
            )
        ]
        if overrides:
            rule = overrides[0]
            answers.insert(
                int(bool(answers) and "notice" in direct),
                "Applicable exception. " + rule["passage"],
            )
            add(rule)
            for x in relevant:
                if (
                    x["document_id"] == rule["document_id"]
                    and x != rule
                    and re.search(r"(?i)standard.*within \d+", x["passage"])
                ):
                    answers.append(
                        "The cited exception overrides this general rule. "
                        + x["passage"]
                    )
                    add(x)
                    break
        elif not answers:
            for x in relevant[:3]:
                if not re.search(
                    r"\d+\s+(calendar |business )?days", x["passage"], re.I
                ):
                    continue
                if "temperature" in words and "temperature" not in terms(
                    x["passage"] + " " + x["heading"]
                ):
                    continue
                answers.append(x["passage"])
                add(x)
        return result()
    # Charge labels often omit "fee" or "charge". Only cite the individual
    # source field, never substitute an aggregate or a different line.
    charge_words = {"charge", "charges", "fee", "fees", "cost", "costs"}
    labels = {"shipping", "handling", "delivery", "freight", "carriage", "discount"}
    if direct & labels and not words & {"seller", "manufacturer", "gstin", "buyer"}:
        focus = direct - charge_words - {
            "amount", "much", "invoice", "bill", "paid", "charged", "total", "price",
        }
        for row in supporting(db, scope, {x["document_id"] for x in items}):
            fields = row["fields"]
            identifiers = tokens((fields["invoice_number"] or "") + " " + (fields["vendor"] or ""))
            for path in fields["evidence"]:
                if not path.startswith("other_charges."):
                    continue
                ref = verified_fact(db, scope, row, path)
                if not ref:
                    continue
                line = tokens(ref["passage"])
                if line & labels & direct and focus.issubset(line | identifiers):
                    answers.append(row["filename"] + " — " + ref["passage"])
                    add(ref)
        if answers or direct & charge_words:
            return result()
    if direct in ({"invoice", "number"}, {"invoice", "id"}, {"invoice", "no"}):
        for row in supporting(db, scope, {x["document_id"] for x in items}):
            ref = verified_fact(db, scope, row, "invoice_number")
            if ref and row["fields"]["invoice_number"]:
                answers.append(row["filename"] + " — " + ref["passage"])
                add(ref)
        return result()
    if (
        "total" in direct or "subtotal" in direct or "amount due" in q.lower()
    ) and not direct & {"supplier", "manufacturer", "seller", "gstin"}:
        target = "subtotal" if "subtotal" in direct else "total"
        focus = direct - {
            "total",
            "subtotal",
            "amount",
            "due",
            "invoice",
            "printed",
            "final",
            "grand",
            "payable",
            "number",
            "value",
            "on",
            "bill",
            "tax",
            "credit",
            "note",
        }
        for row in supporting(db, scope, {x["document_id"] for x in items}):
            a = row["fields"]
            if a["document_type"] not in ("invoice", "credit_note"):
                continue
            identifiers = terms((a["invoice_number"] or "") + " " + (a["vendor"] or ""))
            matches = [
                x
                for x in items
                if x["document_id"] == str(row["id"])
                and focus.issubset(terms(x["passage"]) | identifiers)
            ]
            if not matches:
                continue
            ref = verified_fact(db, scope, row, target)
            if ref and a[target] is not None:
                answers.append(row["filename"] + " — " + ref["passage"])
                add(ref)
                if focus:
                    add(verified_fact(db, scope, row, "invoice_number"))
                    add(matches[0])
        if len(answers) > 1:
            answers.insert(0, "Amounts are reported separately for each document.")
        return result()
    identity = bool(words & {"seller", "manufacturer", "gstin", "buyer", "consignee"})
    if identity:
        focus = (
            direct
            - set().union(*groups)
            - set(
                "stock goods our their its name names legal id number numbers belongs belong different each these same list invoice invoices company companies party tax details supplies".split()
            )
        )
        docs = supporting(db, scope, {x["document_id"] for x in items})
        manufacturers = set()
        seen = set()
        for row in docs:
            a = row["fields"]
            if a["document_type"] not in ("invoice", "credit_note"):
                continue
            # A compound modifier alone is weak evidence for the requested item.
            matches = [
                x
                for x in items
                if x["document_id"] == str(row["id"])
                and (
                    not focus
                    or focus
                    & terms(re.sub(r"\b\w+-(?=[a-z])", "", x["passage"].lower()))
                )
            ]
            if not matches:
                continue
            roles = []
            if "seller" in words or not words & {"buyer", "consignee", "manufacturer"}:
                roles.append("seller")
            if "manufacturer" in words:
                roles.append("manufacturer")
            if "buyer" in words and "seller" not in words:
                roles.append("bill_to")
            if "consignee" in words:
                roles.append("consignee")
            for role in roles:
                party = a[role]
                name = party["name"]
                if not name:
                    continue
                # A named tax lookup must identify the party, not just its invoice.
                if (
                    "gstin" in words
                    and not words & {"seller", "buyer", "manufacturer", "consignee"}
                    and not focus.issubset(tokens(name))
                ):
                    continue
                ref = verified_fact(db, scope, row, role + ".name")
                if not ref or name not in ref["passage"]:
                    continue
                if role == "manufacturer":
                    manufacturers.add(name.casefold())
                idref = (
                    verified_fact(db, scope, row, role + ".gstin")
                    if "gstin" in words
                    and not (role == "seller" and "manufacturer" in words)
                    else None
                )
                gst = (
                    party["gstin"]
                    if idref and party["gstin"] in idref["passage"]
                    else None
                )
                key = (role, name, gst)
                if key in seen:
                    continue
                seen.add(key)
                if (
                    "gstin" in words
                    and not gst
                    and role != "manufacturer"
                    and not (role == "seller" and "manufacturer" in words and "seller" in words)
                ):
                    continue
                label = role.replace("_", " ").title()
                if focus and role == "seller":
                    matched = sorted(focus & terms(matches[0]["passage"]))
                    label += " (" + ", ".join(matched) + ")"
                answers.append(
                    label + " — " + name + (f" · GSTIN {gst}" if gst else "")
                )
                add(ref)
                if gst:
                    add(idref)
                if focus:
                    add(matches[0])
        if "gstin" in words:
            found = set()
            for row in docs:
                party = row["fields"]["gst_registrant"]
                if not party["name"] or not party["gstin"]:
                    continue
                k = party["name"].casefold()
                if k not in manufacturers and not (
                    not manufacturers and k in q.casefold()
                ):
                    continue
                name_ref = verified_fact(db, scope, row, "gst_registrant.name")
                gst_ref = verified_fact(db, scope, row, "gst_registrant.gstin")
                if (
                    name_ref
                    and gst_ref
                    and party["name"] in name_ref["passage"]
                    and party["gstin"] in gst_ref["passage"]
                ):
                    answers.append(
                        "Registrant — " + party["name"] + " · GSTIN " + party["gstin"]
                    )
                    found.add(k)
                    add(name_ref)
                    add(gst_ref)
            if manufacturers - found and not any(
                role == "manufacturer" and gst for role, _, gst in seen
            ):
                answers.append("Manufacturer GSTIN — " + NOT_FOUND)
            register_ids = set()
            for x in items:
                if not x["heading"].startswith("register ") or not focus:
                    continue
                if not focus.issubset(terms(x["passage"])):
                    continue
                match = re.search(r"\b[A-Z0-9]{15}\b", x["passage"])
                if match and match[0] not in found:
                    found.add(match[0])
                    register_ids.add(match[0])
                    answers.append(match[0])
                    add(x)
            if len(register_ids) > 1:
                answers.insert(0, "Multiple GSTINs appear in the register.")
        return result()
    # Extractive answers: the model can select retrieved IDs but cannot supply claim text.
    candidates = []
    for x in items:
        matched = direct & terms(x["passage"])
        if not matched or len(matched) < max(1, len(direct) * 0.75):
            continue
        if "total" in words and not re.search(
            r"(?i)^(grand total|amount due|total|printed total|invoice total)",
            x["passage"],
        ):
            continue
        candidates.append(x)
    candidates = candidates[:14]
    if not candidates:
        return result()
    try:
        choice = ai.select(
            q,
            [
                {"text": x["passage"][:1200], "section": x["heading"][:250]}
                for x in candidates
            ],
        )
    except Exception:
        choice = Local().select(q, candidates)
    for index in dict.fromkeys(choice.passages):
        if 0 <= index < len(candidates):
            add(candidates[index])
            answers.append(candidates[index]["passage"])
    return result()


@router.post("/chat")
def chat(body: Question, scope: Workspace, db: DB):
    q = " ".join(body.question.lower().split())
    ai = provider()
    p = params(
        scope,
        doc=body.document_id,
        user=scope.user_id,
        conversation=body.conversation,
        question=body.question,
    )
    if body.document_id:
        require_found(
            db.scalar(
                text(
                    f"SELECT id FROM documents WHERE {boundary} AND id=:doc AND status='Ready'"
                ),
                p,
            )
        )
    version = require_found(
        db.scalar(
            text(
                "SELECT index_version FROM clients WHERE firm_id=:firm AND id=:client"
            ),
            p,
        )
    )
    key = (
        scope.firm_id,
        scope.client_id,
        q,
        body.document_id,
        version,
        ai.model,
        ai.chat,
        "v1",
    )
    items = cache.get(key)
    hit = items is not None
    fallback = False
    if not hit:
        items, fallback = retrieve(db, scope, q, body.document_id, ai)
        if not fallback:
            cache.put(key, items)
    response = build_answer(db, scope, q, items, ai)
    response.update(
        cache="hit" if hit else "miss",
        index_version=version,
        model=ai.model,
        lexical_only=fallback,
    )
    db.execute(
        text("""INSERT INTO turns(firm_id,client_id,user_id,conversation,question,response)
         VALUES(:firm,:client,:user,:conversation,:question,cast(:response AS jsonb))"""),
        dict(p, response=json.dumps(response)),
    )
    db.commit()
    return response


@router.get("/chat/{conversation}")
def history(conversation: UUID, scope: Workspace, db: DB):
    return [
        dict(row)
        for row in db.execute(
            text(f"""SELECT question,response FROM turns WHERE {boundary}
        AND user_id=:user AND conversation=:conversation ORDER BY created_at"""),
            params(scope, user=scope.user_id, conversation=conversation),
        ).mappings()
    ]
