from psycopg import Connection
from psycopg.rows import DictRow


def list_tasks(connection: Connection[DictRow]) -> list[DictRow]:
    return connection.execute(
        "SELECT id, title, completed, project_id FROM tasks ORDER BY id"
    ).fetchall()


def create_task(
    connection: Connection[DictRow], title: str, completed: bool, project_id: int
) -> DictRow | None:
    return connection.execute(
        "INSERT INTO tasks (title, completed, project_id) VALUES (%s, %s, %s) "
        "RETURNING id, title, completed, project_id",
        (title, completed, project_id),
    ).fetchone()


def get_task(connection: Connection[DictRow], task_id: int) -> DictRow | None:
    return connection.execute(
        "SELECT id, title, completed, project_id FROM tasks WHERE id = %s", (task_id,)
    ).fetchone()


def update_task(
    connection: Connection[DictRow],
    task_id: int,
    title: str,
    completed: bool,
    project_id: int,
) -> DictRow | None:
    return connection.execute(
        "UPDATE tasks SET title = %s, completed = %s, project_id = %s WHERE id = %s "
        "RETURNING id, title, completed, project_id",
        (title, completed, project_id, task_id),
    ).fetchone()


def delete_task(connection: Connection[DictRow], task_id: int) -> DictRow | None:
    return connection.execute(
        "DELETE FROM tasks WHERE id = %s RETURNING id, title, completed, project_id",
        (task_id,),
    ).fetchone()
