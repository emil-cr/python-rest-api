from hashlib import sha256
from unittest.mock import MagicMock

import pytest

from migrations import apply_migrations


def test_applies_pending_migrations_in_order_and_skips_applied(tmp_path, monkeypatch):
    import migrations

    (tmp_path / "0002_next.sql").write_text("SELECT 2;", encoding="utf-8")
    (tmp_path / "0001_first.sql").write_text("SELECT 1;", encoding="utf-8")
    (tmp_path / "0003_last.sql").write_text("SELECT 3;", encoding="utf-8")
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)
    connection = MagicMock()
    connection.execute.return_value.fetchall.return_value = [
        ("0001_first.sql", sha256(b"SELECT 1;").hexdigest())
    ]

    apply_migrations(connection)

    queries = [call.args[0] for call in connection.execute.call_args_list]
    assert "SELECT 1;" not in queries
    assert queries.count("SELECT 2;") == 1
    assert queries.index("SELECT 2;") < queries.index("SELECT 3;")
    connection.execute.assert_any_call(
        "INSERT INTO schema_migrations (name, checksum) VALUES (%s, %s)",
        ("0002_next.sql", sha256(b"SELECT 2;").hexdigest()),
    )


def test_rejects_modified_migration(tmp_path, monkeypatch):
    import migrations

    (tmp_path / "0001_first.sql").write_text("SELECT 2;", encoding="utf-8")
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)
    connection = MagicMock()
    connection.execute.return_value.fetchall.return_value = [
        ("0001_first.sql", sha256(b"SELECT 1;").hexdigest())
    ]

    with pytest.raises(RuntimeError, match="Applied migration has changed"):
        apply_migrations(connection)

    assert "SELECT 2;" not in [
        call.args[0] for call in connection.execute.call_args_list
    ]


def test_rejects_missing_applied_migration(tmp_path, monkeypatch):
    import migrations

    (tmp_path / "0001_initial.sql").write_text("SELECT 1;", encoding="utf-8")
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)
    connection = MagicMock()
    connection.execute.return_value.fetchall.return_value = [
        ("0001_old.sql", "checksum")
    ]

    with pytest.raises(
        RuntimeError, match="Applied migrations are missing: 0001_old.sql"
    ):
        apply_migrations(connection)

    assert "SELECT 1;" not in [
        call.args[0] for call in connection.execute.call_args_list
    ]
