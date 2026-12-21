from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from main import app
from services import stories as story_service


def test_story_endpoints_preserve_and_clear_optional_fields(mock_connection):
    initial = {
        "id": 7,
        "name": "Story",
        "description": "Description",
        "status": "Development",
        "project_id": 1,
        "sprint_id": 2,
        "story_points": 5,
    }
    cleared = {**initial, "sprint_id": None, "story_points": None}
    cursor = mock_connection.execute.return_value
    cursor.fetchall.return_value = [initial]
    cursor.fetchone.side_effect = [initial, initial, initial, cleared, cleared, None]
    client = TestClient(app)
    body = {"name": "Story", "description": "Description", "project_id": 1}

    assert client.get("/stories").json() == [initial]
    assert (
        client.post(
            "/stories",
            json={**body, "status": "Development", "sprint_id": 2, "story_points": 5},
        ).json()
        == initial
    )
    assert client.get("/stories/7").json() == initial
    assert client.put("/stories/7", json=body).json() == initial
    assert mock_connection.execute.call_args.args[1] == (
        "Story",
        "Description",
        1,
        False,
        None,
        False,
        None,
        False,
        None,
        7,
    )
    assert (
        client.put(
            "/stories/7", json={**body, "sprint_id": None, "story_points": None}
        ).json()
        == cleared
    )
    assert mock_connection.execute.call_args.args[1] == (
        "Story",
        "Description",
        1,
        False,
        None,
        True,
        None,
        True,
        None,
        7,
    )
    assert client.delete("/stories/7").status_code == 204
    assert client.get("/stories/7").status_code == 404


@pytest.mark.usefixtures("mock_connection")
def test_story_validation_and_documentation():
    client = TestClient(app)
    valid = {"name": "Story", "description": "Description", "project_id": 1}
    for changes in (
        {"name": ""},
        {"description": ""},
        {"project_id": False},
        {"project_id": 2147483648},
        {"sprint_id": 0},
        {"sprint_id": 2147483648},
        {"status": "closed"},
        {"story_points": 0},
        {"story_points": 4},
        {"story_points": True},
        {"story_points": 1.0},
        {"story_points": "1"},
    ):
        assert client.post("/stories", json={**valid, **changes}).status_code == 422
        assert client.put("/stories/7", json={**valid, **changes}).status_code == 422
    assert client.get("/stories/not-an-id").status_code == 422
    schema = client.get("/openapi.json").json()
    path = schema["paths"]["/stories/{story-id}"]
    assert "/stories/{story_id}" not in schema["paths"]
    for method in ("get", "put", "delete"):
        assert path[method]["summary"]
        assert [p["name"] for p in path[method]["parameters"] if p["in"] == "path"] == [
            "story-id"
        ]
    assert (
        "sprint_id"
        not in schema["components"]["schemas"]["StoryUpdateInput"]["required"]
    )
    point_types = schema["components"]["schemas"]["StoryInput"]["properties"][
        "story_points"
    ]["anyOf"]
    assert any(item.get("enum") == [1, 2, 3, 5, 8, 13, 20] for item in point_types)


def test_missing_story_operations_return_404(mock_connection):
    mock_connection.execute.return_value.fetchone.return_value = None
    client = TestClient(app)
    body = {"name": "Story", "description": "Description", "project_id": 1}
    assert client.get("/stories/7").status_code == 404
    assert client.put("/stories/7", json=body).status_code == 404
    assert client.delete("/stories/7").status_code == 404
    mock_connection.commit.assert_not_called()


@pytest.mark.parametrize(
    "constraint,detail",
    [
        ("fk_stories_project", "Project not found"),
        ("fk_stories_sprint", "Sprint not found in project"),
    ],
)
@pytest.mark.parametrize("method,path", [("post", "/stories"), ("put", "/stories/7")])
def test_story_foreign_key_errors(
    mock_connection, monkeypatch, constraint, detail, method, path
):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name=constraint)

    monkeypatch.setattr(story_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    body = {"name": "Story", "description": "Description", "project_id": 1}
    response = getattr(TestClient(app), method)(path, json=body)
    assert response.status_code == 404
    assert response.json() == {"detail": detail}
    mock_connection.rollback.assert_called_once()
    mock_connection.commit.assert_not_called()


def test_unrelated_story_constraint_error_is_not_converted(
    mock_connection, monkeypatch
):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name="other_constraint")

    monkeypatch.setattr(story_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    with pytest.raises(ForeignKeyError):
        TestClient(app).post(
            "/stories",
            json={"name": "Story", "description": "Description", "project_id": 1},
        )
