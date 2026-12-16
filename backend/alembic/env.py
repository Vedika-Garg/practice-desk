from alembic import context
from app.db import engine
from app.models import Base
from app import tables  # Register SQLAlchemy Core tables for schema drift checks.

with engine.connect() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
