import os
from collections.abc import Iterator

import psycopg
from psycopg import Connection
from psycopg.rows import DictRow, dict_row

from migrations import apply_migrations


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL must be set")
    return url


def initialize_database() -> None:
    with psycopg.connect(database_url()) as connection:
        apply_migrations(connection)


def get_connection() -> Iterator[Connection[DictRow]]:
    with psycopg.connect(database_url(), row_factory=dict_row) as connection:
        yield connection
