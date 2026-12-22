from contextlib import asynccontextmanager
from typing import Any

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import MutableHeaders
from starlette.types import Message, Receive, Scope, Send

from auth import authenticate_request
from database import connection as database
from endpoints import projects, sprints, stories, tasks
from services.projects import (
    ProjectHasSprints,
    ProjectHasStories,
    ProjectInUse,
    ProjectNameExists,
    ProjectNotFound,
)
from services.sprints import ActiveSprintExists, SprintHasStories, SprintNotFound
from services.stories import StoryNotFound, StorySprintNotFound
from services.tasks import TaskNotFound

load_dotenv()


class SecurityHeadersFastAPI(FastAPI):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        # Wrap the error middleware as well, so unhandled 500 responses are covered.
        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Cross-Origin-Resource-Policy"] = "same-origin"
            await send(message)

        await super().__call__(scope, receive, send_with_security_headers)


@asynccontextmanager
async def lifespan(app: FastAPI):
    database.initialize_database()
    yield


app = SecurityHeadersFastAPI(
    title="Projects API",
    lifespan=lifespan,
    dependencies=[Depends(authenticate_request)],
)
app.include_router(tasks.router)
app.include_router(projects.router)
app.include_router(sprints.router)
app.include_router(stories.router)


_generate_openapi = app.openapi


def custom_openapi() -> dict[str, Any]:
    schema = _generate_openapi()
    paths = schema["paths"]
    # Starlette's route placeholders require Python-style identifiers.
    for resource, parameter in (
        ("tasks", "task_id"),
        ("projects", "project_id"),
        ("sprints", "sprint_id"),
        ("stories", "story_id"),
    ):
        alias = parameter.replace("_", "-")
        route = f"/{resource}/{{{parameter}}}"
        documented_route = f"/{resource}/{{{alias}}}"
        if route in paths:
            path_item = paths.pop(route)
            for operation in path_item.values():
                for param in operation.get("parameters", []):
                    if param.get("in") == "path" and param.get("name") == parameter:
                        param["name"] = alias
            paths[documented_route] = path_item
    return schema


app.openapi = custom_openapi


@app.exception_handler(TaskNotFound)
async def task_not_found_handler(request: Request, exc: TaskNotFound):
    return JSONResponse(status_code=404, content={"detail": "Task not found"})


@app.exception_handler(ProjectNotFound)
async def project_not_found_handler(request: Request, exc: ProjectNotFound):
    return JSONResponse(status_code=404, content={"detail": "Project not found"})


@app.exception_handler(ProjectInUse)
async def project_in_use_handler(request: Request, exc: ProjectInUse):
    return JSONResponse(
        status_code=409, content={"detail": "Project has assigned tasks"}
    )


@app.exception_handler(ProjectHasSprints)
async def project_has_sprints_handler(request: Request, exc: ProjectHasSprints):
    return JSONResponse(
        status_code=409, content={"detail": "Project has assigned sprints"}
    )


@app.exception_handler(ProjectHasStories)
async def project_has_stories_handler(request: Request, exc: ProjectHasStories):
    return JSONResponse(
        status_code=409, content={"detail": "Project has assigned stories"}
    )


@app.exception_handler(ProjectNameExists)
async def project_name_exists_handler(request: Request, exc: ProjectNameExists):
    return JSONResponse(
        status_code=409, content={"detail": "Project name already exists"}
    )


@app.exception_handler(SprintNotFound)
async def sprint_not_found_handler(request: Request, exc: SprintNotFound):
    return JSONResponse(status_code=404, content={"detail": "Sprint not found"})


@app.exception_handler(ActiveSprintExists)
async def active_sprint_exists_handler(request: Request, exc: ActiveSprintExists):
    return JSONResponse(status_code=409, content={"detail": "Another sprint is active"})


@app.exception_handler(SprintHasStories)
async def sprint_has_stories_handler(request: Request, exc: SprintHasStories):
    return JSONResponse(
        status_code=409, content={"detail": "Sprint has assigned stories"}
    )


@app.exception_handler(StoryNotFound)
async def story_not_found_handler(request: Request, exc: StoryNotFound):
    return JSONResponse(status_code=404, content={"detail": "Story not found"})


@app.exception_handler(StorySprintNotFound)
async def story_sprint_not_found_handler(request: Request, exc: StorySprintNotFound):
    return JSONResponse(
        status_code=404, content={"detail": "Sprint not found in project"}
    )
