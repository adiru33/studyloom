from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


class Base(DeclarativeBase):
    pass


@lru_cache
def engine():
    url = settings().database_url
    handles = {}
    if url == "sqlite://":
        from sqlalchemy.pool import StaticPool

        handles = {"connect_args": {"check_same_thread": False}, "poolclass": StaticPool}
    conn = create_engine(url, pool_pre_ping=True, hide_parameters=True, **handles)
    if conn.dialect.name == "sqlite":
        from sqlalchemy import event

        @event.listens_for(conn, "connect")
        def foreign_keys(dbapi_connection, _):
            dbapi_connection.execute("PRAGMA foreign_keys=ON")

    return conn


@lru_cache
def sessions() -> sessionmaker[Session]:
    return sessionmaker(engine(), expire_on_commit=False)


def db_session():
    with sessions()() as session:
        yield session
