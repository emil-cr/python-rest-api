from types import SimpleNamespace

from fastapi.testclient import TestClient

from main import app
from services import tasks as task_service


def test_task_endpoints(mock_connection):
    initial = {"id": 7, "title": "Original", "completed": False, "project_id": 1}
    updated = {"id": 7, "title": "Updated", "completed": True, "project_id": 1}
    cursor = mock_connection.execute.return_value
    cursor.fetchall.return_value = [initial]
    cursor.fetchone.side_effect = [initial, initial, updated, updated, None, None, None]

    client = TestClient(app)
    assert client.post("/tasks", json={"title": "Original"}).status_code == 422
    assert client.get("/tasks").json() == [initial]
    response = client.post("/tasks", json={"title": "Original", "project_id": 1})
    assert response.status_code == 201
    assert response.json() == initial
    assert client.get("/tasks/7").json() == initial
    response = client.put(
        "/tasks/7", json={"title": "Updated", "completed": True, "project_id": 1}
    )
    assert response.status_code == 200
    assert response.json() == updated
    response = client.delete("/tasks/7")
    assert response.status_code == 204
    assert response.content == b""
    response = client.get("/tasks/7")
    assert response.status_code == 404
    assert response.json() == {"detail": "Task not found"}
    assert (
        client.put("/tasks/7", json={"title": "Missing", "project_id": 1}).status_code
        == 404
    )
    assert client.delete("/tasks/7").status_code == 404
    assert mock_connection.commit.call_count == 3


def test_task_project_not_found(mock_connection, monkeypatch):
    class ForeignKeyError(Exception):
        diag = SimpleNamespace(constraint_name="fk_tasks_project")

    monkeypatch.setattr(task_service, "ForeignKeyViolation", ForeignKeyError)
    mock_connection.execute.side_effect = ForeignKeyError
    client = TestClient(app)
    task = {"title": "Task", "project_id": 42}
    assert client.post("/tasks", json=task).status_code == 404
    assert client.put("/tasks/7", json=task).status_code == 404
    assert mock_connection.rollback.call_count == 2
    mock_connection.commit.assert_not_called()


def test_openapi_documents_endpoints():
    schema = TestClient(app).get("/openapi.json").json()
    paths = schema["paths"]
    for path in ("/tasks", "/projects"):
        for method in ("get", "post"):
            assert paths[path][method]["description"]
    for path in ("/tasks/{task-id}", "/projects/{project-id}"):
        for method in ("get", "put", "delete"):
            operation = paths[path][method]
            assert operation["description"]
            assert "404" in operation["responses"]
    assert "409" in paths["/projects/{project-id}"]["delete"]["responses"]
    fields = schema["components"]["schemas"]["TaskInput"]["properties"]
    assert fields["project_id"]["description"] == "ID of an existing project."


def test_openapi_summaries():
    paths = TestClient(app).get("/openapi.json").json()["paths"]
    expected = {
        "/tasks": {"get": "List all tasks", "post": "Create a task"},
        "/tasks/{task-id}": {
            "get": "Get a task by ID",
            "put": "Replace a task",
            "delete": "Remove a task",
        },
        "/projects": {"get": "List all projects", "post": "Create a project"},
        "/projects/{project-id}": {
            "get": "Get a project by ID",
            "put": "Update a project",
            "delete": "Remove a project",
        },
    }
    for path, methods in expected.items():
        for method, summary in methods.items():
            assert paths[path][method]["summary"] == summary


def test_openapi_uses_hyphenated_path_parameters():
    client = TestClient(app)
    paths = client.get("/openapi.json").json()["paths"]
    for resource, alias in (("tasks", "task-id"), ("projects", "project-id")):
        path = f"/{resource}/{{{alias}}}"
        assert f"/{resource}/{{{alias.replace('-', '_')}}}" not in paths
        for method in ("get", "put", "delete"):
            parameters = paths[path][method]["parameters"]
            assert [p["name"] for p in parameters if p["in"] == "path"] == [alias]
    assert client.get("/openapi.json").json()["paths"] == paths
