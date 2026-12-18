import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_urlsafe
from typing import Literal
from uuid import UUID

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError

from .access import (
    DB,
    Manager,
    Membership,
    SignedIn,
    Workspace,
    digest,
    require_found,
    visible_clients,
)
from .models import Assignment, Client, Firm, Invite, Login, Member, User

app = FastAPI(title="Practice Desk")
hasher = PasswordHasher()
dummy_hash = hasher.hash(token_urlsafe(32))
base = "/api/firms/{firm_id}"
clients = base + "/clients"
secure = os.getenv("COOKIE_SECURE", "true").lower() != "false"


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Body):
    email: EmailStr
    password: SecretStr = Field(min_length=10, max_length=128)


class Name(Body):
    name: str = Field(min_length=1, max_length=120, pattern=r"\S")


class Invitation(Body):
    email: EmailStr
    role: Literal["admin", "accountant", "client_user"]
    client_id: UUID | None = None


class Accept(Body):
    token: SecretStr


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse(
        status_code=422, content={"detail": "Check the submitted fields"}
    )


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(
        status_code=409, content={"detail": "Duplicate or conflicting record"}
    )


@app.middleware("http")
async def protect(request: Request, call_next):
    limit = 201 * 1024 * 1024 if request.url.path.endswith("/documents") else 65536
    if int(request.headers.get("content-length", "0")) > limit:
        return JSONResponse({"detail": "Request too large"}, status_code=413)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        if request.headers.get("x-desk") != "1":
            return JSONResponse(
                {"detail": "Missing same-origin request header"}, status_code=403
            )
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health(db: DB):
    db.execute(text("SELECT 1 FROM documents LIMIT 1"))
    return {"status": "ok", "service": "Practice Desk"}


def start_session(db, user, response):
    token = token_urlsafe(32)
    db.add(
        Login(
            user_id=user.id,
            token_hash=digest(token),
            expires=datetime.now(timezone.utc) + timedelta(hours=12),
        )
    )
    db.commit()
    response.set_cookie(
        "desk", token, max_age=43200, httponly=True, secure=secure, samesite="lax"
    )
    return {"id": user.id, "email": user.email}


@app.post("/api/signup", status_code=201)
def signup(body: Credentials, response: Response, db: DB):
    user = User(
        email=body.email.lower(),
        password_hash=hasher.hash(body.password.get_secret_value()),
    )
    db.add(user)
    db.flush()
    return start_session(db, user, response)


@app.post("/api/login")
def login(body: Credentials, response: Response, db: DB):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    try:
        hasher.verify(
            user.password_hash if user else dummy_hash, body.password.get_secret_value()
        )
    except VerifyMismatchError:
        raise HTTPException(401, "Invalid email or password") from None
    if not user:
        raise HTTPException(401, "Invalid email or password")
    return start_session(db, user, response)


@app.post("/api/logout")
def logout(request: Request, response: Response, db: DB):
    db.execute(
        delete(Login).where(Login.token_hash == digest(request.cookies.get("desk", "")))
    )
    db.commit()
    response.delete_cookie("desk")
    return {"signed_out": True}


@app.get("/api/me")
def me(user: SignedIn, db: DB):
    rows = db.execute(
        select(Firm, Member.role)
        .join(Member)
        .where(Member.user_id == user.id, Member.active)
        .order_by(Firm.name)
    )
    return {
        "email": user.email,
        "demo_failure": os.getenv("DEMO_FAILURE") == "1",
        "firms": [{"id": f.id, "name": f.name, "role": r} for f, r in rows],
    }


@app.post("/api/firms", status_code=201)
def create_firm(body: Name, user: SignedIn, db: DB):
    firm = Firm(name=body.name.strip())
    db.add(firm)
    db.flush()
    db.add(Member(firm_id=firm.id, user_id=user.id, role="owner"))
    db.commit()
    return {"id": firm.id, "name": firm.name}


@app.get(clients)
def list_clients(member: Membership, db: DB):
    return [
        {"id": c.id, "name": c.name}
        for c in db.scalars(visible_clients(member).order_by(Client.name))
    ]


