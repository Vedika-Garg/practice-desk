"""Seed a fresh demonstration database. Never attach an existing signup to a demo."""

import os
from pathlib import Path

from argon2 import PasswordHasher
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .access import Scope
from .db import engine
from .documents import enqueue
from .models import Assignment, Client, Firm, Member, User


def seed(allow_existing=False):
    folders = []
    if os.getenv("FIXTURES"):
        folders = sorted(
            p for p in Path(os.environ["FIXTURES"]).iterdir() if p.is_dir()
        )[:3]
    names = (
        os.getenv("DEMO_CLIENTS", "").split("|")
        if os.getenv("DEMO_CLIENTS")
        else [folder.name.split("_", 1)[-1].replace("_", " ") for folder in folders]
    )
    if len(names) != 3 or len(set(names)) != 3:
        raise ValueError(
            "Provide DEMO_CLIENTS with three distinct names separated by |"
        )

    def add(obj):
        db.add(obj)
        db.flush()
        return obj

    def identity(label):
        secret = os.environ["DEMO_" + label.upper() + "_PASSWORD"]
        if len(secret) < 12:
            raise ValueError("Demo passwords require 12 or more characters")
        return add(
            User(
                email=label + "@example.com",
                password_hash=PasswordHasher().hash(secret),
            )
        )

    with Session(engine) as db, db.begin():
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('practice-desk-demo'))"))
        if db.scalar(select(User.id).where(User.email == "owner@example.com")):
            if allow_existing:
                return
            raise ValueError(
                "Seed user exists. Use a fresh demo database or disable seeding."
            )
        a, b = [add(Firm(name="Firm " + s)) for s in ("A", "B")]
        clients = [add(Client(firm_id=a.id, name=s)) for s in names]
        add(Client(firm_id=b.id, name="Independent workspace"))
        for label, role, firm, allowed in [
            ("owner", "owner", a, []),
            ("accountant", "accountant", a, [clients[0], clients[2]]),
            ("client", "client_user", a, [clients[0]]),
            ("independent", "owner", b, []),
        ]:
            user = identity(label)
            m = add(Member(firm_id=firm.id, user_id=user.id, role=role))
            for c in allowed:
                add(
                    Assignment(
                        firm_id=firm.id, member_id=m.id, role=role, client_id=c.id
                    )
                )
            if label == "owner" and folders:
                for c, folder in zip(clients, folders):
                    for file in sorted(folder.iterdir()):
                        if file.suffix.lower() in (".pdf", ".jpg", ".jpeg", ".png"):
                            enqueue(
                                db,
                                Scope(a.id, c.id, user.id, role),
                                file.name,
                                file.read_bytes(),
                            )
    print("Demo firms and memberships created")


if __name__ == "__main__":
    seed()
