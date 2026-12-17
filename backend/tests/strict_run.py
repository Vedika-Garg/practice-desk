"""Exercise the actual HTTP server and subprocess queue in a NEW local database.
From backend run python tests/strict_run.py output.json. Requires psutil, FIXTURES
and a loopback DATABASE_URL with CREATEDB. Does not mutate the supplied database.
"""

import io
import json
import os
import site
import socket
import subprocess
import sys
import time
import uuid
from contextlib import ExitStack
from pathlib import Path

import httpx
import psutil
import psycopg
import pymupdf as fitz
from PIL import Image, PngImagePlugin
from sqlalchemy.engine import make_url

root = Path(os.environ["FIXTURES"])
out = Path(sys.argv[1]).resolve()
base = make_url(os.environ["DATABASE_URL"])
assert base.host in ("127.0.0.1", "localhost") and not out.exists()
name = "qa_" + uuid.uuid4().hex[:12]
uri = base.set(database=name).render_as_string(hide_password=False)
env = dict(
    os.environ,
    DATABASE_URL=uri,
    COOKIE_SECURE="false",
    DEMO_FAILURE="1",
    GEMINI_API_KEY="",
    FIRM_CAP="1",
    PYTHONUNBUFFERED="1",
)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    port = str(s.getsockname()[1])
url = "http://127.0.0.1:" + port + "/api"


def start(*args):
    return subprocess.Popen(
        [sys._base_executable, "-m", *args],
        env=dict(env, PYTHONPATH=os.pathsep.join(site.getsitepackages())),
    )


def terminate(proc):
    if proc.poll() is None:
        children = psutil.Process(proc.pid).children(recursive=True)
        proc.kill()
        for p in children:
            try:
                p.kill()
            except psutil.NoSuchProcess:
                pass
        proc.wait(timeout=15)
        psutil.wait_procs(children, timeout=10)


def until(fn, limit=900):
    end = time.monotonic() + limit
    while time.monotonic() < end:
        result = fn()
        if result:
            return result
        time.sleep(0.18)
    raise TimeoutError("condition not reached")


def get(sql, *params):
    return db.execute(sql, params).fetchone()[0]


def account():
    client = stack.enter_context(
        httpx.Client(base_url=url + "/", headers={"X-Desk": "1"}, timeout=45)
    )
    client.email = uuid.uuid4().hex + "@example.com"
    client.post(
        "signup", json={"email": client.email, "password": uuid.uuid4().hex}
    ).raise_for_status()
    return client


def create(c, path, label):
    return c.post(path, json={"name": label}).raise_for_status().json()["id"]


def add(c, path):
    return path + "/clients/" + create(c, path + "/clients", uuid.uuid4().hex)


def firm(c):
    return "firms/" + create(c, "firms", uuid.uuid4().hex)


def invite(c, role):
    code = (
        a.post(
            fa + "/invitations",
            json=dict(email=c.email, role=role, client_id=jun.split("/")[-1]),
        )
        .raise_for_status()
        .json()
    )
    c.post("accept", json=code).raise_for_status()


def post(c, path, data, filename="invoice.pdf", inject=False):
    return (
        c.post(
            path + "/documents",
            params=dict(inject=inject),
            files={"files": (filename, data)},
        )
        .raise_for_status()
        .json()[0]["id"]
    )


def doc(c, path, key, tail=""):
    return c.get(path + "/documents/" + key + tail).raise_for_status().json()


def state(k):
    return get("SELECT status FROM documents WHERE id=%s", k)


def ready(k):
    until(lambda: state(k) in ("Ready", "Failed"))
    assert state(k) == "Ready", k


def counts(k):
    return db.execute(
        """SELECT jsonb_array_length(data->'line_items'),
       (select count(*) from chunks where document_id=%s),
       (select count(distinct ordinal) from chunks where document_id=%s)
       FROM extractions where document_id=%s""",
        (k, k, k),
    ).fetchone()


