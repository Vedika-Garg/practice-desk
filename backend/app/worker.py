"""One durable queue row per document. Run with python -m app.worker."""

import json
import logging
import os
import random
import subprocess
import sys
import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from .db import engine
from .documents import storage

log = logging.getLogger("worker")


class Permanent(Exception):
    pass


class LostLease(Exception):
    pass


def claim(db):
    # Holding a firm row only during the claim prevents racing past its cap.
    db.execute(
        text("""UPDATE documents SET status='Failed',lease_until=null,
        error='Worker stopped during final attempt' WHERE status='Processing'
        AND lease_until<=now() AND attempts>=3""")
    )
    due = """(d.status='Queued' AND d.due<=now() OR d.status='Processing' AND d.lease_until<=now()) AND d.attempts<3"""
    firm = db.scalar(
        text(f"""SELECT f.id FROM firms f WHERE EXISTS (
        SELECT 1 FROM documents d WHERE d.firm_id=f.id AND {due})
        AND (SELECT count(*) FROM documents x WHERE x.firm_id=f.id AND x.status='Processing'
        AND x.lease_until>now())<:cap
        ORDER BY last_served NULLS FIRST,f.id FOR UPDATE OF f SKIP LOCKED LIMIT 1"""),
        {"cap": max(1, int(os.getenv("FIRM_CAP", "1")))},
    )
    if not firm:
        return None
    row = (
        db.execute(
            text(f"""UPDATE documents SET generation=generation+1,status='Processing',
        lease_until=now()+interval '120 seconds',heartbeat=now(),attempts=attempts+1,error=NULL
        WHERE id=(SELECT d.id FROM documents d WHERE d.firm_id=:firm AND {due}
        ORDER BY d.due,d.created_at,d.id FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id,firm_id,client_id,generation,attempts,stage,inject,mime"""),
            dict(firm=firm),
        )
        .mappings()
        .first()
    )
    if row:
        db.execute(
            text("UPDATE firms SET last_served=clock_timestamp() WHERE id=:id"),
            dict(id=firm),
        )
        return dict(row)


guard = "id=:id AND generation=:generation AND status='Processing' AND lease_until>clock_timestamp()"


def pulse(db, job):
    return (
        db.execute(
            text(f"""UPDATE documents SET heartbeat=now(),lease_until=now()+interval '120 seconds'
        WHERE {guard}"""),
            job,
        ).rowcount
        == 1
    )


def fence(db, job):
    if not db.scalar(text(f"SELECT id FROM documents WHERE {guard} FOR UPDATE"), job):
        raise LostLease()


def fail(db, job, reason, permanent=False):
    fence(db, job)
    terminal = permanent or job["attempts"] >= 3
    db.execute(
        text("""UPDATE documents SET status=:state, error=:reason, inject=false,lease_until=NULL,
        due=clock_timestamp()+:delay*interval '1 second' WHERE id=:id"""),
        dict(
            job,
            state="Failed" if terminal else "Queued",
            reason=reason,
            delay=5 * 2 ** (job["attempts"] - 1) + random.random() * 2,
        ),
    )


def checkpoint(db, job, data):
    fence(db, job)
    db.execute(
        text("""INSERT INTO extractions VALUES(:id,cast(:data as jsonb))
      ON CONFLICT(document_id) DO UPDATE SET data=excluded.data"""),
        dict(id=job["id"], data=json.dumps(data)),
    )
    db.execute(
        text("""UPDATE documents SET status='Queued',stage='indexing',attempts=0,
        lease_until=NULL,due=now() WHERE id=:id"""),
        job,
    )


def publish(db, job, chunks):
    if not chunks:
        raise Permanent("No searchable passages extracted")
    fence(db, job)
    db.execute(text("DELETE FROM chunks WHERE document_id=:id"), job)
    db.execute(
        text("""INSERT INTO chunks(firm_id,client_id,document_id,ordinal,page,passage,heading,evidence,embedding,model)
        VALUES(:firm_id,:client_id,:id,:ordinal,:page,:passage,:heading,cast(:evidence as jsonb),cast(:embedding as vector),:model)"""),
        [dict(job, ordinal=i, **c) for i, c in enumerate(chunks)],
    )
    db.execute(
        text(
            "UPDATE documents SET status='Ready',ready_at=now(),lease_until=NULL WHERE id=:id"
        ),
        job,
    )
    db.execute(
        text(
            "UPDATE clients SET index_version=index_version+1 WHERE firm_id=:firm_id AND id=:client_id"
        ),
        job,
    )


def process(job):
    from .extract import InvalidFile, extract
    from .search import build_index

    try:
        with Session(engine) as db:
            fence(db, job)
            source = (
                storage.read(db, job["id"])
                if job["stage"] == "extraction"
                else db.scalar(
                    text("SELECT data FROM extractions WHERE document_id=:id"), job
                )
            )
        if job["inject"]:
            raise TimeoutError()
        if job["stage"] == "extraction":
            result = extract(source, job["mime"], str(job["id"]))
            with Session(engine) as db, db.begin():
                checkpoint(db, job, result)
        else:
            chunks = build_index(source)
            with Session(engine) as db, db.begin():
                publish(db, job, chunks)
    except LostLease:
        return
    except (Permanent, InvalidFile) as e:
        with Session(engine) as db, db.begin():
            fail(db, job, str(e), True)
    except Exception as e:
        log.warning(
            "job %s stage %s error type %s", job["id"], job["stage"], type(e).__name__
        )
        reason = (
            "Demo interruption. Retry scheduled."
            if job["inject"]
            else "Processing interrupted. Check OCR, provider quota and service availability."
        )
        with Session(engine) as db, db.begin():
            fail(db, job, reason)


def supervise(job):
    proc = subprocess.Popen(
        [sys.executable, "-m", "app.worker", json.dumps(job, default=str)]
    )
    deadline = time.monotonic() + int(os.getenv("STAGE_TIMEOUT", "900"))
    try:
        while True:
            try:
                if proc.wait(timeout=20) == 0:
                    return
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline:
                    break
                with Session(engine) as db, db.begin():
                    if not pulse(db, job):
                        return
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
    with Session(engine) as db, db.begin():
        fail(db, job, "Stage timed out or worker exited")


def run():
    while True:
        try:
            with Session(engine) as db, db.begin():
                job = claim(db)
            if job:
                supervise(job)
            else:
                time.sleep(2)
        except Exception as e:
            log.warning("Queue poll failed: %s", type(e).__name__)
            time.sleep(3)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        process(json.loads(sys.argv[1]))
    else:
        run()
