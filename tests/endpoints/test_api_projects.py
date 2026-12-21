from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from main import app
from services import projects as project_service


def test_project_endpoints(mock_connection):
    initial = {"id": 4, "name": "New project", "description": "Original description"}
    updated = {"id": 4, "name": "Renamed", "description": "Original description"}
    cursor = mock_connection.execute.return_value
    cursor.fetchall.return_value = [initial]
    cursor.fetchone.side_effect = [initial, initial, updated, updated, None, None, None]

    client = TestClient(app)
    assert client.get("/projects").json() == [initial]
    response = client.post(
        "/projects", json={"name": "New project", "description": "Original description"}
    )
    assert response.status_code == 201
    assert response.json() == initial
    assert client.get("/projects/4").json() == initial
    response = client.put("/projects/4", json={"name": "Renamed"})
    assert response.status_code == 200
    assert response.json() == updated
    assert client.delete("/projects/4").status_code == 204
    assert client.get("/projects/4").status_code == 404
    assert client.put("/projects/4", json={"name": "Missing"}).status_code == 404
    assert client.delete("/projects/4").status_code == 404
    assert (
        client.post("/projects", json={"name": "", "description": "Text"}).status_code
        == 422
    )
    assert mock_connection.commit.call_count == 3


def test_project_with_tasks_cannot_be_deleted(mock_connection, monkeypatch):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name="fk_tasks_project")

    monkeypatch.setattr(project_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    response = TestClient(app).delete("/projects/42")
    assert response.status_code == 409
    assert response.json() == {"detail": "Project has assigned tasks"}
    mock_connection.rollback.assert_called_once()
    mock_connection.commit.assert_not_called()


def test_project_with_sprints_cannot_be_deleted(mock_connection, monkeypatch):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name="fk_sprints_project")

    monkeypatch.setattr(project_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    response = TestClient(app).delete("/projects/42")
    assert response.status_code == 409
    assert response.json() == {"detail": "Project has assigned sprints"}
    mock_connection.rollback.assert_called_once()
    mock_connection.commit.assert_not_called()


def test_project_with_stories_cannot_be_deleted(mock_connection, monkeypatch):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name="fk_stories_project")

    monkeypatch.setattr(project_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    response = TestClient(app).delete("/projects/42")
    assert response.status_code == 409
    assert response.json() == {"detail": "Project has assigned stories"}
    mock_connection.rollback.assert_called_once()
    mock_connection.commit.assert_not_called()


@pytest.mark.parametrize("method,path", [("post", "/projects"), ("put", "/projects/4")])
def test_duplicate_project_name_returns_conflict(
    mock_connection, monkeypatch, method, path
):
    class DuplicateNameError(Exception):
        diag = SimpleNamespace(constraint_name="projects_name_unique")

    monkeypatch.setattr(project_service, "UniqueViolation", DuplicateNameError)
    mock_connection.execute.side_effect = DuplicateNameError
    response = getattr(TestClient(app), method)(
        path, json={"name": "Duplicate", "description": "Text"}
    )
    assert response.status_code == 409
    assert response.json() == {"detail": "Project name already exists"}
    mock_connection.rollback.assert_called_once()
    mock_connection.commit.assert_not_called()


def test_unrelated_unique_violation_is_not_converted(mock_connection, monkeypatch):
    class OtherUniqueError(Exception):
        diag = SimpleNamespace(constraint_name="other_constraint")

    monkeypatch.setattr(project_service, "UniqueViolation", OtherUniqueError)
    mock_connection.execute.side_effect = OtherUniqueError
    with pytest.raises(OtherUniqueError):
        TestClient(app).post(
            "/projects", json={"name": "Project", "description": "Text"}
        )


@pytest.mark.usefixtures("mock_connection")
def test_project_description_validation_and_openapi():
    client = TestClient(app)
    for description in ("", "x" * 2001, None):
        body = {"name": "Project", "description": description}
        assert client.post("/projects", json=body).status_code == 422
        assert client.put("/projects/4", json=body).status_code == 422
    assert client.post("/projects", json={"name": "Project"}).status_code == 422

    schema = client.get("/openapi.json").json()["components"]["schemas"]
    assert "description" in schema["ProjectInput"]["required"]
    assert "description" not in schema["ProjectUpdateInput"]["required"]
    assert schema["ProjectUpdateInput"]["properties"]["description"]["type"] == "string"


def test_project_description_create_and_update(mock_connection):
    client = TestClient(app)
    cursor = mock_connection.execute.return_value
    created = {"id": 4, "name": "Project", "description": "x" * 2000}
    updated = {"id": 4, "name": "Project", "description": "Changed"}
    legacy = {"id": 5, "name": "Legacy", "description": None}
    cursor.fetchone.side_effect = [created, updated, updated, legacy]

    assert (
        client.post(
            "/projects", json={"name": "Project", "description": "x" * 2000}
        ).json()
        == created
    )
    assert mock_connection.execute.call_args.args[1] == ("Project", "x" * 2000)
    assert (
        client.put(
            "/projects/4", json={"name": "Project", "description": "Changed"}
        ).json()
        == updated
    )
    assert mock_connection.execute.call_args.args[1] == ("Project", True, "Changed", 4)
    assert client.put("/projects/4", json={"name": "Project"}).json() == updated
    assert mock_connection.execute.call_args.args[1] == ("Project", False, None, 4)
    assert client.get("/projects/5").json() == legacy
