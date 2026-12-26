"""Check the application database and rerun the budget flow in a new test process."""
import sys
from pathlib import Path

import pytest
from sqlalchemy import event, text

from app.database.session import get_engine


def report_failure(context):
    # Do not print credentials, SQL statements, bound parameters or driver messages.
    error = context.original_exception
    print(f"Database driver error: {type(error).__name__}, disconnect={context.is_disconnect}")


def main(report):
    try:
        engine = get_engine()
        event.listen(engine, "handle_error", report_failure)
        with engine.connect() as connection:
            if connection.scalar(text("SELECT 1")) != 1:
                raise RuntimeError("Unexpected response")
            for table in ("restaurants", "dishes"):
                if not connection.scalar(text(f"SELECT 1 FROM {table} LIMIT 1")):
                    raise SystemExit(f"Empty {table} table. Check the test database.")
    except Exception as exc:
        raise SystemExit(f"Database preflight failed ({type(exc).__name__}). "
                         "Check the connection and seeded test database.") from None

    print("Database and catalogue responded. Running the budget and service tests.", flush=True)
    return pytest.main([
        "tests/test_auth.py::test_local_budget_reply",
        "tests/test_release_gate.py",
        "-q", "--tb=short", "--show-capture=stdout",
        f"--junitxml={report / 'budget-and-service.xml'}",
    ])


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.recheck_budget REPORT_DIRECTORY")
    raise SystemExit(main(Path(sys.argv[1])))
