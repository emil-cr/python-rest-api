# Projects API

A FastAPI starter backed by PostgreSQL. projects persist in a Podman volume.

## Run

Requires Python 3.10 or later and a running Podman machine.

Create a local `.env` file if one does not already exist. Keep it private: it
contains database and Keycloak admin passwords and is excluded from Git.

```powershell
if (Test-Path .env) { throw ".env already exists; preserve your existing credentials" }
$bytes = New-Object byte[] 32
$adminBytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try { $rng.GetBytes($bytes); $rng.GetBytes($adminBytes) } finally { $rng.Dispose() }
$password = [Convert]::ToBase64String($bytes).Replace('+', '-').Replace('/', '_').TrimEnd('=')
$adminPassword = [Convert]::ToBase64String($adminBytes).Replace('+', '-').Replace('/', '_').TrimEnd('=')
$envFile = "POSTGRES_USER=projects`nPOSTGRES_PASSWORD=$password`nPOSTGRES_DB=projects`nDATABASE_URL=postgresql://projects:${password}@127.0.0.1:54329/projects`nKEYCLOAK_ADMIN_PASSWORD=$adminPassword`n"
[System.IO.File]::WriteAllText((Join-Path (Get-Location) '.env'), $envFile, (New-Object System.Text.UTF8Encoding $false))
```

Start PostgreSQL once:

```powershell
podman run -d --name projects-api-postgres --env-file .env -p 127.0.0.1:54329:5432 -v projects-api-postgres-data:/var/lib/postgresql/data docker.io/library/postgres:17-alpine
```

For subsequent starts, run `podman start projects-api-postgres`. Wait for
`podman exec projects-api-postgres pg_isready -U projects -d projects` to report ready.
Preserve `.env` and the volume together: changing the password in `.env`
does not update an existing database.

Install and start the API:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
python -m uvicorn main:app --reload
```

The app loads `DATABASE_URL` from `.env` (an existing environment variable takes
precedence) and applies database migrations at startup. If port 8000 is
already in use, pass `--port 8001` to Uvicorn and adjust the URLs below.

Open http://127.0.0.1:8000/docs for Swagger UI, where you can explore and try
the API. FastAPI also serves the OpenAPI schema at
http://127.0.0.1:8000/openapi.json.

## Run with Docker Compose

Create `.env` using the instructions above. If you already have `.env`, add a
separate strong `KEYCLOAK_ADMIN_PASSWORD` to it. Then build and start the services:

```powershell
docker compose up --build -d
docker compose logs -f api
```

The API starts after PostgreSQL is ready and applies migrations at startup.
Open http://127.0.0.1:8000/docs. Set `API_PORT` in `.env` to use a different
host port. Compose uses its own persistent PostgreSQL volume; it does not reuse
the volume from the standalone container. PostgreSQL is accessible to the API
on the Compose network but is not published to the host.

Stop the services with `docker compose down`. The database volume is retained;
keep it and `.env` together because changing the password does not update an
existing database. Compose supplies its own database connection settings, so
the host-specific `DATABASE_URL` in `.env` is not used by the API container.

Keycloak runs in development mode at http://127.0.0.1:8080, with its admin
username defaulting to `admin`. Set `KEYCLOAK_ADMIN_USERNAME` or `KEYCLOAK_PORT`
in `.env` to change those defaults. It imports the `python-api` realm from
`keycloak/realm.json` on first startup and stores its development database in
a separate persistent volume. Existing realms are not overwritten on restart;
editing the JSON does not update an already imported realm. Bootstrap admin
credentials also apply only when the admin is first created.

This Keycloak configuration is for local development only. The realm file
contains user credentials and a client secret; do not use them in production.

### API authentication

All API endpoints require a Keycloak bearer access token for the `python-api`
realm and the `python-rest-api` audience. `USER_ROLE` or
`PROJECT_MANAGER_ROLE` permits reads; `PROJECT_MANAGER_ROLE` is required for
creates, updates, and deletes. User and service-account tokens are supported.
Missing or invalid tokens return `401`; insufficient roles return `403`. If
Keycloak's signing keys cannot be reached, the API returns `503`.

The API validates the token signature, issuer, audience, expiry, subject, and
access-token type. Swagger and the OpenAPI schema remain public; use Swagger's
**Authorize** button to enter an access token.

Responses include `X-Content-Type-Options: nosniff` and
`Cross-Origin-Resource-Policy: same-origin`. Browsers block cross-origin
`no-cors` loads of these resources; normal server-to-server requests are not
affected.

Roles are configured on each endpoint with `require_roles`. The dependency
accepts any one of the listed realm roles. For example:

