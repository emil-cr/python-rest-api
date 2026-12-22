from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from psycopg import Connection
from psycopg.rows import DictRow

from auth import require_roles
from database import connection as database
from services import sprints as service
from services.sprints import Sprint, SprintInput, SprintUpdateInput

router = APIRouter(tags=["Sprints"])
Database = Annotated[Connection[DictRow], Depends(database.get_connection)]


@router.get(
    "/sprints",
    response_model=list[Sprint],
    summary="List all sprints",
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def list_sprints(connection: Database) -> list[Sprint]:
    """List all sprints ordered by ID."""
    return service.list_sprints(connection)


@router.post(
    "/sprints",
    summary="Create a sprint",
    response_model=Sprint,
    status_code=status.HTTP_201_CREATED,
    responses={
        404: {"description": "Project not found"},
        409: {"description": "Another sprint is active"},
    },
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def create_sprint(data: SprintInput, connection: Database) -> Sprint:
    """Create a two-week sprint assigned to an existing project."""
    return service.create_sprint(connection, data)


@router.get(
    "/sprints/{sprint_id}",
    summary="Get a sprint by ID",
    response_model=Sprint,
    responses={404: {"description": "Sprint not found"}},
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def get_sprint(sprint_id: int, connection: Database) -> Sprint:
    """Get a sprint by ID."""
    return service.get_sprint(connection, sprint_id)


@router.put(
    "/sprints/{sprint_id}",
    summary="Update a sprint",
    response_model=Sprint,
    responses={
        404: {"description": "Sprint or project not found"},
        409: {
            "description": "Another sprint is active or this sprint has assigned stories"
        },
    },
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def update_sprint(
    sprint_id: int, data: SprintUpdateInput, connection: Database
) -> Sprint:
    """Update a sprint; omit state to preserve it. The end date is generated."""
    return service.update_sprint(connection, sprint_id, data)


@router.delete(
    "/sprints/{sprint_id}",
    summary="Remove a sprint",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        404: {"description": "Sprint not found"},
        409: {"description": "Sprint has assigned stories"},
    },
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def delete_sprint(sprint_id: int, connection: Database) -> Response:
    """Delete a sprint without assigned stories. A successful response has no body."""
    service.delete_sprint(connection, sprint_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
