import os
import secrets

import pytest
from sqlalchemy.orm import Session

if not os.getenv("TEST_DATABASE_URL"):
    raise RuntimeError(
        "Set TEST_DATABASE_URL to a migrated disposable PostgreSQL database"
    )
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from fastapi.testclient import TestClient

from app.db import database, engine
from app.main import app


@pytest.fixture
def connection():
    with engine.connect() as conn:
        transaction = conn.begin()

        def isolated():
            with Session(
                conn, join_transaction_mode="create_savepoint", expire_on_commit=False
            ) as db:
                yield db

        app.dependency_overrides[database] = isolated
        try:
            yield conn
        finally:
            app.dependency_overrides.clear()
            transaction.rollback()


@pytest.fixture
def db(connection):
    with Session(connection, join_transaction_mode="create_savepoint") as d:
        yield d


@pytest.fixture
def account(connection):
    def create(name):
        client = TestClient(app, base_url="https://testserver", headers={"X-Desk": "1"})
        client.credentials = {
            "email": name + "-" + secrets.token_hex(5) + "@example.com",
            "password": secrets.token_urlsafe(18),
        }
        assert client.post("/api/signup", json=client.credentials).status_code == 201
        return client

    return create