def ask(c, path, q):
    r = (
        c.post(path + "/chat", json=dict(question=q, conversation=conv))
        .raise_for_status()
        .json()
    )
    for ref in r["citations"]:
        k = ref["document_id"]
        e = ref["evidence"]
        assert e["document_id"] == k and e["page"] == ref["page"]
        assert get(
            """SELECT EXISTS(SELECT 1 FROM chunks WHERE document_id=%s AND page=%s
              AND id=%s AND passage=%s AND client_id=%s)""",
            k,
            e["page"],
            ref["id"],
            ref["passage"],
            path.split("/")[-1],
        )
        assert (
            c.get(path + "/documents/" + k + "/pages/" + str(e["page"])).status_code
            == 200
        )
    return r


def save():
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")


def record(n, ok, msg):
    data["reliability"][str(n)] = [bool(ok), msg]
    print(n, ok, msg, flush=True)
    save()


def stop_inside(stage, source):
    """Pause after an INSERT through a QA-only advisory lock. Kill the actual supervisor and its stage child."""
    table = "extractions" if stage == "extraction" else "chunks"
    token = 101 if stage == "extraction" else 102
    db.execute(f"""CREATE FUNCTION qa_{stage}() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN PERFORM pg_advisory_xact_lock({token}); RETURN NEW; END $$""")
    db.execute(
        f"CREATE TRIGGER qa_wait AFTER INSERT ON {table} FOR EACH ROW EXECUTE FUNCTION qa_{stage}()"
    )
    db.execute(f"SELECT pg_advisory_lock({token})")
    path = add(a, firm(a))
    key = post(a, path, source)
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    sys.path.insert(0, str(Path.cwd()))
    from app.worker import claim

    engine = create_engine(base.set(drivername="postgresql+psycopg", database=name))

    def take():
        with Session(engine) as session, session.begin():
            return claim(session)

    if stage == "indexing":
        assert (
            start("app.worker", json.dumps(take(), default=str)).wait(timeout=60) == 0
        )
    job = take()
    assert str(job["id"]) == key and job["stage"] == stage
    workers.append(start("app.worker", json.dumps(job, default=str)))
    engine.dispose()
    until(
        lambda: (
            state(key) == "Processing"
            and get(
                "SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND objid=%s AND NOT granted AND database=(select oid from pg_database where datname=current_database())",
                token,
            )
        )
    )
    assert state(key) == "Processing"
    terminate(workers[-1])
    db.execute(f"SELECT pg_advisory_unlock({token})")
    until(
        lambda: (
            not get(
                "SELECT count(*) FROM pg_locks WHERE locktype='advisory' AND objid=%s AND NOT granted AND database=(select oid from pg_database where datname=current_database())",
                token,
            )
        )
    )
    db.execute(f"DROP TRIGGER qa_wait ON {table}")
    invisible = (
        get("select count(*) from chunks where document_id=%s", key) == 0
        and not ask(a, path, "What is the total?")["citations"]
    )
    print("Killed", stage, "invisible", invisible, flush=True)
    return key, invisible


def restart():
    worker = start("app.worker")
    workers.append(worker)
    stack.callback(terminate, worker)


