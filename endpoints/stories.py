from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from psycopg import Connection
from psycopg.rows import DictRow

from auth import require_roles
from database import connection as database
from services import stories as service
from services.stories import Story, StoryInput, StoryUpdateInput

router = APIRouter(tags=["Stories"])
Database = Annotated[Connection[DictRow], Depends(database.get_connection)]


@router.get(
    "/stories",
    response_model=list[Story],
    summary="List all stories",
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def list_stories(connection: Database) -> list[Story]:
    """List all stories ordered by ID."""
    return service.list_stories(connection)


@router.post(
    "/stories",
    summary="Create a story",
    response_model=Story,
    status_code=status.HTTP_201_CREATED,
    responses={404: {"description": "Project or sprint in that project not found"}},
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def create_story(data: StoryInput, connection: Database) -> Story:
    """Create a story in a project, optionally assigning a sprint in that project."""
    return service.create_story(connection, data)


@router.get(
    "/stories/{story_id}",
    summary="Get a story by ID",
    response_model=Story,
    responses={404: {"description": "Story not found"}},
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def get_story(story_id: int, connection: Database) -> Story:
    """Get a story by ID."""
    return service.get_story(connection, story_id)


@router.put(
    "/stories/{story_id}",
    summary="Update a story",
    response_model=Story,
    responses={
        404: {"description": "Story, project, or sprint in that project not found"}
    },
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def update_story(story_id: int, data: StoryUpdateInput, connection: Database) -> Story:
    """Update a story, preserving omitted optional fields.

    Set sprint_id or story_points to null to clear it.
    """
    return service.update_story(connection, story_id, data)


@router.delete(
    "/stories/{story_id}",
    summary="Remove a story",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={404: {"description": "Story not found"}},
    dependencies=[Depends(require_roles("PROJECT_MANAGER_ROLE"))],
)
def delete_story(story_id: int, connection: Database) -> Response:
    """Delete a story. A successful response has no body."""
    service.delete_story(connection, story_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
