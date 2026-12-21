import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.mark.usefixtures("database")
def test_story_api_lifecycle_and_project_sprint_consistency():
    with TestClient(app) as client:
        projects = client.get("/projects").json()
        project_id = next(p["id"] for p in projects if p["name"] == "Python rest api")
        other_project_id = next(
            p["id"] for p in projects if p["name"] == "Default project"
        )
        sprint_id = next(
            sprint["id"]
            for sprint in client.get("/sprints").json()
            if sprint["project_id"] == project_id
        )
        payload = {
            "name": "API story",
            "description": "Description",
            "project_id": project_id,
            "sprint_id": sprint_id,
            "story_points": 8,
        }
        response = client.post("/stories", json=payload)
        assert response.status_code == 201
        story = response.json()
        story_id = story["id"]
        assert story["status"] == "New"
        assert story in client.get("/stories").json()
        assert client.get(f"/stories/{story_id}").json() == story

        updated = {
            "name": "Updated story",
            "description": "Updated",
            "project_id": project_id,
        }
        response = client.put(
            f"/stories/{story_id}", json={**updated, "status": "Development"}
        )
        assert response.status_code == 200
        assert response.json()["sprint_id"] == sprint_id
        assert response.json()["story_points"] == 8
        assert response.json()["status"] == "Development"
        for status in (
            "New",
            "In preparation",
            "Development",
            "Test",
            "Completed",
            "Closed",
        ):
            response = client.put(
                f"/stories/{story_id}", json={**updated, "status": status}
            )
            assert response.status_code == 200
            assert response.json()["status"] == status
        response = client.put(
            f"/stories/{story_id}", json={**updated, "status": "Development"}
        )
        assert response.status_code == 200
        for points in (1, 2, 3, 5, 8, 13, 20):
            response = client.put(
                f"/stories/{story_id}", json={**updated, "story_points": points}
            )
            assert response.status_code == 200
            assert response.json()["story_points"] == points
            assert response.json()["status"] == "Development"
            assert response.json()["sprint_id"] == sprint_id

        response = client.put(
            f"/stories/{story_id}", json={**updated, "project_id": other_project_id}
        )
        assert response.status_code == 404
        assert response.json()["detail"] == "Sprint not found in project"
        assert client.get(f"/stories/{story_id}").json()["project_id"] == project_id
        response = client.put(
            f"/stories/{story_id}",
            json={
                **updated,
                "project_id": other_project_id,
                "sprint_id": None,
                "story_points": None,
            },
        )
        assert response.status_code == 200
        assert response.json()["sprint_id"] is None
        assert response.json()["story_points"] is None
        assert response.json()["status"] == "Development"
        assert (
            client.post(
                "/stories", json={**payload, "project_id": other_project_id}
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/stories",
                json={**payload, "project_id": 2147483647, "sprint_id": None},
            ).status_code
            == 404
        )
        assert client.delete(f"/stories/{story_id}").status_code == 204
        assert client.get(f"/stories/{story_id}").status_code == 404
        assert client.delete(f"/stories/{story_id}").status_code == 404
