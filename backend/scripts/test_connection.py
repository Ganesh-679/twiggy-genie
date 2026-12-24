import os
import ssl
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


ROOT_DIR = Path(__file__).resolve().parents[2]

load_dotenv(ROOT_DIR / ".env")


def test_connection():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise RuntimeError("DATABASE_URL is missing from .env")

    engine = None

    try:
        url = make_url(database_url)

        url = url.set(
            drivername="postgresql+pg8000"
        )

        url = url.difference_update_query(
            ["sslmode", "channel_binding"]
        )

        ssl_context = ssl.create_default_context()

        engine = create_engine(
            url,
            connect_args={
                "ssl_context": ssl_context,
                "timeout": 15
            },
            pool_pre_ping=True
        )

        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT current_database(), version()")
            )

            database, version = result.one()

            print("Database connection successful!")
            print("Database:", database)
            print("PostgreSQL version:", version)

    except Exception as error:
        print("Database connection failed.")
        print("Error type:", type(error).__name__)
        raise SystemExit(1) from None

    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    test_connection()