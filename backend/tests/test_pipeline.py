import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from test_isolation import join, practice

from app.documents import storage
from app.extract import InvalidFile, extract
from app.search import NOT_FOUND, build_index
from app.worker import LostLease, checkpoint, claim, fail, publish, pulse


def source(pattern):
    if not os.environ.get("FIXTURES"):
        pytest.skip("Set FIXTURES to extracted synthetic examples")
    return next(Path(os.environ["FIXTURES"]).glob("*/" + pattern)).read_bytes()


def upload(user, path, data, name="example.pdf", inject=False):
    r = user.post(
        path + "/documents", params={"inject": inject}, files={"files": (name, data)}
    )
    assert r.status_code == 202, r.text[:200]
    return r.json()[0]


def ask(user, path, q, doc=None, conversation=None):
    r = user.post(
        path + "/chat",
        json=dict(
            question=q, document_id=doc, conversation=conversation or str(uuid.uuid4())
        ),
    )
    assert r.status_code == 200, r.text[:300]
    return r.json()


def finish(db):
    job = claim(db)
    assert job and job["stage"] == "extraction"
    try:
        data = extract(storage.read(db, job["id"]), job["mime"], str(job["id"]))
    except InvalidFile as e:
        fail(db, job, str(e), True)
        db.commit()
        return None
    checkpoint(db, job, data)
    db.commit()
    work = claim(db)
    assert work["id"] == job["id"] and work["stage"] == "indexing"
    publish(db, work, build_index(data))
    db.commit()
    return data


def workspace(user):
    base, a, b = practice(user)
    return base + "/clients/" + a, base + "/clients/" + b


def test_dedup_and_validation(account):
    user = account("owner")
    path, other = workspace(user)
    one = upload(user, path, b"%PDF-1.4 broken")
    assert upload(user, path, b"%PDF-1.4 broken", "changed.jpg") == dict(
        one, duplicate=True, filename="changed.jpg"
    )
    assert upload(user, path, b"%PDF-1.4 changed")["id"] != one["id"]
    assert upload(user, other, b"%PDF-1.4 broken")["id"] != one["id"]
    assert (
        user.post(path + "/documents", files={"files": ("a.pdf", b"no")}).status_code
        == 422
    )


def test_leases_limit_and_retry(account, db):
    user = account("worker")
    path, _ = workspace(user)
    key = upload(user, path, b"%PDF-bad")["id"]

    def expire():
        db.execute(
            text(
                "UPDATE documents SET lease_until=now()-interval '1 second' WHERE id=:id"
            ),
            dict(id=key),
        )

    job = claim(db)
    assert pulse(db, job)
    expire()
    second = claim(db)
    assert second["generation"] > job["generation"]
    with pytest.raises(LostLease):
        checkpoint(db, job, {})
    expire()
    third = claim(db)
    fail(db, third, "interrupted")
    db.commit()
    url = path + "/documents/" + key
    assert user.get(url).json()["status"] == "Failed"
    assert user.post(url + "/retry").status_code == 200
    assert user.post(url + "/retry").status_code == 409
    assert finish(db) is None
    assert user.get(url).json()["failed_stage"] == "extraction"


def test_fair_claim(account, db):
    a, b = account("first"), account("second")
    path, _ = workspace(a)
    other, _ = workspace(b)
    upload(a, path, b"%PDF-1")
    upload(a, path, b"%PDF-2")
    upload(b, other, b"%PDF-1")
    assert claim(db)["firm_id"] != claim(db)["firm_id"]
    assert claim(db) is None


def test_all_document_boundaries(account):
    owner, user, other = map(account, ["owner", "worker", "other"])
    base, a, b = practice(owner)
    join(owner, base, user, "accountant", a)
    path = base + "/clients/" + b
    key = upload(owner, path, b"%PDF-1")["id"]
    for client in (user, other):
        for suffix in (
            "",
            "/original",
            "/extraction",
            "/extraction?download=true",
            "/pages/1",
        ):
            assert client.get(path + "/documents/" + key + suffix).status_code == 404
        assert client.post(path + "/documents/" + key + "/retry").status_code == 404
        assert client.get(path + "/documents").status_code == 404
        assert (
            client.post(
                path + "/chat",
                json={
                    "question": "Who supplied steel?",
                    "conversation": str(uuid.uuid4()),
                },
            ).status_code
            == 404
        )
        assert client.get(path + "/chat/" + str(uuid.uuid4())).status_code == 404
    assert user.get(base + "/clients/" + a + "/documents/" + key).status_code == 404


def test_publication_and_failure(account, db, monkeypatch):
    import pymupdf as pdf

    with pdf.open() as doc:
        doc.new_page().insert_text(
            (30, 50),
            "Invoice AB-1234\nSupplier: Paper House\nDescription Qty Unit price Amount\nPaper 2 12.00 24.00\nTotal 24.00",
        )
        data = doc.tobytes()
    monkeypatch.setenv("DEMO_FAILURE", "1")
    user = account("owner")
    path, other = workspace(user)
    key = upload(user, path, data, inject=True)["id"]
    job = claim(db)
    assert job["inject"]
    fail(db, job, "temporary")
    db.execute(text("UPDATE documents SET due=now() WHERE id=:id"), dict(id=key))
    job = claim(db)
    assert not job["inject"]
    parsed = extract(data, job["mime"], key)
    checkpoint(db, job, parsed)
    db.commit()
    q = "Who supplied paper?"
    assert ask(user, path, q)["answer"] == NOT_FOUND
    indexing = claim(db)
    fail(db, indexing, "temporary indexing")
    db.execute(text("UPDATE documents SET due=now() WHERE id=:id"), dict(id=key))
    publish(db, claim(db), build_index(parsed))
    db.commit()
    assert "Paper House" in ask(user, path, q)["answer"]
    assert ask(user, path, q)["cache"] == "hit"
    assert ask(user, other, q)["answer"] == NOT_FOUND
    assert user.get(path + "/documents/" + key + "/pages/1").content.startswith(
        b"\x89PNG"
    )
    assert (
        user.get(path + "/documents/" + key + "/extraction").json()["total"] == "24.00"
    )
    db.execute(text("DELETE FROM documents WHERE id=:id"), dict(id=key))
    db.commit()
    after = ask(user, path, q)
    assert after["cache"] == "miss" and after["answer"] == NOT_FOUND


