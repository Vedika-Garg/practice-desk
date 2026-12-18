import hashlib
import os
from io import BytesIO
from typing import Annotated, Protocol
from uuid import UUID

import pymupdf as fitz
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from fastapi.responses import JSONResponse
from PIL import Image
from sqlalchemy import text

from .access import DB, Scope, Workspace, require_found
from .limits import MAX_BYTES, MAX_PIXELS
from .limits import MAX_PAGES as MAX_PAGES

router = APIRouter(prefix="/api/firms/{firm_id}/clients/{client_id}")
fields = """id,filename,mime,size,status,stage,attempts,created_at,ready_at,error,
case when status='Failed' then stage end as failed_stage"""
boundary = "firm_id=:firm AND client_id=:client"


def params(scope, **kw):
    return dict(firm=scope.firm_id, client=scope.client_id, **kw)


def staff(scope: Workspace):
    if scope.role == "client_user":
        raise HTTPException(403, "Staff only")
    return scope


Staff = Annotated[Scope, Depends(staff)]


def document(document_id: UUID, scope: Workspace, db: DB):
    return require_found(
        db.execute(
            text(f"SELECT {fields} FROM documents WHERE {boundary} AND id=:id"),
            params(scope, id=document_id),
        )
        .mappings()
        .first()
    )


Document = Annotated[dict, Depends(document)]


class Storage(Protocol):
    def put(self, db, key, data: bytes): ...
    def read(self, db, key) -> bytes: ...


class DatabaseStorage:
    def put(self, db, key, data):
        db.execute(
            text("INSERT INTO blobs VALUES (:key,:data)"), dict(key=key, data=data)
        )

    def read(self, db, key):
        return db.scalar(
            text("SELECT data FROM blobs WHERE document_id=:key"), dict(key=key)
        )


storage: Storage = DatabaseStorage()


def detect(data):
    if not data:
        raise ValueError("Empty file")
    if len(data) > MAX_BYTES:
        raise ValueError("File exceeds 20 MiB")
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG"]) as im:
            if im.width * im.height > MAX_PIXELS:
                raise ValueError("Image exceeds 25 megapixels")
            im.verify()
            return "image/" + im.format.lower()
    except (OSError, SyntaxError, Image.DecompressionBombError, EOFError):
        raise ValueError("Expected readable PDF, PNG or JPEG") from None


def enqueue(db, scope, filename, data, inject=False):
    mime = detect(data)
    p = params(
        scope,
        sha=hashlib.sha256(data).hexdigest(),
        mime=mime,
        name=filename[:240],
        size=len(data),
        user=scope.user_id,
        inject=inject,
    )
    require_found(
        db.scalar(
            text(
                "SELECT id FROM clients WHERE firm_id=:firm AND id=:client FOR UPDATE"
            ),
            p,
        )
    )
    existing = db.scalar(
        text(f"SELECT id FROM documents WHERE {boundary} AND sha256=:sha"), p
    )
    if existing:
        return {"id": existing, "duplicate": True}
    if (
        mime == "application/pdf"
        and db.scalar(
            text(f"SELECT count(*) FROM documents WHERE {boundary} AND mime=:mime"), p
        )
        >= 50
    ):
        raise ValueError("Workspace already contains 50 PDFs")
    key = db.scalar(
        text("""INSERT INTO documents(firm_id,client_id,filename,mime,size,sha256,uploader,inject)
        VALUES (:firm,:client,:name,:mime,:size,:sha,:user,:inject) RETURNING id"""),
        p,
    )
    storage.put(db, key, data)
    return {"id": key, "duplicate": False}


@router.post("/documents", status_code=202)
def upload(files: list[UploadFile], scope: Workspace, db: DB, inject: bool = False):
    if not 1 <= len(files) <= 10:
        raise HTTPException(422, "Select 1 to 10 files per batch")
    if inject and (
        os.getenv("DEMO_FAILURE") != "1" or scope.role not in ("owner", "admin")
    ):
        raise HTTPException(403, "Demo failure switch disabled")
    results = []
    for file in files:
        name = (file.filename or "upload").replace(chr(92), "/").split("/")[-1]
        try:
            result = enqueue(db, scope, name, file.file.read(MAX_BYTES + 1), inject)
            results.append(dict(filename=name, **result))
        except ValueError as e:
            results.append(dict(filename=name, error=str(e)))
    db.commit()
    if all("error" in r for r in results):
        return JSONResponse(
            status_code=422, content={"detail": results[0]["error"], "results": results}
        )
    return results


@router.get("/documents")
def listing(scope: Workspace, db: DB):
    return [
        dict(row)
        for row in db.execute(
            text(
                f"SELECT {fields} FROM documents WHERE {boundary} ORDER BY created_at DESC"
            ),
            params(scope),
        ).mappings()
    ]


@router.get("/documents/{document_id}")
def status(doc: Document):
    return dict(doc)


@router.post("/documents/{document_id}/retry")
def retry(scope: Staff, doc: Document, db: DB):
    row = db.scalar(
        text(f"""UPDATE documents SET status='Queued',attempts=0,due=now(),error=NULL,
        generation=generation+1 WHERE {boundary} AND id=:id AND status='Failed' RETURNING id"""),
        params(scope, id=doc["id"]),
    )
    if not row:
        raise HTTPException(409, "Only failed jobs can be retried")
    db.commit()
    return {"id": row}


@router.get("/documents/{document_id}/original")
def original(scope: Staff, doc: Document, db: DB):
    return Response(
        storage.read(db, doc["id"]),
        media_type=doc["mime"],
        headers={"Content-Disposition": "attachment"},
    )


@router.get("/documents/{document_id}/extraction")
def extraction(scope: Staff, doc: Document, db: DB, download: bool = False):
    data = require_found(
        db.scalar(
            text("SELECT data FROM extractions WHERE document_id=:id"),
            dict(id=doc["id"]),
        )
    )
    return JSONResponse(
        data,
        headers={"Content-Disposition": 'attachment; filename="extraction.json"'}
        if download
        else {},
    )


@router.get("/documents/{document_id}/pages/{page}")
def page_image(page: int, scope: Workspace, doc: Document, db: DB):
    if doc["status"] != "Ready" or page < 1:
        raise HTTPException(404)
    data = storage.read(db, doc["id"])
    db.commit()
    if doc["mime"] != "application/pdf":
        if page != 1:
            raise HTTPException(404)
        return Response(data, media_type=doc["mime"])
    with fitz.open(stream=data, filetype="pdf") as pdf:
        if page > len(pdf):
            raise HTTPException(404)
        pg = pdf[page - 1]
        scale = min(2.5, 2200 / max(pg.rect.width, pg.rect.height))
        return Response(
            pg.get_pixmap(matrix=fitz.Matrix(scale, scale)).tobytes("png"),
            media_type="image/png",
        )
