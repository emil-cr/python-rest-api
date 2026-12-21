from psycopg import Connection
from psycopg.errors import ForeignKeyViolation
from psycopg.rows import DictRow
from pydantic import BaseModel, Field

from database import tasks as database
from services.projects import ProjectNotFound


class TaskInput(BaseModel):
    title: str = Field(min_length=1, max_length=200, description="Task title.")
    completed: bool = Field(
        default=False, description="Completion status; defaults to false."
    )
    project_id: int = Field(gt=0, description="ID of an existing project.")


class Task(TaskInput):
    id: int


class TaskNotFound(Exception):
    pass


def require_task(row: DictRow | None) -> Task:
    if row is None:
        raise TaskNotFound
    return Task.model_validate(row)


def list_tasks(connection: Connection[DictRow]) -> list[Task]:
    return [Task.model_validate(row) for row in database.list_tasks(connection)]


def create_task(connection: Connection[DictRow], data: TaskInput) -> Task:
    try:
        row = database.create_task(
            connection, data.title, data.completed, data.project_id
        )
    except ForeignKeyViolation as exc:
        if exc.diag.constraint_name != "fk_tasks_project":
            raise
        connection.rollback()
        raise ProjectNotFound from exc
    task = require_task(row)
    connection.commit()
    return task


def get_task(connection: Connection[DictRow], task_id: int) -> Task:
    return require_task(database.get_task(connection, task_id))


def update_task(connection: Connection[DictRow], task_id: int, data: TaskInput) -> Task:
    try:
        row = database.update_task(
            connection, task_id, data.title, data.completed, data.project_id
        )
    except ForeignKeyViolation as exc:
        if exc.diag.constraint_name != "fk_tasks_project":
            raise
        connection.rollback()
        raise ProjectNotFound from exc
    task = require_task(row)
    connection.commit()
    return task


def delete_task(connection: Connection[DictRow], task_id: int) -> None:
    require_task(database.delete_task(connection, task_id))
    connection.commit()