@pytest.mark.parametrize(
    "pattern,count,total,diff",
    [
        ("01_text*", 3, "11890.00", None),
        ("02_timber*", 24, "273877.48", "75.00"),
        ("03_scanned*", 3, "3250.00", "10.00"),
        ("02_credit*", 12, "-2102.76", None),
        ("01_steel_tax*", 30, "112406.80", None),
        ("03_safety*", 14, "432575.02", None),
    ],
)
def test_fixture_invoices(pattern, count, total, diff):
    data = source(pattern)
    result = extract(
        data, "application/pdf" if data.startswith(b"%PDF") else "image/png", "example"
    )
    assert len(result["line_items"]) == count
    assert result["total"] == total
    assert [x["difference"] for x in result["warnings"] if x["code"] == "mismatch"] == (
        [diff] if diff else []
    )
    assert result["evidence"]["total"]["page"] >= 1
    if pattern.startswith("02_timber"):
        assert len(result["line_items"]) == 24
        for i in (14, 23):
            row = result["line_items"][i]
            assert (row["quantity"], row["unit"]) == ("5", "EA")
            assert result["evidence"][f"line_items.{i}.quantity"]["page"] in (1, 2)
    if pattern.startswith("02_credit"):
        assert result["referenced_document"] == "RM-071"
    if pattern.startswith("03_scanned"):
        assert any(
            x["method"] == "handwritten" and "freight" in x["text"].lower()
            for x in result["pages"][0]["lines"]
        )


def test_register_and_mixed():
    data = extract(source("04_GST*"), "application/pdf", "register")
    assert len(data["register_rows"]) == 173
    assert all(
        r["gstin"] is None or (len(r["gstin"]) == 15 and r["gstin"].isalnum())
        for r in data["register_rows"]
    )
    assert all(r["party"] in r["evidence"]["anchor"] for r in data["register_rows"])
    assert len(set(r["number"] for r in data["register_rows"])) < 173
    mixed = extract(source("03_mixed*"), "application/pdf", "packet")
    assert mixed["pages"][0]["lines"][0]["method"] == "pdf"
    assert mixed["pages"][1]["review"]
    assert len(mixed["register_rows"]) == 14


def test_cedar(account, db):
    owner = account("owner")
    path, _ = workspace(owner)
    notice = upload(owner, path, source("01_cold*"))["id"]
    finish(db)
    q = "What is the claim deadline for a delayed temperature-controlled shipment?"
    print("notice", ask(owner, path, q)["answer"])
    assert "14 calendar days" not in ask(owner, path, q, notice)["answer"]
    agreement = upload(owner, path, source("02_vendor*"))["id"]
    finish(db)
    r = ask(owner, path, q, agreement)
    print("agreement", r["answer"][:550])
    assert "14 calendar days" in r["answer"] and "30 calendar days" in r["answer"]
    assert "Section 01." in r["answer"]
    assert {1, 13} <= {x["page"] for x in r["citations"]}
    assert ask(owner, path, "What is the CEO home address?")["answer"] == NOT_FOUND


def test_meridian(account, db):
    owner = account("owner")
    path, _ = workspace(owner)
    bill = upload(owner, path, source("01_steel_distributor*"))["id"]
    finish(db)
    q = "Who supplied our steel, who manufactured it, and what GSTIN belongs to the manufacturer?"
    before = ask(owner, path, q)
    print("before", before["answer"])
    assert "Arcbeam" in before["answer"] and NOT_FOUND in before["answer"]
    assert ask(owner, path, q)["cache"] == "hit"
    reg = upload(owner, path, source("03_manufacturer*"))["id"]
    assert ask(owner, path, q)["cache"] == "hit"
    finish(db)
    after = ask(owner, path, q)
    print("after", after["answer"])
    assert after["cache"] == "miss" and "05DEMOX0105A1ZX" in after["answer"]
    assert {bill, reg} == {x["document_id"] for x in after["citations"]}
    assert "05DEMOX0105A1ZX" not in ask(owner, path, q, bill)["answer"]


def test_simulation_flag_matches_server(account, monkeypatch):
    client = account("owner")
    monkeypatch.setenv("DEMO_FAILURE", "0")
    assert client.get("/api/me").json()["demo_failure"] is False
    path, _ = workspace(client)
    denied = client.post(
        path + "/documents?inject=true", files={"files": ("sample.pdf", b"%PDF-sample")}
    )
    assert denied.status_code == 403
    monkeypatch.setenv("DEMO_FAILURE", "1")
    assert client.get("/api/me").json()["demo_failure"] is True
