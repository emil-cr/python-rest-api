from typing import Literal

from psycopg import Connection
from psycopg.rows import DictRow

StoryStatus = Literal[
    "New", "In preparation", "Development", "Test", "Completed", "Closed"
]
StoryPoints = Literal[1, 2, 3, 5, 8, 13, 20]


def list_stories(connection: Connection[DictRow]) -> list[DictRow]:
    return connection.execute(
        "SELECT id, name, description, status, project_id, sprint_id, story_points "
        "FROM stories ORDER BY id"
    ).fetchall()


def create_story(
    connection: Connection[DictRow],
    name: str,
    description: str,
    status: StoryStatus,
    project_id: int,
    sprint_id: int | None,
    story_points: StoryPoints | None,
) -> DictRow | None:
    return connection.execute(
        "INSERT INTO stories (name, description, status, project_id, sprint_id, story_points) "
        "VALUES (%s, %s, %s, %s, %s, %s) "
        "RETURNING id, name, description, status, project_id, sprint_id, story_points",
        (name, description, status, project_id, sprint_id, story_points),
    ).fetchone()


def get_story(connection: Connection[DictRow], story_id: int) -> DictRow | None:
    return connection.execute(
        "SELECT id, name, description, status, project_id, sprint_id, story_points "
        "FROM stories WHERE id = %s",
        (story_id,),
    ).fetchone()


def update_story(
    connection: Connection[DictRow],
    story_id: int,
    name: str,
    description: str,
    project_id: int,
    status: StoryStatus | None,
    update_status: bool,
    sprint_id: int | None,
    update_sprint: bool,
    story_points: StoryPoints | None,
    update_points: bool,
) -> DictRow | None:
    return connection.execute(
        "UPDATE stories SET name = %s, description = %s, project_id = %s, "
        "status = CASE WHEN %s THEN %s ELSE status END, "
        "sprint_id = CASE WHEN %s THEN %s ELSE sprint_id END, "
        "story_points = CASE WHEN %s THEN %s ELSE story_points END "
        "WHERE id = %s "
        "RETURNING id, name, description, status, project_id, sprint_id, story_points",
        (
            name,
            description,
            project_id,
            update_status,
            status,
            update_sprint,
            sprint_id,
            update_points,
            story_points,
            story_id,
        ),
    ).fetchone()


def delete_story(connection: Connection[DictRow], story_id: int) -> DictRow | None:
    return connection.execute(
        "DELETE FROM stories WHERE id = %s "
        "RETURNING id, name, description, status, project_id, sprint_id, story_points",
        (story_id,),
    ).fetchone()
