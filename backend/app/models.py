from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text()}


class Entity(Base):
    __abstract__ = True
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)


class User(Entity):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]


class Login(Entity):
    __tablename__ = "sessions"
    token_hash: Mapped[str] = mapped_column(unique=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Firm(Entity):
    __tablename__ = "firms"
    name: Mapped[str]
    last_served: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Member(Entity):
    __tablename__ = "memberships"
    firm_id: Mapped[UUID] = mapped_column(ForeignKey("firms.id"))
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    role: Mapped[str]
    active: Mapped[bool] = mapped_column(default=True)
    __table_args__ = (
        UniqueConstraint("user_id", "firm_id"),
        UniqueConstraint("firm_id", "id", "role"),
        CheckConstraint("role in ('owner','admin','accountant','client_user')"),
    )


class Client(Entity):
    __tablename__ = "clients"
    firm_id: Mapped[UUID] = mapped_column(ForeignKey("firms.id"))
    name: Mapped[str]
    index_version: Mapped[int] = mapped_column(default=0)
    __table_args__ = (UniqueConstraint("firm_id", "id"),)


class Assignment(Base):
    __tablename__ = "client_assignments"
    firm_id: Mapped[UUID]
    member_id: Mapped[UUID] = mapped_column(primary_key=True)
    client_id: Mapped[UUID] = mapped_column(primary_key=True)
    role: Mapped[str]
    __table_args__ = (
        ForeignKeyConstraint(
            ["firm_id", "member_id", "role"],
            ["memberships.firm_id", "memberships.id", "memberships.role"],
        ),
        ForeignKeyConstraint(
            ["firm_id", "client_id"], ["clients.firm_id", "clients.id"]
        ),
        CheckConstraint("role in ('accountant','client_user')"),
        Index(
            "one_client_per_client_user",
            "member_id",
            unique=True,
            postgresql_where=text("role='client_user'"),
        ),
    )


class Invite(Entity):
    __tablename__ = "invitations"
    firm_id: Mapped[UUID] = mapped_column(ForeignKey("firms.id"))
    email: Mapped[str]
    token_hash: Mapped[str] = mapped_column(unique=True)
    role: Mapped[str]
    client_id: Mapped[UUID | None]
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["firm_id", "client_id"], ["clients.firm_id", "clients.id"]
        ),
        CheckConstraint("role in ('admin','accountant','client_user')"),
        CheckConstraint("role <> 'client_user' or client_id is not null"),
    )
