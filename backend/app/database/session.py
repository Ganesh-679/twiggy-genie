import os
import ssl

from pathlib import Path
from functools import lru_cache

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool


ROOT_DIR = Path(__file__).resolve().parents[3]

load_dotenv(ROOT_DIR / ".env")


def build_engine(migration: bool = False) -> Engine:

    variable = (
        "DATABASE_URL_DIRECT"
        if migration
        else "DATABASE_URL"
    )

    database_url = os.getenv(variable)

    if not database_url:
        raise RuntimeError(f"{variable} is missing")

    url = make_url(database_url)

    url = url.set(drivername="postgresql+pg8000")

    url = url.difference_update_query(
        ["sslmode", "channel_binding"]
    )

    options = {
        "connect_args": {
            "ssl_context": ssl.create_default_context(),
            "timeout": 15
        },
        "hide_parameters": True
    }

    if migration:
        options["poolclass"] = NullPool

    else:
        options["pool_pre_ping"] = True
        options["pool_size"] = 5
        options["max_overflow"] = 5

    return create_engine(url, **options)


@lru_cache
def get_engine() -> Engine:
    return build_engine()


def get_db():

    with Session(get_engine()) as session:
        try:
            yield session

        except Exception:
            session.rollback()
            raise