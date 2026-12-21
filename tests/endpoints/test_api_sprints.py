from datetime import date
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from main import app
from services import sprints as sprint_service


def test_sprint_endpoints(mock_connection):
    initial = {
        "id": 7,
        "name": "Sprint",
        "start_date": date(2030, 1, 1),
        "end_date": date(2030, 1, 14),
        "state": "New",
        "project_id": 1,
    }
    updated = {**initial, "name": "Renamed"}
    cursor = mock_connection.execute.return_value
    cursor.fetchall.return_value = [initial]
    cursor.fetchone.side_effect = [initial, initial, updated, updated, None]
    client = TestClient(app)
    body = {"name": "Sprint", "start_date": "2030-01-01", "project_id": 1}

    assert client.get("/sprints").json()[0]["end_date"] == "2030-01-14"
    assert client.post("/sprints", json=body).status_code == 201
    assert mock_connection.execute.call_args.args[1] == (
        "Sprint",
        date(2030, 1, 1),
        "New",
        1,
    )
    assert client.get("/sprints/7").json()["name"] == "Sprint"
    assert (
        client.put("/sprints/7", json={**body, "name": "Renamed"}).json()["state"]
        == "New"
    )
    assert mock_connection.execute.call_args.args[1] == (
        "Renamed",
        date(2030, 1, 1),
        1,
        False,
        None,
        7,
    )
    assert client.delete("/sprints/7").status_code == 204
    assert client.get("/sprints/7").status_code == 404


@pytest.mark.usefixtures("mock_connection")
def test_sprint_validation_and_documentation():
    client = TestClient(app)
    valid = {"name": "Sprint", "start_date": "2030-01-01", "project_id": 1}
    for changes in (
        {"name": ""},
        {"start_date": "not-a-date"},
        {"start_date": "9999-12-19"},
        {"project_id": 0},
        {"project_id": True},
        {"project_id": 2147483648},
        {"state": "Active"},
        {"end_date": "2030-01-20"},
    ):
        assert client.post("/sprints", json={**valid, **changes}).status_code == 422
        assert client.put("/sprints/7", json={**valid, **changes}).status_code == 422
    assert client.get("/sprints/not-an-id").status_code == 422
    schema = client.get("/openapi.json").json()
    path = schema["paths"]["/sprints/{sprint-id}"]
    assert "/sprints/{sprint_id}" not in schema["paths"]
    for method in ("get", "put", "delete"):
        assert path[method]["summary"]
        assert [p["name"] for p in path[method]["parameters"] if p["in"] == "path"] == [
            "sprint-id"
        ]
    assert (
        "end_date" not in schema["components"]["schemas"]["SprintInput"]["properties"]
    )


def test_missing_sprint_operations_return_404(mock_connection):
    mock_connection.execute.return_value.fetchone.return_value = None
    client = TestClient(app)
    body = {"name": "Sprint", "start_date": "2030-01-01", "project_id": 1}
    assert client.get("/sprints/7").status_code == 404
    assert client.put("/sprints/7", json=body).status_code == 404
    assert client.delete("/sprints/7").status_code == 404
    mock_connection.commit.assert_not_called()


@pytest.mark.parametrize(
    "error_name,method,path,expected_status,detail",
    [
        ("sprints_single_active", "post", "/sprints", 409, "Another sprint is active"),
        ("fk_sprints_project", "post", "/sprints", 404, "Project not found"),
        ("fk_stories_sprint", "put", "/sprints/7", 409, "Sprint has assigned stories"),
        (
            "fk_stories_sprint",
            "delete",
            "/sprints/7",
            409,
            "Sprint has assigned stories",
        ),
    ],
)
def test_sprint_constraint_errors(
    mock_connection, monkeypatch, error_name, method, path, expected_status, detail
):
    class ConstraintError(Exception):
        diag = SimpleNamespace(constraint_name=error_name)

    error_type = (
        "UniqueViolation"
        if error_name == "sprints_single_active"
        else "ForeignKeyViolation"
    )
    monkeypatch.setattr(sprint_service, error_type, ConstraintError)
    mock_connection.execute.side_effect = ConstraintError
    body = {"name": "Sprint", "start_date": "2030-01-01", "project_id": 1}
    request = getattr(TestClient(app), method)
    response = request(path) if method == "delete" else request(path, json=body)
    assert response.status_code == expected_status
    assert response.json() == {"detail": detail}
    mock_connection.rollback.assert_called_once()
    mock_connection.commit.assert_not_called()


def test_unrelated_sprint_constraint_error_is_not_converted(
    mock_connection, monkeypatch
):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name="other_constraint")

    monkeypatch.setattr(sprint_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    with pytest.raises(ForeignKeyError):
        TestClient(app).post(
            "/sprints",
            json={"name": "Sprint", "start_date": "2030-01-01", "project_id": 1},
        )
