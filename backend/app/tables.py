"""Core metadata for the processing repository and Alembic autogeneration."""

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID

from .models import Base

metadata = Base.metadata


def key():
    return Column(
        "id", UUID, primary_key=True, server_default=text("gen_random_uuid()")
    )


def scope():
    return [
        Column("firm_id", UUID, nullable=False),
        Column("client_id", UUID, nullable=False),
    ]


def client_fk():
    return ForeignKeyConstraint(
        ["firm_id", "client_id"], ["clients.firm_id", "clients.id"]
    )


def stamp(name):
    return Column(name, DateTime(timezone=True))


def created(default="now()"):
    return Column(
        "created_at",
        DateTime(timezone=True),
        nullable=False,
        server_default=text(default),
    )


documents = Table(
    "documents",
    metadata,
    key(),
    *scope(),
    Column("filename", Text, nullable=False),
    Column("mime", Text, nullable=False),
    Column("size", Integer, nullable=False),
    Column("sha256", Text, nullable=False),
    Column("uploader", UUID, ForeignKey("users.id"), nullable=False),
    created(),
    Column("status", Text, nullable=False, server_default="Queued"),
    Column("stage", Text, nullable=False, server_default="extraction"),
    Column("attempts", Integer, nullable=False, server_default="0"),
    Column("generation", BigInteger, nullable=False, server_default="0"),
    Column(
        "due", DateTime(timezone=True), nullable=False, server_default=text("now()")
    ),
    stamp("lease_until"),
    stamp("heartbeat"),
    Column("error", Text),
    Column("inject", Boolean, nullable=False, server_default=text("false")),
    stamp("ready_at"),
    client_fk(),
    UniqueConstraint("client_id", "sha256"),
    UniqueConstraint("firm_id", "client_id", "id"),
    CheckConstraint("status IN ('Queued','Processing','Ready','Failed')"),
    CheckConstraint("stage IN ('extraction','indexing')"),
    Index(
        "work_due",
        "firm_id",
        "due",
        postgresql_where=text("status IN ('Queued','Processing')"),
    ),
)

for name, datatype in [("blobs", LargeBinary), ("extractions", JSONB)]:
    Table(
        name,
        metadata,
        Column(
            "document_id",
            UUID,
            ForeignKey("documents.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        Column("data", datatype, nullable=False),
    )

chunks = Table(
    "chunks",
    metadata,
    key(),
    *scope(),
    Column("document_id", UUID, nullable=False),
    Column("ordinal", Integer, nullable=False),
    Column("page", Integer, nullable=False),
    CheckConstraint("page > 0"),
    Column("passage", Text, nullable=False),
    Column("heading", Text, nullable=False),
    Column("evidence", JSONB, nullable=False),
    Column("embedding", Vector(768)),
    Column("model", Text),
    Column(
        "terms",
        TSVECTOR,
        Computed(
            "to_tsvector('simple'::regconfig, ((heading || ' '::text) || passage))",
            persisted=True,
        ),
    ),
    UniqueConstraint("document_id", "ordinal"),
    ForeignKeyConstraint(
        ["firm_id", "client_id", "document_id"],
        ["documents.firm_id", "documents.client_id", "documents.id"],
        ondelete="CASCADE",
    ),
    Index("search_terms", "terms", postgresql_using="gin"),
    Index("scoped_chunks", "firm_id", "client_id", "document_id"),
)

turns = Table(
    "turns",
    metadata,
    key(),
    *scope(),
    Column("user_id", UUID, ForeignKey("users.id"), nullable=False),
    Column("conversation", UUID, nullable=False),
    Column("question", Text, nullable=False),
    Column("response", JSONB, nullable=False),
    created("clock_timestamp()"),
    client_fk(),
    Index("history", "firm_id", "client_id", "user_id", "conversation", "created_at"),
)
