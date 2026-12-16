import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

url = os.environ["DATABASE_URL"]
if url.startswith(("postgres://", "postgresql://")):
    url = "postgresql+psycopg://" + url.split("://", 1)[1]
if not url.startswith("postgresql+psycopg://"):
    raise RuntimeError("DATABASE_URL must use PostgreSQL")
engine = create_engine(
    url,
    pool_pre_ping=True,
    pool_size=4,
    max_overflow=3,
    hide_parameters=True,
    connect_args={"connect_timeout": 8},
)


def database():
    with Session(engine, expire_on_commit=False) as db:
        yield db
