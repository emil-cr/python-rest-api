from psycopg import Connection
from psycopg.rows import DictRow


def list_projects(connection: Connection[DictRow]) -> list[DictRow]:
    return connection.execute(
        "SELECT id, name, description FROM projects ORDER BY id"
    ).fetchall()


def create_project(
    connection: Connection[DictRow], name: str, description: str
) -> DictRow | None:
    return connection.execute(
        "INSERT INTO projects (name, description) VALUES (%s, %s) "
        "RETURNING id, name, description",
        (name, description),
    ).fetchone()


def get_project(connection: Connection[DictRow], project_id: int) -> DictRow | None:
    return connection.execute(
        "SELECT id, name, description FROM projects WHERE id = %s", (project_id,)
    ).fetchone()


def update_project(
    connection: Connection[DictRow],
    project_id: int,
    name: str,
    description: str | None,
    update_description: bool,
) -> DictRow | None:
    return connection.execute(
        "UPDATE projects SET name = %s, "
        "description = CASE WHEN %s THEN %s ELSE description END "
        "WHERE id = %s RETURNING id, name, description",
        (name, update_description, description, project_id),
    ).fetchone()


def delete_project(connection: Connection[DictRow], project_id: int) -> DictRow | None:
    return connection.execute(
        "DELETE FROM projects WHERE id = %s RETURNING id, name, description",
        (project_id,),
    ).fetchone()
