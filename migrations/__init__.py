from hashlib import sha256
from importlib.resources import files

from psycopg import Connection
from psycopg.rows import TupleRow


def apply_migrations(connection: Connection[TupleRow]) -> None:
    scripts = sorted(
        (item for item in files("migrations").iterdir() if item.name.endswith(".sql")),
        key=lambda item: item.name,
    )
    with connection.transaction():
        connection.execute("SELECT pg_advisory_xact_lock(1946120221)")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                name TEXT PRIMARY KEY,
                checksum TEXT NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        applied = dict(
            connection.execute(
                "SELECT name, checksum FROM schema_migrations"
            ).fetchall()
        )
        missing = sorted(set(applied) - {script.name for script in scripts})
        if missing:
            raise RuntimeError(f"Applied migrations are missing: {', '.join(missing)}")
        for script in scripts:
            content = script.read_text(encoding="utf-8").replace("\r\n", "\n")
            checksum = sha256(content.encode("utf-8")).hexdigest()
            if script.name in applied:
                if applied[script.name] != checksum:
                    raise RuntimeError(f"Applied migration has changed: {script.name}")
                continue
            connection.execute(content)
            connection.execute(
                "INSERT INTO schema_migrations (name, checksum) VALUES (%s, %s)",
                (script.name, checksum),
            )
