from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from psycopg import Connection
from psycopg.rows import DictRow

from auth import require_roles
from database import connection as database
from services import projects as service
from services.projects import Project, ProjectInput, ProjectUpdateInput

router = APIRouter(tags=["Projects"])
Database = Annotated[Connection[DictRow], Depends(database.get_connection)]


@router.get(
    "/projects",
    response_model=list[Project],
    summary="List all projects",
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def list_projects(connection: Database) -> list[Project]:
    """List all projects ordered by ID."""
    return service.list_projects(connection)


@router.post(
    "/projects",
    summary="Create a project",
    response_model=Project,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"description": "Project name already exists"}},
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def create_project(data: ProjectInput, connection: Database) -> Project:
    """Create a project with a description and a unique, case-sensitive name."""
    return service.create_project(connection, data)


@router.get(
    "/projects/{project_id}",
    summary="Get a project by ID",
    response_model=Project,
    responses={404: {"description": "Project not found"}},
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def get_project(project_id: int, connection: Database) -> Project:
    """Get a project by ID."""
    return service.get_project(connection, project_id)


@router.put(
    "/projects/{project_id}",
    summary="Update a project",
    response_model=Project,
    responses={
        404: {"description": "Project not found"},
        409: {"description": "Project name already exists"},
    },
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def update_project(
    project_id: int, data: ProjectUpdateInput, connection: Database
) -> Project:
    """Replace the name and optionally update the description."""
    return service.update_project(connection, project_id, data)


@router.delete(
    "/projects/{project_id}",
    summary="Remove a project",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"description": "Project not found"},
        409: {"description": "Project has assigned tasks, sprints, or stories"},
    },
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def delete_project(project_id: int, connection: Database) -> Response:
    """Delete a project without assigned tasks, sprints, or stories.

    Reassign or delete its tasks, sprints, and stories first.
    A successful response has no body.
    """
    service.delete_project(connection, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
