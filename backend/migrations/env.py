from alembic import context
from pgvector.sqlalchemy import Vector
from sqlalchemy import create_engine, pool

from app import models  # noqa: F401
from app.config import settings
from app.db import Base


def compare_type(migration_context, _inspected, _metadata, _database_type, model_type):
    if migration_context.dialect.name == "sqlite" and isinstance(model_type, Vector):
        return False  # SQLite reflects the portable VECTOR column as NUMERIC.
    return None


url = settings().database_url
if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool, hide_parameters=True)
    with engine.connect() as connection:
        context.configure(
            connection=connection, target_metadata=Base.metadata, compare_type=compare_type
        )
        with context.begin_transaction():
            context.run_migrations()
