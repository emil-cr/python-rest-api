import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from auth import authenticate_request
from main import app


@pytest.fixture
def database(monkeypatch):
    monkeypatch.setitem(
        app.dependency_overrides,
        authenticate_request,
        lambda: frozenset({"PROJECT_MANAGER_ROLE"}),
    )
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.fail("Set DATABASE_URL to a PostgreSQL database for integration tests")
    schema = f"test_{uuid4().hex}"
    with psycopg.connect(url, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        try:
            monkeypatch.setenv(
                "DATABASE_URL", make_conninfo(url, options=f"-c search_path={schema}")
            )
            yield
        finally:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )
