from typing import Annotated, NoReturn

from psycopg import Connection
from psycopg.errors import ForeignKeyViolation
from psycopg.rows import DictRow
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from typing_extensions import NotRequired, TypedDict

from database import stories as database
from database.stories import StoryPoints, StoryStatus
from services.projects import ProjectNotFound


def require_integer(value: object) -> object:
    if type(value) is not int:
        raise ValueError("Story points must be an integer")
    return value


ValidPoints = Annotated[StoryPoints, BeforeValidator(require_integer)]
StoryName = Annotated[
    str, Field(min_length=1, max_length=200, description="Story name.")
]
StoryDescription = Annotated[str, Field(min_length=1, description="Story description.")]
ProjectId = Annotated[
    int, Field(gt=0, le=2147483647, strict=True, description="ID of the project.")
]
SprintId = Annotated[
    int, Field(gt=0, le=2147483647, strict=True, description="ID of the sprint.")
]


class StoryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: StoryName
    description: StoryDescription
    project_id: ProjectId
    status: StoryStatus = "New"
    sprint_id: SprintId | None = None
    story_points: ValidPoints | None = None


class StoryUpdateInput(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid")

    name: StoryName
    description: StoryDescription
    project_id: ProjectId
    status: NotRequired[StoryStatus]
    sprint_id: NotRequired[SprintId | None]
    story_points: NotRequired[ValidPoints | None]


class Story(BaseModel):
    id: int
    name: str
    description: str
    status: StoryStatus
    project_id: int
    sprint_id: int | None
    story_points: StoryPoints | None


class StoryNotFound(Exception):
    pass


class StorySprintNotFound(Exception):
    pass


def require_story(row: DictRow | None) -> Story:
    if row is None:
        raise StoryNotFound
    return Story.model_validate(row)


def raise_story_integrity_error(
    connection: Connection[DictRow], exc: ForeignKeyViolation
) -> NoReturn:
    if exc.diag.constraint_name == "fk_stories_project":
        connection.rollback()
        raise ProjectNotFound from exc
    if exc.diag.constraint_name == "fk_stories_sprint":
        connection.rollback()
        raise StorySprintNotFound from exc
    raise exc


def list_stories(connection: Connection[DictRow]) -> list[Story]:
    return [Story.model_validate(row) for row in database.list_stories(connection)]


def create_story(connection: Connection[DictRow], data: StoryInput) -> Story:
    try:
        row = database.create_story(
            connection,
            data.name,
            data.description,
            data.status,
            data.project_id,
            data.sprint_id,
            data.story_points,
        )
    except ForeignKeyViolation as exc:
        raise_story_integrity_error(connection, exc)
    if row is None:
        raise RuntimeError("Story creation returned no row")
    story = Story.model_validate(row)
    connection.commit()
    return story


def get_story(connection: Connection[DictRow], story_id: int) -> Story:
    return require_story(database.get_story(connection, story_id))


def update_story(
    connection: Connection[DictRow], story_id: int, data: StoryUpdateInput
) -> Story:
    try:
        row = database.update_story(
            connection,
            story_id,
            data["name"],
            data["description"],
            data["project_id"],
            data.get("status"),
            "status" in data,
            data.get("sprint_id"),
            "sprint_id" in data,
            data.get("story_points"),
            "story_points" in data,
        )
    except ForeignKeyViolation as exc:
        raise_story_integrity_error(connection, exc)
    story = require_story(row)
    connection.commit()
    return story


def delete_story(connection: Connection[DictRow], story_id: int) -> None:
    require_story(database.delete_story(connection, story_id))
    connection.commit()