```python
from fastapi import Depends
from auth import require_roles

@router.get(
    "/example",
    dependencies=[Depends(require_roles("USER_ROLE", "PROJECT_MANAGER_ROLE"))],
)
def example():
    return {"message": "Hello"}
```

Token authentication applies globally, but role checks do not: add a
`require_roles` dependency to every new endpoint.

For a new Keycloak volume, the imported client already has the required `basic`
scope and access-token audience mapper. If the realm was imported previously,
Keycloak does not update it from the JSON file. In the Keycloak admin console:

1. Select the `python-api` realm and the `python-rest-api` client.
2. Under **Client scopes**, add `basic` as a default scope if it is absent.
3. In the client's dedicated scope, add an **Audience** mapper with included
   client audience `python-rest-api`, enabled for access tokens and disabled for
   ID tokens.
4. Assign the appropriate realm roles to users or to the client's service
   account. Issue new tokens after changing scopes, mappers, or roles.

Do not delete an existing Keycloak volume to apply these changes; it contains
the current realm and users. Rebuild the API with `docker compose up --build -d`.

For example, after assigning a realm role to the service account, obtain a
local development token using its client secret from the Keycloak admin console:

```powershell
# Set KEYCLOAK_CLIENT_SECRET in the current environment first; keep it private.
$body = @{
    grant_type = 'client_credentials'
    client_id = 'python-rest-api'
    client_secret = $env:KEYCLOAK_CLIENT_SECRET
    scope = 'openid'
}
$token = Invoke-RestMethod -Method Post -Uri 'http://localhost:8080/realms/python-api/protocol/openid-connect/token' -Body $body
$headers = @{ Authorization = "Bearer $($token.access_token)" }
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/projects' -Headers $headers
```

For user access, use an OAuth authorization-code flow with a suitably configured
client and request the `openid` scope. Any client issuing tokens for this API
must include the `python-rest-api` audience and the relevant realm roles.

Outside Compose, `KEYCLOAK_ISSUER` defaults to
`http://localhost:8080/realms/python-api`, `KEYCLOAK_JWKS_URL` defaults to that
issuer's `/protocol/openid-connect/certs` endpoint, and `KEYCLOAK_AUDIENCE`
defaults to `python-rest-api`. The issuer must exactly match the token's issuer;
the JWKS URL must be reachable from the API process. Use HTTPS and a
production-configured Keycloak outside local development.

### ZAP API scan

The ZAP GitHub Actions workflow starts a disposable Compose stack and runs a
passive, authenticated OpenAPI scan. It generates temporary credentials and
assigns the test service account `PROJECT_MANAGER_ROLE`; no GitHub secrets are
needed. Open the workflow run's job summary for the findings table, or download
the `zap-api-reports` artifact for the HTML and JSON reports. Artifacts expire
after seven days and may contain sensitive request or response data.

The scan runs on pushes and pull requests to `main`, and can also be started
manually. ZAP warnings are reported without failing the job; setup,
authentication, or scanner errors fail it. A passive scan is not a substitute
for authorization tests or a complete security assessment.

## Run the API in a container

Build the image using Podman (or replace `podman` with `docker`):

```powershell
podman build --pull --no-cache -t projects-api .
```

The image uses Python 3.13 on Alpine Linux. Rebuild regularly to pick up
base-image and operating-system security updates.

Attach the running PostgreSQL container from the setup above to a shared
network, then run the API on that network:

```powershell
podman network create projects-api-net
podman network connect projects-api-net projects-api-postgres
```

Set `DATABASE_URL` in the current terminal to a PostgreSQL connection URL using
the database credentials, with `projects-api-postgres:5432` as the host and port.
For example, the URL has the form
`postgresql://projects:<password>@projects-api-postgres:5432/projects`. URL-encode any
special characters in the credentials. Do not use `127.0.0.1` inside the API
container: it refers to the API container itself.

Before running the API, also set `KEYCLOAK_ISSUER` to the exact token
issuer and `KEYCLOAK_JWKS_URL` to a Keycloak URL reachable from the container.
Attach Keycloak to the shared network if necessary.

```powershell
podman run --rm --name projects-api --network projects-api-net -p 127.0.0.1:8001:8000 -e DATABASE_URL -e KEYCLOAK_ISSUER -e KEYCLOAK_JWKS_URL projects-api
```

The API applies migrations at startup. Open http://127.0.0.1:8001/docs after
it starts.

## Endpoints

Requests and responses use JSON except successful deletes, which return no body.
IDs are generated integers; list responses are ordered by ID. Examples below use
ID `1` for illustration; use the ID returned by your API.

### Projects