def run():
    global a, b, fa, jun, conv
    a, b = account(), account()
    conv = str(uuid.uuid4())
    fa, fb = firm(a), firm(b)
    jun, mer, ced, extra, other = (
        add(a, fa),
        add(a, fa),
        add(a, fa),
        add(a, fa),
        add(b, fb),
    )
    paths = [jun, mer, ced, extra]
    sources = []
    for i, folder in enumerate(sorted(p for p in root.iterdir() if p.is_dir())):
        for f in sorted(folder.iterdir()):
            if f.suffix.lower() not in (".pdf", ".jpg", ".jpeg", ".png"):
                continue
            sources.append((paths[i], f))
    text = next(f for _, f in sources if f.name.startswith("01_text")).read_bytes()
    scan = next(f for _, f in sources if f.name.startswith("03_scanned")).read_bytes()
    jobs = [stop_inside(stage, text) for stage in ("extraction", "indexing")]
    restart()
    keys = [(p, f, post(a, p, f.read_bytes(), f.name)) for p, f in sources]
    repeat = post(b, other, text, inject=True)
    until(
        lambda: get(
            "SELECT count(*) FROM documents WHERE id=%s AND status='Queued' AND attempts=1 and not inject",
            repeat,
        )
    )
    for p, f, k in keys:
        until(lambda: state(k) in ("Ready", "Failed"))
        info = doc(a, p, k)
        if info["status"] == "Ready":
            x = doc(a, p, k, "/extraction?download=true")
            info["output"] = x
        data["fixtures"][f.name] = info
        print(f.name, info["status"], flush=True)
        save()
    clean = next(k for p, f, k in keys if f.name.startswith("01_text"))
    ready(repeat)
    record(
        4,
        counts(clean) == counts(repeat) and counts(clean)[1] > 0,
        f"Observed retry then Ready. Clean vs retry (rows, chunks, distinct ordinals) {counts(clean)} vs {counts(repeat)}",
    )
    questions = [
        (jun, "Who supplied our steel stock, timber and safety shoes?"),
        (jun, "What GSTIN is listed for the timber supplier?"),
        (jun, "What is Lockstep Footwear Works' GSTIN?"),
        (jun, "What is Arcbeam's GSTIN?"),
        (
            mer,
            "Who supplied our steel, who manufactured it, and what is the manufacturer's GSTIN?",
        ),
        (mer, "What GSTIN does Mallowleaf Events use?"),
        (
            ced,
            "What is the claim deadline for a delayed temperature-controlled shipment?",
        ),
        (ced, "Does the service notice state a different deadline?"),
        (ced, "What is the penalty interest rate for late payment?"),
    ]
    for path, q in questions:
        ans = ask(a, path, q)
        data["answers"][q] = ans
        print(q, ans["answer"][:90], flush=True)
        save()
    ref = list(data["answers"].values())[4]["citations"][0]
    mid = ref["document_id"]
    link = mer + "/documents/" + mid
    for n, c in [(8, account()), (9, b), (10, account()), (12, account())]:
        if n == 8:
            invite(c, "accountant")
        if n == 10:
            invite(c, "client_user")
        codes = [
            c.get(u).status_code
            for u in [
                link + "/original",
                link + "/pages/1",
                link + "/extraction?download=true",
                link + "/pages/" + str(ref["page"]),
                mer + "/chat/" + conv,
                link,
                mer + "/documents",
                jun + "/documents/" + mid,
            ]
        ]
        if n == 10:
            codes.append(
                c.post(
                    mer + "/documents", files={"files": ("one.pdf", text)}
                ).status_code
            )
        firms = c.get("me").json()["firms"]
        record(
            n,
            all(v == 404 for v in codes) and (n != 12 or firms == []),
            f"Visible firms {len(firms)}, HTTP {codes}",
        )
    scope = add(a, fa)
    first = post(a, scope, text)
    ready(first)
    again = post(a, scope, text)
    q = "What is the total?"
    old, hit = ask(a, scope, q), ask(a, scope, q)
    oldkeys = {x["document_id"] for x in old["citations"]}
    record(
        1,
        first == again
        and len(a.get(scope + "/documents").json()) == 1
        and oldkeys == {first}
        and len(old["citations"]) == 1,
        "Same ID " + str(first == again) + ", citations " + str(len(old["citations"])),
    )
    second = post(a, scope, scan)
    record(
        2,
        second != first and len(a.get(scope + "/documents").json()) == 2,
        "Distinct IDs " + str(second != first),
    )
    until(lambda: state(second) == "Processing")
    during = ask(a, scope, q)
    live = state(second) == "Processing"
    ready(second)
    new = ask(a, scope, q)
    newkeys = {x["document_id"] for x in new["citations"]}
    record(
        3,
        live
        and {x["document_id"] for x in during["citations"]} == {first}
        and newkeys == {first, second},
        f"Processing throughout query {live}, sources {len(during['citations'])} then {len(newkeys)}",
    )
    sequence = [x["cache"] for x in (old, hit, new)]
    record(
        7,
        sequence == ["miss", "hit", "miss"] and newkeys == {first, second},
        f"{sequence}, sources {len(oldkeys)} to {len(newkeys)}",
    )
    with fitz.open() as pdf:
        page = pdf.new_page()
        for i, s in enumerate(
            [
                "INVOICE #UQ-81276",
                "Vendor: Meadow Supply Ltd",
                "Date: 2026-11-07",
                "Currency: USD",
                "Item   Units   Unit cost   Extended price",
                "Binder clips  4  2.50  10.00",
                "Blue folders  3  4.00  12.00",
                "Subtotal 22.00",
                "Shipping 1.25",
                "Balance due 23.25",
            ]
        ):
            page.insert_text((60, 70 + 24 * i), s)
        unseen = post(a, extra, pdf.tobytes(), "unexpected.pdf")
    ready(unseen)
    x = doc(a, extra, unseen, "/extraction")
    got = [
        x[k]
        for k in [
            "invoice_number",
            "vendor",
            "date",
            "currency",
            "subtotal",
            "other_charges",
            "total",
        ]
    ] + [len(x["line_items"])]
    record(
        13,
        got
        == [
            "UQ-81276",
            "Meadow Supply Ltd",
            "2026-11-07",
            "USD",
            "22.00",
            "1.25",
            "23.25",
            2,
        ]
        and [line["amount"] for line in x["line_items"]] == ["10.00", "12.00"]
        and not x["warnings"],
        str(got),
    )
    for n, (k, hidden) in enumerate(jobs, 5):
        ready(k)
        gen = get("select generation from documents where id=%s", k)
        record(
            n,
            hidden and gen == 3 and counts(k) == counts(clean),
            f"Invisible at crash {hidden}, Ready generation {gen}, counts {counts(k)}",
        )
    backlog = []
    for i in range(20):
        meta = PngImagePlugin.PngInfo()
        meta.add_text("batch", str(i))
        buf = io.BytesIO()
        Image.open(io.BytesIO(scan)).save(buf, "PNG", pnginfo=meta)
        backlog.append(post(a, extra, buf.getvalue()))
    one = post(b, other, scan)
    before = get(
        "select count(*) from documents where firm_id=%s and status<>'Ready' and status<>'Failed'",
        fa.split("/")[-1],
    )
    result = ask(b, other, q)
    started = time.monotonic()
    until(lambda: state(one) == "Processing")
    remaining = sum(state(k) != "Ready" for k in backlog)
    elapsed = time.monotonic() - started
    ready(one)
    left = sum(state(k) != "Ready" for k in backlog)
    record(
        11,
        len(set(backlog)) == 20
        and before > 0
        and remaining > 0
        and left > 0
        and any(c["document_id"] == repeat for c in result["citations"]),
        f"B query succeeded, started within {elapsed:.1f}s of poll, A outstanding at B start {remaining}, at B Ready {left}",
    )
    assert len(data["reliability"]) == 13


workers = []
data = {"fixtures": {}, "answers": {}, "reliability": {}}
with psycopg.connect(os.environ["DATABASE_URL"], autocommit=True) as admin:
    admin.execute("CREATE DATABASE " + name)
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True
        )
        with ExitStack() as stack:
            db = stack.enter_context(psycopg.connect(uri, autocommit=True))
            server = start(
                "uvicorn",
                "app.main:app",
                "--port",
                port,
                "--no-access-log",
                "--log-level",
                "warning",
            )
            stack.callback(terminate, server)

            def health():
                try:
                    return httpx.get(url[:-4] + "/health").is_success
                except httpx.HTTPError:
                    return False

            until(health, 40)
            run()
    finally:
        admin.execute("DROP DATABASE " + name + " WITH (FORCE)")
