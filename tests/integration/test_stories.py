import os

import psycopg
import pytest
from fastapi.testclient import TestClient

from main import app
from migrations import apply_migrations


def stage_story_seed(tmp_path, monkeypatch):
    import migrations

    scripts = [
        item
        for item in migrations.files("migrations").iterdir()
        if item.name.endswith(".sql")
    ]
    for script in scripts:
        if script.name < "0014_":
            (tmp_path / script.name).write_bytes(script.read_bytes())
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)
    return [script for script in scripts if script.name >= "0014_"]


@pytest.mark.usefixtures("database")
def test_seeded_stories_have_50_points_and_matching_status():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        sprints = connection.execute(
            "SELECT id, project_id, start_date, state FROM sprints ORDER BY start_date"
        ).fetchall()
        stories = connection.execute(
            "SELECT id, sprint_id, project_id, name, description, status, story_points "
            "FROM stories ORDER BY id"
        ).fetchall()
        active = next((sprint for sprint in sprints if sprint[3] == "active"), None)
        assert len(sprints) == 11
        for sprint_id, project_id, start, state in sprints:
            batch = [story for story in stories if story[1] == sprint_id]
            assert batch
            assert sum(story[6] for story in batch) == 50
            assert all(story[2] == project_id for story in batch)
            assert all(story[3] and story[4] for story in batch)
            assert len({story[3] for story in batch}) == len(batch)
            assert all(story[6] in (1, 2, 3, 5, 8, 13, 20) for story in batch)
            if active is None:
                expected_status = "Closed" if state == "closed" else "New"
            elif sprint_id == active[0]:
                expected_status = "Development"
            else:
                expected_status = "Closed" if start < active[2] else "New"
            assert all(story[5] == expected_status for story in batch)

        connection.execute("DELETE FROM stories WHERE id = %s", (stories[0][0],))
        connection.commit()
        apply_migrations(connection)
        assert connection.execute("SELECT count(*) FROM stories").fetchone() == (
            len(stories) - 1,
        )


@pytest.mark.usefixtures("database")
def test_story_seed_skips_occupied_sprints(tmp_path, monkeypatch):
    scripts = stage_story_seed(tmp_path, monkeypatch)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        sprints = connection.execute(
            "SELECT id, project_id, start_date FROM sprints ORDER BY start_date"
        ).fetchall()
        connection.execute("UPDATE sprints SET state = 'New'")
        connection.execute(
            "UPDATE sprints SET state = 'active' WHERE id = %s", (sprints[4][0],)
        )
        connection.execute(
            "INSERT INTO stories (name, description, status, project_id, sprint_id, story_points) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            ("Existing", "Keep this story", "Test", sprints[0][1], sprints[0][0], 3),
        )
        connection.commit()
        for script in scripts:
            (tmp_path / script.name).write_bytes(script.read_bytes())
        apply_migrations(connection)

        assert connection.execute(
            "SELECT name, status, story_points FROM stories WHERE sprint_id = %s",
            (sprints[0][0],),
        ).fetchall() == [("Existing", "Test", 3)]
        for index, (sprint_id, project_id, _) in enumerate(sprints[1:], start=1):
            batch = connection.execute(
                "SELECT project_id, status, story_points FROM stories WHERE sprint_id = %s",
                (sprint_id,),
            ).fetchall()
            expected_status = (
                "Closed" if index < 4 else "Development" if index == 4 else "New"
            )
            assert sum(row[2] for row in batch) == 50
            assert all(
                row[0] == project_id and row[1] == expected_status for row in batch
            )


@pytest.mark.usefixtures("database")
def test_story_seed_uses_sprint_states_when_no_sprint_is_active(tmp_path, monkeypatch):
    scripts = stage_story_seed(tmp_path, monkeypatch)
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        connection.execute("UPDATE sprints SET state = 'New'")
        connection.execute(
            "UPDATE sprints SET state = 'closed' WHERE start_date = %s", ("2026-11-03",)
        )
        connection.commit()
        for script in scripts:
            (tmp_path / script.name).write_bytes(script.read_bytes())
        apply_migrations(connection)
        counts = connection.execute(
            "SELECT sprints.state, stories.status, count(*) FROM stories "
            "JOIN sprints ON stories.sprint_id = sprints.id "
            "GROUP BY sprints.state, stories.status"
        ).fetchall()
        assert {(state, status) for state, status, _ in counts} == {
            ("closed", "Closed"),
            ("New", "New"),
        }


