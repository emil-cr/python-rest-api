import pytest
from fastapi.testclient import TestClient

from main import app


@pytest.mark.usefixtures("database")
def test_sprint_api_lifecycle_and_conflicts():
    with TestClient(app) as client:
        projects = client.get("/projects").json()
        project_id = next(p["id"] for p in projects if p["name"] == "Python rest api")
        other_project_id = next(
            p["id"] for p in projects if p["name"] == "Default project"
        )
        sprints = client.get("/sprints").json()
        active = next(
            (sprint for sprint in sprints if sprint["state"] == "active"), None
        )
        if active:
            response = client.put(
                f"/sprints/{active['id']}",
                json={
                    "name": active["name"],
                    "start_date": active["start_date"],
                    "project_id": active["project_id"],
                    "state": "closed",
                },
            )
            assert response.status_code == 200

        payload = {
            "name": "API sprint",
            "start_date": "2030-01-01",
            "project_id": project_id,
            "state": "active",
        }
        response = client.post("/sprints", json=payload)
        assert response.status_code == 201
        active_id = response.json()["id"]
        assert response.json()["end_date"] == "2030-01-14"
        assert client.post("/sprints", json=payload).status_code == 409

        response = client.post(
            "/sprints", json={**payload, "name": "Second sprint", "state": "New"}
        )
        assert response.status_code == 201
        sprint_id = response.json()["id"]
        updated = {
            "name": "Updated sprint",
            "start_date": "2030-02-01",
            "project_id": project_id,
        }
        response = client.put(f"/sprints/{sprint_id}", json=updated)
        assert response.status_code == 200
        assert response.json()["state"] == "New"
        assert response.json()["end_date"] == "2030-02-14"
        response = client.put(
            f"/sprints/{sprint_id}", json={**updated, "state": "active"}
        )
        assert response.status_code == 409
        assert client.get(f"/sprints/{sprint_id}").json()["state"] == "New"
        assert (
            client.post(
                "/sprints", json={**payload, "project_id": 2147483647, "state": "New"}
            ).status_code
            == 404
        )

        response = client.post(
            "/stories",
            json={
                "name": "Assigned story",
                "description": "Description",
                "project_id": project_id,
                "sprint_id": sprint_id,
            },
        )
        assert response.status_code == 201
        story_id = response.json()["id"]
        assert client.delete(f"/sprints/{sprint_id}").status_code == 409
        assert (
            client.put(
                f"/sprints/{sprint_id}",
                json={**updated, "project_id": other_project_id},
            ).status_code
            == 409
        )
        assert (
            client.put(
                f"/stories/{story_id}",
                json={
                    "name": "Assigned story",
                    "description": "Description",
                    "project_id": project_id,
                    "sprint_id": None,
                },
            ).status_code
            == 200
        )
        assert client.delete(f"/sprints/{sprint_id}").status_code == 204
        assert client.get(f"/sprints/{sprint_id}").status_code == 404
        assert client.delete(f"/sprints/{active_id}").status_code == 204
