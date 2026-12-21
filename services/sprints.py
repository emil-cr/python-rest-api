from datetime import date
from typing import Annotated, NoReturn

from psycopg import Connection
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.rows import DictRow
from pydantic import BaseModel, ConfigDict, Field
from typing_extensions import NotRequired, TypedDict

from database import sprints as database
from database.sprints import SprintState
from services.projects import ProjectNotFound

SprintName = Annotated[
    str, Field(min_length=1, max_length=200, description="Sprint name.")
]
SprintStart = Annotated[
    date,
    Field(le=date(9999, 12, 18), description="First day of the two-week sprint."),
]
ProjectId = Annotated[
    int, Field(gt=0, le=2147483647, strict=True, description="ID of the project.")
]


class SprintInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SprintName
    start_date: SprintStart
    project_id: ProjectId
    state: SprintState = "New"


class SprintUpdateInput(TypedDict):
    __pydantic_config__ = ConfigDict(extra="forbid")

    name: SprintName
    start_date: SprintStart
    project_id: ProjectId
    state: NotRequired[SprintState]


class Sprint(BaseModel):
    id: int
    name: str
    start_date: date
    end_date: date
    state: SprintState
    project_id: int


class SprintNotFound(Exception):
    pass


class ActiveSprintExists(Exception):
    pass


class SprintHasStories(Exception):
    pass


def require_sprint(row: DictRow | None) -> Sprint:
    if row is None:
        raise SprintNotFound
    return Sprint.model_validate(row)


def raise_sprint_integrity_error(
    connection: Connection[DictRow], exc: ForeignKeyViolation | UniqueViolation
) -> NoReturn:
    if (
        isinstance(exc, UniqueViolation)
        and exc.diag.constraint_name == "sprints_single_active"
    ):
        connection.rollback()
        raise ActiveSprintExists from exc
    if isinstance(exc, ForeignKeyViolation):
        if exc.diag.constraint_name == "fk_sprints_project":
            connection.rollback()
            raise ProjectNotFound from exc
        if exc.diag.constraint_name == "fk_stories_sprint":
            connection.rollback()
            raise SprintHasStories from exc
    raise exc


def list_sprints(connection: Connection[DictRow]) -> list[Sprint]:
    return [Sprint.model_validate(row) for row in database.list_sprints(connection)]


def create_sprint(connection: Connection[DictRow], data: SprintInput) -> Sprint:
    try:
        row = database.create_sprint(
            connection, data.name, data.start_date, data.state, data.project_id
        )
    except (ForeignKeyViolation, UniqueViolation) as exc:
        raise_sprint_integrity_error(connection, exc)
    if row is None:
        raise RuntimeError("Sprint creation returned no row")
    sprint = Sprint.model_validate(row)
    connection.commit()
    return sprint


def get_sprint(connection: Connection[DictRow], sprint_id: int) -> Sprint:
    return require_sprint(database.get_sprint(connection, sprint_id))


def update_sprint(
    connection: Connection[DictRow], sprint_id: int, data: SprintUpdateInput
) -> Sprint:
    try:
        row = database.update_sprint(
            connection,
            sprint_id,
            data["name"],
            data["start_date"],
            data["project_id"],
            data.get("state"),
            "state" in data,
        )
    except (ForeignKeyViolation, UniqueViolation) as exc:
        raise_sprint_integrity_error(connection, exc)
    sprint = require_sprint(row)
    connection.commit()
    return sprint


def delete_sprint(connection: Connection[DictRow], sprint_id: int) -> None:
    try:
        row = database.delete_sprint(connection, sprint_id)
    except ForeignKeyViolation as exc:
        raise_sprint_integrity_error(connection, exc)
    require_sprint(row)
    connection.commit()
