import os
from datetime import date, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from main import app
from migrations import apply_migrations


def test_task_lifecycle(database):
    with TestClient(app) as client:
        project = client.get("/projects").json()[0]
        assert project["name"] == "Default project"
        assert project["description"] is None
        project_id = project["id"]
        seeded_tasks = client.get("/tasks").json()
        assert [(task["title"], task["completed"]) for task in seeded_tasks] == [
            ("Explore the API documentation", False),
            ("Create your first task", False),
            ("Set up the database", True),
        ]
        assert all(task["project_id"] == project_id for task in seeded_tasks)

        response = client.post(
            "/tasks", json={"title": "Write documentation", "project_id": project_id}
        )
        assert response.status_code == 201
        task = response.json()
        assert task["id"] not in [item["id"] for item in seeded_tasks]
        assert task["title"] == "Write documentation"
        assert task["completed"] is False
        assert task["project_id"] == project_id
        task_id = task["id"]

        assert client.get("/tasks").json() == [*seeded_tasks, task]
        assert client.get(f"/tasks/{task_id}").json() == task
        assert client.delete(f"/tasks/{seeded_tasks[0]['id']}").status_code == 204

        response = client.put(
            f"/tasks/{task_id}",
            json={"title": "Write tests", "completed": True, "project_id": project_id},
        )
        assert response.status_code == 200
        assert response.json() == {
            "id": task_id,
            "title": "Write tests",
            "completed": True,
            "project_id": project_id,
        }

    with TestClient(app) as client:
        assert [task["id"] for task in client.get("/tasks").json()] == [
            seeded_tasks[1]["id"],
            seeded_tasks[2]["id"],
            task_id,
        ]
        assert client.get(f"/tasks/{task_id}").json() == {
            "id": task_id,
            "title": "Write tests",
            "completed": True,
            "project_id": project_id,
        }
        response = client.delete(f"/tasks/{task_id}")
        assert response.status_code == 204
        assert response.content == b""
        assert client.get("/tasks").json() == seeded_tasks[1:]
        assert client.get(f"/tasks/{task_id}").status_code == 404
        assert (
            client.put(
                f"/tasks/{task_id}", json={"title": "Missing", "project_id": project_id}
            ).status_code
            == 404
        )
        assert client.delete(f"/tasks/{task_id}").status_code == 404


def test_invalid_task(database):
    with TestClient(app) as client:
        assert client.post("/tasks", json={"title": ""}).status_code == 422
        assert client.post("/tasks", json={}).status_code == 422
        assert (
            client.post("/tasks", json={"title": "Missing project"}).status_code == 422
        )


def test_projects_and_task_relationship(database):
    with TestClient(app) as client:
        response = client.post(
            "/projects", json={"name": "New project", "description": "First"}
        )
        assert response.status_code == 201
        project_id = response.json()["id"]
        response = client.post(
            "/tasks", json={"title": "Project task", "project_id": project_id}
        )
        assert response.status_code == 201
        task_id = response.json()["id"]
        assert client.delete(f"/projects/{project_id}").status_code == 409
        assert client.get(f"/projects/{project_id}").status_code == 200
        other_project = client.post(
            "/projects", json={"name": "Other project", "description": "Second"}
        )
        other_project_id = other_project.json()["id"]
        response = client.put(
            f"/tasks/{task_id}",
            json={"title": "Project task", "project_id": other_project_id},
        )
        assert response.status_code == 200
        assert response.json()["project_id"] == other_project_id
        assert client.delete(f"/projects/{project_id}").status_code == 204
        assert client.delete(f"/projects/{other_project_id}").status_code == 409
        assert (
            client.post(
                "/tasks", json={"title": "Bad project", "project_id": 2147483647}
            ).status_code
            == 404
        )
        assert (
            client.put(
                f"/tasks/{task_id}",
                json={"title": "Bad project", "project_id": 2147483647},
            ).status_code
            == 404
        )
        assert client.get(f"/tasks/{task_id}").json()["project_id"] == other_project_id
        assert client.delete(f"/tasks/{task_id}").status_code == 204
        assert client.delete(f"/projects/{other_project_id}").status_code == 204


