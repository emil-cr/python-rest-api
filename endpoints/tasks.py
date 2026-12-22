from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from psycopg import Connection
from psycopg.rows import DictRow

from auth import require_roles
from database import connection as database
from services import tasks as service
from services.tasks import Task, TaskInput

router = APIRouter(tags=["Tasks"])
Database = Annotated[Connection[DictRow], Depends(database.get_connection)]


@router.get(
    "/tasks",
    response_model=list[Task],
    summary="List all tasks",
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def list_tasks(connection: Database) -> list[Task]:
    """List all tasks ordered by ID."""
    return service.list_tasks(connection)


@router.post(
    "/tasks",
    summary="Create a task",
    response_model=Task,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"description": "Project not found"}},
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def create_task(data: TaskInput, connection: Database) -> Task:
    """Create a task assigned to an existing project."""
    return service.create_task(connection, data)


@router.get(
    "/tasks/{task_id}",
    summary="Get a task by ID",
    response_model=Task,
    responses={404: {"description": "Task not found"}},
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def get_task(task_id: int, connection: Database) -> Task:
    """Get a task by ID."""
    return service.get_task(connection, task_id)


@router.put(
    "/tasks/{task_id}",
    summary="Replace a task",
    response_model=Task,
    responses={404: {"description": "Task or project not found"}},
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def update_task(task_id: int, data: TaskInput, connection: Database) -> Task:
    """Replace a task's title, project, and completed status.

    Omitting completed resets it to false.
    """
    return service.update_task(connection, task_id, data)


@router.delete(
    "/tasks/{task_id}",
    summary="Remove a task",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Task not found"}},
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def delete_task(task_id: int, connection: Database) -> Response:
    """Delete a task. A successful response has no body."""
    service.delete_task(connection, task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
