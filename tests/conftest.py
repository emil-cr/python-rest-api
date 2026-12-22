from unittest.mock import MagicMock

import pytest

from auth import authenticate_request
from database.connection import get_connection
from main import app


@pytest.fixture
def mock_connection(monkeypatch):
    connection = MagicMock()
    monkeypatch.setitem(app.dependency_overrides, get_connection, lambda: connection)
    monkeypatch.setitem(
        app.dependency_overrides,
        authenticate_request,
        lambda: frozenset({"PROJECT_MANAGER_ROLE"}),
    )
    return connection
