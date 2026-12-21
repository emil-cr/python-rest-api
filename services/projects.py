from typing import Annotated

from psycopg import Connection
from psycopg.errors import ForeignKeyViolation, UniqueViolation
from psycopg.rows import DictRow
from pydantic import BaseModel, Field
from typing_extensions import NotRequired, TypedDict

from database import projects as database


class ProjectFields(BaseModel):
    name: str = Field(min_length=1, max_length=200, description="Project name.")


class ProjectInput(ProjectFields):
    description: str = Field(
        min_length=1, max_length=2000, description="Project description."
    )


class ProjectUpdateInput(TypedDict):
    name: Annotated[
        str, Field(min_length=1, max_length=200, description="Project name.")
    ]
    description: NotRequired[
        Annotated[
            str,
            Field(min_length=1, max_length=2000, description="Project description."),
        ]
    ]


class Project(ProjectFields):
    id: int
    description: str | None = Field(
        description="Project description, or null for an existing project."
    )


class ProjectNotFound(Exception):
    pass


class ProjectInUse(Exception):
    pass


class ProjectHasSprints(Exception):
    pass


class ProjectHasStories(Exception):
    pass


class ProjectNameExists(Exception):
    pass


def require_project(row: DictRow | None) -> Project:
    if row is None:
        raise ProjectNotFound
    return Project.model_validate(row)


def list_projects(connection: Connection[DictRow]) -> list[Project]:
    return [Project.model_validate(row) for row in database.list_projects(connection)]


def create_project(connection: Connection[DictRow], data: ProjectInput) -> Project:
    try:
        row = database.create_project(connection, data.name, data.description)
    except UniqueViolation as exc:
        if exc.diag.constraint_name != "projects_name_unique":
            raise
        connection.rollback()
        raise ProjectNameExists from exc
    if row is None:
        raise RuntimeError("Project creation returned no row")
    project = Project.model_validate(row)
    connection.commit()
    return project


def get_project(connection: Connection[DictRow], project_id: int) -> Project:
    return require_project(database.get_project(connection, project_id))


def update_project(
    connection: Connection[DictRow], project_id: int, data: ProjectUpdateInput
) -> Project:
    try:
        row = database.update_project(
            connection,
            project_id,
            data["name"],
            data.get("description"),
            "description" in data,
        )
    except UniqueViolation as exc:
        if exc.diag.constraint_name != "projects_name_unique":
            raise
        connection.rollback()
        raise ProjectNameExists from exc
    project = require_project(row)
    connection.commit()
    return project


def delete_project(connection: Connection[DictRow], project_id: int) -> None:
    try:
        row = database.delete_project(connection, project_id)
    except ForeignKeyViolation as exc:
        if exc.diag.constraint_name not in (
            "fk_tasks_project",
            "fk_sprints_project",
            "fk_stories_project",
        ):
            raise
        connection.rollback()
        if exc.diag.constraint_name == "fk_sprints_project":
            raise ProjectHasSprints from exc
        if exc.diag.constraint_name == "fk_stories_project":
            raise ProjectHasStories from exc
        raise ProjectInUse from exc
    require_project(row)
    connection.commit()