def test_project_names_are_unique(database):
    with TestClient(app) as client:
        first = client.post(
            "/projects", json={"name": "Alpha", "description": "A"}
        ).json()
        second = client.post(
            "/projects", json={"name": "Beta", "description": "B"}
        ).json()
        assert (
            client.post(
                "/projects", json={"name": "Alpha", "description": "A"}
            ).status_code
            == 409
        )
        assert (
            client.post(
                "/projects", json={"name": "alpha", "description": "A"}
            ).status_code
            == 201
        )
        assert (
            client.put(f"/projects/{first['id']}", json={"name": "Alpha"}).status_code
            == 200
        )
        response = client.put(f"/projects/{second['id']}", json={"name": "Alpha"})
        assert response.status_code == 409
        assert response.json() == {"detail": "Project name already exists"}
        assert client.get(f"/projects/{second['id']}").json()["name"] == "Beta"


def test_initial_migrations_create_schema_and_seed_once(database):
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        seeded_sprints = connection.execute(
            "SELECT name, start_date FROM sprints ORDER BY start_date"
        ).fetchall()
        connection.execute(
            "DELETE FROM tasks WHERE title = %s", ("Set up the database",)
        )
        connection.execute(
            "DELETE FROM stories WHERE sprint_id = "
            "(SELECT id FROM sprints WHERE start_date = %s)",
            (date(2026, 11, 3),),
        )
        connection.execute(
            "DELETE FROM sprints WHERE start_date = %s", (date(2026, 11, 3),)
        )
        connection.commit()
        apply_migrations(connection)
        rows = connection.execute(
            "SELECT tasks.title, projects.name FROM tasks "
            "JOIN projects ON projects.id = tasks.project_id ORDER BY tasks.id"
        ).fetchall()
        assert rows == [
            ("Explore the API documentation", "Default project"),
            ("Create your first task", "Default project"),
        ]
        assert (
            connection.execute(
                "SELECT name, start_date FROM sprints ORDER BY start_date"
            ).fetchall()
            == seeded_sprints[1:]
        )
        assert connection.execute(
            "SELECT name FROM schema_migrations ORDER BY name"
        ).fetchall() == [
            ("0001_create_projects.sql",),
            ("0002_unique_project_names.sql",),
            ("0003_create_tasks.sql",),
            ("0004_index_tasks_project.sql",),
            ("0005_create_sprints.sql",),
            ("0006_single_active_sprint.sql",),
            ("0007_seed_default_project.sql",),
            ("0008_seed_tasks.sql",),
            ("0009_seed_python_rest_api_project.sql",),
            ("0010_seed_sprints.sql",),
            ("0011_unique_sprint_project.sql",),
            ("0012_create_stories.sql",),
            ("0013_limit_story_points.sql",),
            ("0014_seed_stories.sql",),
        ]


@pytest.mark.usefixtures("database")
def test_project_description_lifecycle():
    with TestClient(app) as client:
        legacy = client.get("/projects").json()[0]
        assert legacy["description"] is None
        legacy_id = legacy["id"]
        response = client.put(f"/projects/{legacy_id}", json={"name": legacy["name"]})
        assert response.json()["description"] is None
        response = client.put(
            f"/projects/{legacy_id}",
            json={"name": legacy["name"], "description": "Existing project"},
        )
        assert response.json()["description"] == "Existing project"

        response = client.post(
            "/projects", json={"name": "Described", "description": "First"}
        )
        assert response.status_code == 201
        project_id = response.json()["id"]
        response = client.put(f"/projects/{project_id}", json={"name": "Renamed"})
        assert response.json()["description"] == "First"
        response = client.put(
            f"/projects/{project_id}",
            json={"name": "Renamed", "description": "Second"},
        )
        assert response.json()["description"] == "Second"
        assert client.get(f"/projects/{project_id}").json()["description"] == "Second"


