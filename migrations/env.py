from alembic import context

from memory.sql_models import Base
from memory.sql_store import get_engine

config = context.config


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Migrations require a database connection.")
elif connection := config.attributes.get("connection"):
    migrate(connection)
else:
    with get_engine().connect() as connection:
        migrate(connection)