@pytest.mark.usefixtures("database")
def test_story_status_points_and_relationships():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        project_id = connection.execute(
            "SELECT id FROM projects WHERE name = %s", ("Python rest api",)
        ).fetchone()[0]
        other_project_id = connection.execute(
            "SELECT id FROM projects WHERE name = %s", ("Default project",)
        ).fetchone()[0]
        sprint_id = connection.execute(
            "INSERT INTO sprints (name, start_date, project_id) "
            "VALUES (%s, %s, %s) RETURNING id",
            ("Story test sprint", "2030-01-01", project_id),
        ).fetchone()[0]
        story_id, status, points = connection.execute(
            "INSERT INTO stories (name, description, project_id, sprint_id) "
            "VALUES (%s, %s, %s, %s) RETURNING id, status, story_points",
            ("Assigned", "Description", project_id, sprint_id),
        ).fetchone()
        assert status == "New"
        assert points is None

        for status in (
            "New",
            "In preparation",
            "Development",
            "Test",
            "Completed",
            "Closed",
        ):
            connection.execute(
                "INSERT INTO stories (name, description, project_id, status, story_points) "
                "VALUES (%s, %s, %s, %s, %s)",
                ("Unassigned", "Description", project_id, status, 1),
            )

        assert connection.execute(
            "UPDATE stories SET story_points = %s WHERE id = %s RETURNING story_points",
            (5, story_id),
        ).fetchone() == (5,)
        with pytest.raises(psycopg.errors.NotNullViolation), connection.transaction():
            connection.execute(
                "INSERT INTO stories (name, project_id) VALUES (%s, %s)",
                ("Missing description", project_id),
            )
        with pytest.raises(psycopg.errors.NotNullViolation), connection.transaction():
            connection.execute(
                "INSERT INTO stories (name, description) VALUES (%s, %s)",
                ("Missing project", "Description"),
            )
        with (
            pytest.raises(psycopg.errors.ForeignKeyViolation),
            connection.transaction(),
        ):
            connection.execute(
                "INSERT INTO stories (name, description, project_id) VALUES (%s, %s, %s)",
                ("Unknown project", "Description", 2147483647),
            )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                "UPDATE stories SET status = %s WHERE id = %s", ("Invalid", story_id)
            )
        with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
            connection.execute(
                "UPDATE stories SET story_points = %s WHERE id = %s", (-1, story_id)
            )
        with (
            pytest.raises(psycopg.errors.ForeignKeyViolation),
            connection.transaction(),
        ):
            connection.execute(
                "UPDATE stories SET project_id = %s WHERE id = %s",
                (other_project_id, story_id),
            )
        with (
            pytest.raises(psycopg.errors.ForeignKeyViolation),
            connection.transaction(),
        ):
            connection.execute(
                "UPDATE stories SET sprint_id = %s WHERE id = %s",
                (2147483647, story_id),
            )
        with (
            pytest.raises(psycopg.errors.ForeignKeyViolation),
            connection.transaction(),
        ):
            connection.execute("DELETE FROM sprints WHERE id = %s", (sprint_id,))
        with (
            pytest.raises(psycopg.errors.ForeignKeyViolation),
            connection.transaction(),
        ):
            connection.execute(
                "UPDATE sprints SET project_id = %s WHERE id = %s",
                (other_project_id, sprint_id),
            )
        connection.execute(
            "UPDATE stories SET sprint_id = NULL WHERE id = %s", (story_id,)
        )
        connection.execute("DELETE FROM sprints WHERE id = %s", (sprint_id,))


@pytest.mark.usefixtures("database")
def test_project_with_stories_cannot_be_deleted():
    with TestClient(app) as client:
        response = client.post(
            "/projects", json={"name": "Story project", "description": "Description"}
        )
        assert response.status_code == 201
        project_id = response.json()["id"]
        with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
            connection.execute(
                "INSERT INTO stories (name, description, project_id) VALUES (%s, %s, %s)",
                ("Story", "Description", project_id),
            )
        response = client.delete(f"/projects/{project_id}")
        assert response.status_code == 409
        assert response.json() == {"detail": "Project has assigned stories"}


@pytest.mark.usefixtures("database")
def test_story_points_accept_only_allowed_values():
    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        story_id = connection.execute(
            "INSERT INTO stories (name, description, project_id) "
            "SELECT %s, %s, id FROM projects WHERE name = %s RETURNING id",
            ("Story", "Description", "Python rest api"),
        ).fetchone()[0]
        for points in (1, 2, 3, 5, 8, 13, 20, None):
            assert connection.execute(
                "UPDATE stories SET story_points = %s WHERE id = %s "
                "RETURNING story_points",
                (points, story_id),
            ).fetchone() == (points,)
        for points in (-1, 0, 4, 6, 21):
            with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
                connection.execute(
                    "UPDATE stories SET story_points = %s WHERE id = %s",
                    (points, story_id),
                )


@pytest.mark.usefixtures("database")
def test_story_points_migration_rejects_existing_invalid_values(tmp_path, monkeypatch):
    import migrations

    scripts = [
        item
        for item in migrations.files("migrations").iterdir()
        if item.name.endswith(".sql")
    ]
    for script in scripts:
        if script.name < "0013_":
            (tmp_path / script.name).write_bytes(script.read_bytes())
    monkeypatch.setattr(migrations, "files", lambda _: tmp_path)

    with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
        apply_migrations(connection)
        story_id = connection.execute(
            "INSERT INTO stories (name, description, project_id, story_points) "
            "SELECT %s, %s, id, %s FROM projects WHERE name = %s RETURNING id",
            ("Story", "Description", 0, "Python rest api"),
        ).fetchone()[0]
        connection.commit()
        for script in scripts:
            if script.name >= "0013_":
                (tmp_path / script.name).write_bytes(script.read_bytes())
        with pytest.raises(psycopg.errors.CheckViolation):
            apply_migrations(connection)
        assert connection.execute(
            "SELECT story_points FROM stories WHERE id = %s", (story_id,)
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM schema_migrations WHERE name = %s",
            ("0013_limit_story_points.sql",),
        ).fetchone() == (0,)
        connection.execute(
            "UPDATE stories SET story_points = NULL WHERE id = %s", (story_id,)
        )
        connection.commit()
        apply_migrations(connection)