| Method and path | Description | Success | Other responses |
| --- | --- | --- | --- |
| `GET /projects` | List projects | `200` with an array | |
| `POST /projects` | Create a project | `201` with the project | `409` name exists; `422` invalid body |
| `GET /projects/{project-id}` | Get a project | `200` with the project | `404` not found; `422` invalid ID |
| `PUT /projects/{project-id}` | Update the project | `200` with the project | `404` not found; `409` name exists; `422` invalid input |
| `DELETE /projects/{project-id}` | Delete an empty project | `204` | `404` not found; `409` has tasks, sprints, or stories; `422` invalid ID |

Both `POST` and `PUT` require a unique name of 1–200 characters. Names are
compared exactly and case-sensitively; they are not trimmed or normalized.
Reusing a project's own name on `PUT` is allowed.
`POST` also requires a description of 1–2,000 characters. `PUT` accepts an
optional description of the same length and preserves the existing description
when omitted. Existing projects without descriptions return `null` until updated.

```json
{"name": "My project", "description": "A project for tracking work"}
```

An example response is
`{"id": 1, "name": "My project", "description": "A project for tracking work"}`.
Reassign or delete all tasks, sprints, and stories before deleting their project. A
duplicate name returns status `409`
with `{"detail": "Project name already exists"}`.

### Tasks

| Method and path | Description | Success | Other responses |
| --- | --- | --- | --- |
| `GET /tasks` | List tasks | `200` with an array | |
| `POST /tasks` | Create a task | `201` with the task | `404` project not found; `422` invalid body |
| `GET /tasks/{task-id}` | Get a task | `200` with the task | `404` not found; `422` invalid ID |
| `PUT /tasks/{task-id}` | Replace a task | `200` with the task | `404` task or project not found; `422` invalid input |
| `DELETE /tasks/{task-id}` | Delete a task | `204` | `404` not found; `422` invalid ID |

Both `POST` and `PUT` require a title of 1–200 characters and a positive
`project_id` referencing an existing project. `completed` defaults to `false`;
omitting it on `PUT` resets it to `false`.

```json
{"title": "Write tests", "project_id": 1, "completed": false}
```

An example response is
`{"id": 1, "title": "Write tests", "project_id": 1, "completed": false}`.

### Sprints

| Method and path | Description | Success | Other responses |
| --- | --- | --- | --- |
| `GET /sprints` | List sprints | `200` with an array | |
| `POST /sprints` | Create a sprint | `201` with the sprint | `404` project not found; `409` another sprint is active; `422` invalid input |
| `GET /sprints/{sprint-id}` | Get a sprint | `200` with the sprint | `404` not found; `422` invalid ID |
| `PUT /sprints/{sprint-id}` | Update a sprint | `200` with the sprint | `404` sprint or project not found; `409` another sprint is active or this sprint has stories; `422` invalid input |
| `DELETE /sprints/{sprint-id}` | Delete an empty sprint | `204` | `404` not found; `409` has stories; `422` invalid ID |

`POST` and `PUT` require a name of 1–200 characters, `start_date` as an ISO date,
and a positive `project_id` for an existing project. `end_date` is generated
13 days after the start date. State is `New`, `active`, or `closed`; it defaults
to `New` on `POST` and is preserved when omitted on `PUT`. Only one sprint can
be active at a time; trying to activate another returns `409` without closing
the current sprint. A sprint with stories cannot be deleted or moved to another
project until its stories are reassigned or unassigned.

```json
{"name": "Sprint 1", "start_date": "2027-01-05", "project_id": 1, "state": "New"}
```

An example response is
`{"id": 1, "name": "Sprint 1", "start_date": "2027-01-05", "end_date": "2027-01-18", "state": "New", "project_id": 1}`.

### Stories

| Method and path | Description | Success | Other responses |
| --- | --- | --- | --- |
| `GET /stories` | List stories | `200` with an array | |
| `POST /stories` | Create a story | `201` with the story | `404` project or sprint not found; `422` invalid input |
| `GET /stories/{story-id}` | Get a story | `200` with the story | `404` not found; `422` invalid ID |
| `PUT /stories/{story-id}` | Update a story | `200` with the story | `404` story, project, or sprint not found; `422` invalid input |
| `DELETE /stories/{story-id}` | Delete a story | `204` | `404` not found; `422` invalid ID |

`POST` and `PUT` require a name of 1–200 characters, a nonempty `description`,
and a positive `project_id` for an existing project. `status` is `New`,
`In preparation`, `Development`, `Test`, `Completed`, or `Closed`. It defaults
to `New` on `POST`. `sprint_id` and `story_points` are optional; points must be
an integer of `1`, `2`, `3`, `5`, `8`, `13`, or `20`. An assigned sprint must
belong to the same project. A missing sprint or one belonging to another project
returns `404` with `{"detail": "Sprint not found in project"}`.