@pytest.mark.usefixtures("database")
def test_sprint_schedule_and_constraints():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        today = connection.execute("SELECT CURRENT_DATE").fetchone()[0]
        rows = connection.execute(
            "SELECT id, name, start_date, end_date, state FROM sprints ORDER BY start_date"
        ).fetchall()
        assert len(rows) == 11
        assert rows[0][2] == date(2026, 11, 3)
        assert rows[-1][2:4] == (date(2027, 3, 23), date(2027, 4, 5))
        assert {row[1] for row in rows} == {
            "Guinness Draught",
            "Pilsner Urquell",
            "Sierra Nevada Pale Ale",
            "Chimay Blue",
            "Duvel",
            "Saison Dupont",
            "Hoegaarden White",
            "Orval",
            "Westmalle Tripel",
            "Weihenstephaner Hefeweissbier",
            "Spaten Oktoberfest",
        }
        for index, (_, _, start, end, state) in enumerate(rows):
            assert start == date(2026, 11, 3) + timedelta(days=index * 14)
            assert end == start + timedelta(days=13)
            assert state == (
                "closed" if end < today else "active" if start <= today else "New"
            )

        connection.execute("UPDATE sprints SET state = 'New'")
        connection.execute(
            "UPDATE sprints SET state = 'active' WHERE id = %s", (rows[0][0],)
        )
        with pytest.raises(psycopg.errors.UniqueViolation), connection.transaction():
            connection.execute(
                "UPDATE sprints SET state = 'active' WHERE id = %s", (rows[1][0],)
            )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                "UPDATE sprints SET state = 'bad' WHERE id = %s", (rows[1][0],)
            )
        with pytest.raises(psycopg.errors.GeneratedAlways), connection.transaction():
            connection.execute(
                "UPDATE sprints SET end_date = %s WHERE id = %s",
                (date(2030, 1, 1), rows[1][0]),
            )
        updated_end = connection.execute(
            "UPDATE sprints SET start_date = %s WHERE id = %s RETURNING end_date",
            (date(2030, 1, 1), rows[1][0]),
        ).fetchone()
        assert updated_end == (date(2030, 1, 14),)


@pytest.mark.usefixtures("database")
def test_sprints_are_assigned_to_project():
    with TestClient(app) as client:
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            project = connection.execute(
                "SELECT id, description FROM projects WHERE name = %s",
                ("Python rest api",),
            ).fetchone()
            assert project is not None
            project_id, description = project
            assert description == "Project for the Python REST API."
            assert connection.execute(
                "SELECT count(*) FROM sprints WHERE project_id = %s", (project_id,)
            ).fetchone() == (11,)
            with (
                pytest.raises(psycopg.errors.NotNullViolation),
                connection.transaction(),
            ):
                connection.execute(
                    "INSERT INTO sprints (name, start_date) VALUES (%s, %s)",
                    ("Unassigned", date(2030, 1, 1)),
                )
            with (
                pytest.raises(psycopg.errors.ForeignKeyViolation),
                connection.transaction(),
            ):
                connection.execute(
                    "INSERT INTO sprints (name, start_date, project_id) VALUES (%s, %s, %s)",
                    ("Invalid", date(2030, 1, 1), 2147483647),
                )
        response = client.delete(f"/projects/{project_id}")
        assert response.status_code == 409
        assert response.json() == {"detail": "Project has assigned sprints"}


@pytest.mark.usefixtures("database")
def test_sprint_seed_reuses_existing_project(tmp_path, monkeypatch):
    import migrations

    scripts = [
        item
        for item in migrations.files("migrations").iterdir()
        if item.name.endswith(".sql")
    ]
    for script in scripts:
        if script.name < "0009_":
            (tmp_path / script.name).write_bytes(script.read_bytes())
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        project_id = connection.execute(
            "INSERT INTO projects (name, description) VALUES (%s, %s) RETURNING id",
            ("Python rest api", "Existing description"),
        ).fetchone()[0]
        connection.commit()
        for script in scripts:
            if script.name >= "0009_":
                (tmp_path / script.name).write_bytes(script.read_bytes())
        apply_migrations(connection)
        assert connection.execute(
            "SELECT id, description FROM projects WHERE name = %s",
            ("Python rest api",),
        ).fetchall() == [(project_id, "Existing description")]
        assert connection.execute(
            "SELECT count(*) FROM sprints WHERE project_id = %s", (project_id,)
        ).fetchone() == (11,)


def test_migrations_run_once_and_reject_changes(database, tmp_path, monkeypatch):
    import migrations

    script = tmp_path / "0001_test.sql"
    script.write_text(
        "CREATE TABLE migration_test (value INTEGER);"
        "INSERT INTO migration_test VALUES (1);",
        encoding="utf-8",
    )
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        apply_migrations(connection)
        assert connection.execute("SELECT COUNT(*) FROM migration_test").fetchone() == (
            1,
        )
        script.write_text("SELECT 1;", encoding="utf-8")
        with pytest.raises(RuntimeError, match="Applied migration has changed"):
            apply_migrations(connection)
