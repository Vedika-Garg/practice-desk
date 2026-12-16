from dataclasses import dataclass
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import database
from .models import Assignment, Client, Login, Member, User

DB = Annotated[Session, Depends(database)]


def digest(token: str):
    return sha256(token.encode()).hexdigest()


def require_found(value):
    if value is None:
        raise HTTPException(404, "Resource unavailable")
    return value


def identity(request: Request, db: DB):
    user = db.scalar(
        select(User)
        .join(Login)
        .where(
            Login.token_hash == digest(request.cookies.get("desk", "")),
            Login.expires > func.now(),
        )
    )
    if not user:
        raise HTTPException(401, "Please sign in")
    return user


SignedIn = Annotated[User, Depends(identity)]


def membership(firm_id: UUID, user: SignedIn, db: DB):
    return require_found(
        db.scalar(
            select(Member).where(
                Member.firm_id == firm_id, Member.user_id == user.id, Member.active
            )
        )
    )


Membership = Annotated[Member, Depends(membership)]


def management(member: Membership):
    if member.role not in ("owner", "admin"):
        raise HTTPException(403, "Manager access required")
    return member


Manager = Annotated[Member, Depends(management)]


def visible_clients(member: Member):
    query = select(Client).where(Client.firm_id == member.firm_id)
    if member.role not in ("owner", "admin"):
        query = query.where(
            select(Assignment)
            .where(
                Assignment.member_id == member.id,
                Assignment.firm_id == member.firm_id,
                Assignment.client_id == Client.id,
            )
            .exists()
        )
    return query


@dataclass(frozen=True)
class Scope:
    firm_id: UUID
    client_id: UUID
    user_id: UUID
    role: str

    def query(self, model):
        return select(model).where(
            model.firm_id == self.firm_id, model.client_id == self.client_id
        )


def workspace(client_id: UUID, member: Membership, db: DB):
    client = require_found(
        db.scalar(visible_clients(member).where(Client.id == client_id))
    )
    return Scope(member.firm_id, client.id, member.user_id, member.role)


Workspace = Annotated[Scope, Depends(workspace)]
