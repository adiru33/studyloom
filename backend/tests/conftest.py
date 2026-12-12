import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

os.environ.setdefault("JWT_SECRET", "generated-for-tests-only-length-at-least-thirty-two")
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("LLM_PROVIDER", "mock")
os.environ.setdefault("EMBEDDING_PROVIDER", "mock")

from app.config import settings  # noqa: E402
from app.db import Base, engine, sessions  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402
from app.security import passwords  # noqa: E402

ADMIN = {"email": "admin@studyloom.dev", "password": "admin-password-for-tests"}


@pytest.fixture(scope="session")
def test_database_url():
    postgres = os.environ.get("STUDYLOOM_TEST_DATABASE_URL")
    if not postgres:
        yield "sqlite://"
        return
    schema = f"test_{uuid4().hex}"
    control = create_engine(postgres)
    with control.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        connection.execute(text(f"CREATE SCHEMA {schema}"))
    url = make_url(postgres).update_query_dict({"options": f"-csearch_path={schema},public"})
    try:
        yield url.render_as_string(hide_password=False)
    finally:
        with control.begin() as connection:
            connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        control.dispose()


@pytest.fixture(autouse=True)
def workspace(test_database_url, tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", test_database_url)
    monkeypatch.setenv("STORAGE_DIR", str(tmp_path))
    monkeypatch.setenv("SIMILARITY_THRESHOLD", "0.17")
    settings.cache_clear()
    engine.cache_clear()
    sessions.cache_clear()
    database = engine()
    Base.metadata.create_all(database, checkfirst=False)
    with sessions()() as db:
        db.add(
            User(
                **{"email": ADMIN["email"], "name": "Admin", "role": "admin"},
                password_hash=passwords.hash(ADMIN["password"]),
            )
        )
        db.commit()
    yield app
    Base.metadata.drop_all(database, checkfirst=False)
    database.dispose()
    sessions.cache_clear()
    engine.cache_clear()
    settings.cache_clear()
