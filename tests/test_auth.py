import re
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from jwt.exceptions import PyJWKClientConnectionError

import auth
from database.connection import get_connection
from main import app

ISSUER = "https://keycloak.example.test/realms/python-api"
AUDIENCE = "python-rest-api"


@pytest.fixture(scope="module")
def signing_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def client(monkeypatch, signing_key):
    monkeypatch.setenv("KEYCLOAK_ISSUER", ISSUER)
    monkeypatch.setenv("KEYCLOAK_AUDIENCE", AUDIENCE)
    monkeypatch.setenv("KEYCLOAK_JWKS_URL", "https://keycloak.example.test/certs")
    key = SimpleNamespace(key=signing_key.public_key())
    monkeypatch.setattr(
        auth,
        "key_client",
        lambda url: SimpleNamespace(get_signing_key_from_jwt=lambda token: key),
    )
    connection = MagicMock()
    monkeypatch.setitem(app.dependency_overrides, get_connection, lambda: connection)
    return TestClient(app)


def make_token(key, roles=(), **changes):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": ISSUER,
        "sub": "test-subject",
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "typ": "Bearer",
        "realm_access": {"roles": list(roles)},
    }
    claims.update(changes)
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test-key"})


@pytest.mark.parametrize("resource", ["projects", "tasks", "sprints", "stories"])
def test_all_resources_require_authentication_and_roles(client, signing_key, resource):
    path = f"/{resource}"
    assert client.get(path).status_code == 401
    reader = {"Authorization": f"Bearer {make_token(signing_key, ['USER_ROLE'])}"}
    manager = {
        "Authorization": f"Bearer {make_token(signing_key, ['PROJECT_MANAGER_ROLE'])}"
    }
    assert client.get(path, headers=reader).status_code == 200
    assert client.get(f"{path}/not-an-id", headers=reader).status_code == 422
    assert client.get(path, headers=manager).status_code == 200
    assert client.get(f"{path}/not-an-id", headers=manager).status_code == 422
    for method, target in (
        ("POST", path),
        ("PUT", f"{path}/not-an-id"),
        ("DELETE", f"{path}/not-an-id"),
    ):
        assert client.request(method, target, json={}).status_code == 401
        assert (
            client.request(method, target, headers=reader, json={}).status_code == 403
        )
        assert (
            client.request(method, target, headers=manager, json={}).status_code == 422
        )


def test_roles_can_be_assigned_independently_per_endpoint(client, signing_key):
    custom_app = FastAPI(dependencies=[Depends(auth.authenticate_request)])

    @custom_app.get(
        "/manager", dependencies=[Depends(auth.require_roles("PROJECT_MANAGER_ROLE"))]
    )
    def manager_only():
        return {"ok": True}

    @custom_app.post("/reader", dependencies=[Depends(auth.require_roles("USER_ROLE"))])
    def reader_only():
        return {"ok": True}

    custom_client = TestClient(custom_app)
    reader = {"Authorization": f"Bearer {make_token(signing_key, ['USER_ROLE'])}"}
    manager = {
        "Authorization": f"Bearer {make_token(signing_key, ['PROJECT_MANAGER_ROLE'])}"
    }
    assert custom_client.get("/manager", headers=reader).status_code == 403
    assert custom_client.get("/manager", headers=manager).status_code == 200
    assert custom_client.post("/reader", headers=reader).status_code == 200
    assert custom_client.post("/reader", headers=manager).status_code == 403


def test_empty_role_requirement_is_rejected():
    with pytest.raises(ValueError):
        auth.require_roles()


def test_every_api_route_requires_a_role(client, signing_key):
    headers = {"Authorization": f"Bearer {make_token(signing_key, [])}"}
    for route in app.routes:
        if isinstance(route, APIRoute):
            path = re.sub(r"{[^}]+}", "invalid", route.path)
            for method in route.methods or ():
                response = client.request(method, path, headers=headers, json={})
                assert response.status_code == 403, f"{method} {route.path}"


def test_token_is_verified_once_per_request(client, monkeypatch, signing_key):
    key_service = MagicMock()
    key_service.get_signing_key_from_jwt.return_value.key = signing_key.public_key()
    monkeypatch.setattr(auth, "key_client", lambda url: key_service)
    token = make_token(signing_key, ["USER_ROLE"])
    assert (
        client.get(
            "/projects", headers={"Authorization": f"Bearer {token}"}
        ).status_code
        == 200
    )
    key_service.get_signing_key_from_jwt.assert_called_once_with(token)


def test_tokens_without_required_roles_are_forbidden(client, signing_key):
    token = make_token(signing_key)
    response = client.get("/projects", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "https://other.example.test/realms/python-api"},
        {"aud": "another-api"},
        {"exp": datetime(2000, 1, 1, tzinfo=timezone.utc)},
        {"nbf": datetime(2100, 1, 1, tzinfo=timezone.utc)},
        {"typ": "ID"},
        {"sub": None},
    ],
)
def test_invalid_access_token_claims_are_rejected(client, signing_key, changes):
    token = make_token(signing_key, ["USER_ROLE"], **changes)
    response = client.get("/projects", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_signature_and_malformed_token_are_rejected(client):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    for token in (make_token(other_key, ["USER_ROLE"]), "not-a-token"):
        response = client.get("/projects", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401


def test_service_account_with_manager_role_can_write(client, signing_key):
    token = make_token(
        signing_key,
        ["PROJECT_MANAGER_ROLE"],
        sub="service-account-id",
        client_id="python-rest-api",
    )
    response = client.post(
        "/projects", headers={"Authorization": f"Bearer {token}"}, json={}
    )
    assert response.status_code == 422


def test_keycloak_connection_failure_is_reported(client, monkeypatch, signing_key):
    def unavailable(token):
        raise PyJWKClientConnectionError("Keycloak unavailable")

    monkeypatch.setattr(
        auth,
        "key_client",
        lambda url: SimpleNamespace(get_signing_key_from_jwt=unavailable),
    )
    token = make_token(signing_key, ["USER_ROLE"])
    response = client.get("/projects", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 503


def test_openapi_and_swagger_remain_public_and_document_bearer_auth(client):
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["HTTPBearer"]["scheme"] == "bearer"
    assert schema["paths"]["/projects"]["get"]["security"] == [{"HTTPBearer": []}]


def test_security_headers_on_success_and_handled_errors(client, signing_key):
    reader = {"Authorization": f"Bearer {make_token(signing_key, ['USER_ROLE'])}"}
    responses = (
        (client.get("/docs"), 200),
        (client.get("/openapi.json"), 200),
        (client.get("/projects", headers=reader), 200),
        (client.get("/projects"), 401),
        (client.post("/projects", headers=reader, json={}), 403),
        (client.get("/projects/not-an-id", headers=reader), 422),
        (client.get("/not-found"), 404),
    )
    for response, expected_status in responses:
        assert response.status_code == expected_status
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["cross-origin-resource-policy"] == "same-origin"


def test_security_headers_on_unhandled_server_error(client, monkeypatch, signing_key):
    def broken_connection():
        raise RuntimeError("Database unavailable")

    monkeypatch.setitem(app.dependency_overrides, get_connection, broken_connection)
    token = make_token(signing_key, ["USER_ROLE"])
    response = TestClient(app, raise_server_exceptions=False).get(
        "/projects", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 500
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cross-origin-resource-policy"] == "same-origin"
