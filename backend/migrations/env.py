from logging.config import fileConfig

from alembic import context

from app.database.base import Base
from app.database.session import build_engine
from app.models import (
    Restaurant,
    Dish,
    User,
    UserProfile,
    Address,
)


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


def run_migrations_online():

    engine = build_engine(migration=True)

    try:
        with engine.connect() as connection:

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        engine.dispose()


if context.is_offline_mode():
    raise RuntimeError(
        "Offline migrations are not configured."
    )

run_migrations_online()