On `PUT`, omitted `status`, `sprint_id`, and `story_points` are preserved.
Explicit `null` clears `sprint_id` or `story_points`; `status` cannot be null.
To move an assigned story to another project, also clear its sprint or supply
a sprint belonging to the new project.

```json
{"name": "Add validation", "description": "Validate project input.", "project_id": 1, "sprint_id": 1, "story_points": 3}
```

An example response is
`{"id": 1, "name": "Add validation", "description": "Validate project input.", "status": "New", "project_id": 1, "sprint_id": 1, "story_points": 3}`.

For missing resources, `404` responses contain a `detail` message such as
`{"detail": "Task not found"}`. A project with tasks returns
`{"detail": "Project has assigned tasks"}` with status `409`. Invalid request
data returns FastAPI's `422` validation error with a `detail` array. A project
with sprints returns `{"detail": "Project has assigned sprints"}` with `409`.
A project with stories returns `{"detail": "Project has assigned stories"}` with `409`.

The application separates HTTP routes (`endpoints/`), business logic (`services/`),
and PostgreSQL access (`database/`), with one file per resource. Shared
connection setup is in `database/connection.py`;
the application entry point (`main.py`) registers the routers and exception
handlers.

## Database migrations

Add SQL files to `migrations`, using ordered names such as
`0015_add_example.sql`. On API startup, pending files run in filename order
inside a transaction. The `schema_migrations` table records applied files, and
a database lock prevents concurrent application instances from running them
simultaneously. A failure rolls back the pending migrations and stops startup.

Each migration contains one SQL statement. Migrations `0001` through `0006`
create the tables and indexes; `0007` and `0008` seed a "Default project" and
three sample tasks. `0009` creates or reuses the `Python rest api` project;
`0010` seeds its sprints with randomly shuffled beer names. `0011` and `0012`
add the stories table and its sprint relationship. `0013` restricts story points;
`0014` seeds stories for sprints that do not already have any.
Deleted sample tasks, sprints, and stories are not recreated on later starts.

The sprint seed starts on November 3, 2026 and includes each two-week sprint
starting through March 31, 2027. End dates are generated as 13 days after the
start date, inclusive; the last seeded sprint ends on April 5, 2027. States
(`New`, `active`, or `closed`) are set using the database's current date when
the migration runs. They do not advance automatically afterward. At most one
sprint may be `active`.
Each sprint must belong to one project, and projects with sprints cannot be
deleted until those sprints are reassigned or deleted.

Stories have a name, description, project, optional sprint, optional story points
(`1`, `2`, `3`, `5`, `8`, `13`, or `20`), and a status: `New`, `In preparation`, `Development`,
`Test`, `Completed`, or `Closed`. Status defaults to `New`. An assigned sprint
must belong to the same project, and a sprint with assigned stories cannot be
deleted until the stories are reassigned or unassigned.

The story seed assigns exactly 50 points per empty sprint using randomly selected
allowed point values. Stories before the active sprint are `Closed`, stories in
it are `Development`, and later stories are `New`. If there is no active sprint,
the seed uses each sprint's stored state (`closed` or `New`) instead. Existing
stories and any sprint that already contains stories are left unchanged. The
seed runs once and does not automatically add stories to future sprints.

Migration `0013` fails if existing story points are outside the allowed set.
Correct those values or set them to `NULL` before applying it.

These consolidated migrations are for fresh databases. Databases using the
previous migration history are not automatically upgraded: startup rejects
missing or changed applied migrations. Use a new empty database or migrate
existing data separately before deploying this version.

Do not edit or remove an applied migration; add another file for changes.
Startup fails if an applied file is missing or its contents have changed.
Scripts must not manage their own
transactions or use statements that cannot run inside a transaction. The
database user needs permission to create and modify the relevant objects.

## Tests

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

PostgreSQL integration tests connect to `DATABASE_URL`, create a unique temporary
schema, and remove that schema afterward. The database user needs permission to
create schemas. PostgreSQL must be running for the full suite.

Tests are grouped under `tests/endpoints`, `tests/migrations`, and
`tests/integration`. To run the API and migration unit tests without PostgreSQL:

```powershell
python -m pytest tests/endpoints tests/migrations
```

## Lint and format

After installing the development dependencies above:

```powershell
python -m ruff check .
python -m ruff format --check .
```

Run `python -m ruff format .` to format the code, or
`python -m ruff check --fix .` to apply supported lint fixes.

GitHub Actions also runs Semgrep's Python rules on pushes and pull requests to
`main`. Findings appear in the workflow logs and run summary, and cause the scan
to fail.
It also builds the container image and reports Trivy vulnerability findings in
the workflow logs and run summary without failing solely because findings exist.
GitHub Actions workflow files are checked with actionlint on pushes and pull
requests; findings appear in the workflow logs and run summary.