@app.post(clients, status_code=201)
def create_client(body: Name, manager: Manager, db: DB):
    client = Client(firm_id=manager.firm_id, name=body.name.strip())
    db.add(client)
    db.commit()
    return {"id": client.id, "name": client.name}


@app.get(clients + "/{client_id}")
def get_client(scope: Workspace, db: DB):
    client = require_found(
        db.scalar(
            select(Client).where(
                Client.id == scope.client_id, Client.firm_id == scope.firm_id
            )
        )
    )
    return {
        "id": client.id,
        "name": client.name,
        "firm_id": scope.firm_id,
        "role": scope.role,
    }


@app.post(base + "/invitations", status_code=201)
def invite(body: Invitation, manager: Manager, db: DB):
    if body.role == "admin" and manager.role != "owner":
        raise HTTPException(403, "Only owners invite admins")
    if body.role == "client_user" and not body.client_id:
        raise HTTPException(422, "Choose a client")
    if body.client_id:
        if body.role == "admin":
            raise HTTPException(422, "Admins have firm-wide access")
        require_found(
            db.scalar(visible_clients(manager).where(Client.id == body.client_id))
        )
    token = token_urlsafe(32)
    db.add(
        Invite(
            firm_id=manager.firm_id,
            email=body.email.lower(),
            role=body.role,
            client_id=body.client_id,
            token_hash=digest(token),
            expires=datetime.now(timezone.utc) + timedelta(hours=24),
        )
    )
    db.commit()
    return {"token": token}


@app.post("/api/accept")
def accept(body: Accept, user: SignedIn, db: DB):
    invitation = require_found(
        db.scalar(
            select(Invite)
            .where(
                Invite.token_hash == digest(body.token.get_secret_value()),
                Invite.email == user.email,
                Invite.expires > func.now(),
            )
            .with_for_update()
        )
    )
    member = Member(firm_id=invitation.firm_id, user_id=user.id, role=invitation.role)
    db.add(member)
    db.flush()
    if invitation.client_id:
        db.add(
            Assignment(
                firm_id=member.firm_id,
                member_id=member.id,
                role=member.role,
                client_id=invitation.client_id,
            )
        )
    db.delete(invitation)
    db.commit()
    return {"id": member.id, "firm_id": member.firm_id}


@app.get(base + "/members")
def members(manager: Manager, db: DB):
    rows = db.execute(
        select(Member, User.email)
        .join(User)
        .where(Member.firm_id == manager.firm_id, Member.active)
        .order_by(User.email)
    )
    assigned = {}
    for a in db.scalars(
        select(Assignment).where(Assignment.firm_id == manager.firm_id)
    ):
        assigned.setdefault(a.member_id, []).append(a.client_id)
    return [
        {"id": m.id, "email": email, "role": m.role, "clients": assigned.get(m.id, [])}
        for m, email in rows
    ]


@app.put(clients + "/{client_id}/members/{member_id}", operation_id="assign_client")
@app.delete(clients + "/{client_id}/members/{member_id}", operation_id="revoke_client")
def assign(
    member_id: UUID, request: Request, scope: Workspace, manager: Manager, db: DB
):
    member = require_found(
        db.scalar(
            select(Member)
            .where(
                Member.id == member_id,
                Member.firm_id == scope.firm_id,
                Member.active,
                Member.role.in_(["accountant", "client_user"]),
            )
            .with_for_update()
        )
    )
    key = {
        "firm_id": scope.firm_id,
        "client_id": scope.client_id,
        "member_id": member.id,
    }
    existing = db.scalar(
        scope.query(Assignment).where(Assignment.member_id == member.id)
    )
    if request.method == "PUT" and not existing:
        db.add(Assignment(**key, role=member.role))
    if request.method == "DELETE" and existing:
        db.delete(existing)
    db.commit()
    return {"assigned": request.method == "PUT"}


from .search import router

app.include_router(router)
static = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if static.is_dir():
    app.mount("/", StaticFiles(directory=static, html=True), name="frontend")
