from unittest.mock import MagicMock

import pytest

from database.connection import get_connection
from main import app


@pytest.fixture
def mock_connection(monkeypatch):
    connection = MagicMock()
    monkeypatch.setitem(app.dependency_overrides, get_connection, lambda: connection)
    return connection
