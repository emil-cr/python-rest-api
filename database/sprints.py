from datetime import date
from typing import Literal

from psycopg import Connection
from psycopg.rows import DictRow

SprintState = Literal["New", "active", "closed"]


def list_sprints(connection: Connection[DictRow]) -> list[DictRow]:
    return connection.execute(
        "SELECT id, name, start_date, end_date, state, project_id FROM sprints ORDER BY id"
    ).fetchall()


def create_sprint(
    connection: Connection[DictRow],
    name: str,
    start_date: date,
    state: SprintState,
    project_id: int,
) -> DictRow | None:
    return connection.execute(
        "INSERT INTO sprints (name, start_date, state, project_id) VALUES (%s, %s, %s, %s) "
        "RETURNING id, name, start_date, end_date, state, project_id",
        (name, start_date, state, project_id),
    ).fetchone()


def get_sprint(connection: Connection[DictRow], sprint_id: int) -> DictRow | None:
    return connection.execute(
        "SELECT id, name, start_date, end_date, state, project_id "
        "FROM sprints WHERE id = %s",
        (sprint_id,),
    ).fetchone()


def update_sprint(
    connection: Connection[DictRow],
    sprint_id: int,
    name: str,
    start_date: date,
    project_id: int,
    state: SprintState | None,
    update_state: bool,
) -> DictRow | None:
    return connection.execute(
        "UPDATE sprints SET name = %s, start_date = %s, project_id = %s, "
        "state = CASE WHEN %s THEN %s ELSE state END WHERE id = %s "
        "RETURNING id, name, start_date, end_date, state, project_id",
        (name, start_date, project_id, update_state, state, sprint_id),
    ).fetchone()


def delete_sprint(connection: Connection[DictRow], sprint_id: int) -> DictRow | None:
    return connection.execute(
        "DELETE FROM sprints WHERE id = %s "
        "RETURNING id, name, start_date, end_date, state, project_id",
        (sprint_id,),
    ).fetchone()
