import os
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient
from jwt.exceptions import (
    InvalidTokenError,
    PyJWKClientConnectionError,
    PyJWKClientError,
)

bearer = HTTPBearer(auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


@lru_cache(maxsize=8)
def key_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, timeout=5)


def authenticate_request(credentials: Credentials) -> frozenset[str]:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )

    issuer = os.environ.get(
        "KEYCLOAK_ISSUER", "http://localhost:8080/realms/python-api"
    )
    audience = os.environ.get("KEYCLOAK_AUDIENCE", "python-rest-api")
    jwks_url = os.environ.get(
        "KEYCLOAK_JWKS_URL", f"{issuer}/protocol/openid-connect/certs"
    )
    if not issuer or not audience or not jwks_url:
        raise RuntimeError("Keycloak issuer, audience, and JWKS URL must be set")

    try:
        signing_key = key_client(jwks_url).get_signing_key_from_jwt(
            credentials.credentials
        )
        claims = jwt.decode(
            credentials.credentials,
            signing_key.key,
            algorithms=["RS256"],
            issuer=issuer,
            audience=audience,
            options={"require": ["exp", "iat", "iss", "sub", "aud", "typ"]},
        )
    except PyJWKClientConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Keycloak signing keys are unavailable",
        ) from exc
    except (InvalidTokenError, PyJWKClientError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if claims.get("typ") != "Bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid access token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    realm_access = claims.get("realm_access")
    roles = realm_access.get("roles") if isinstance(realm_access, dict) else None
    return (
        frozenset(role for role in roles if isinstance(role, str))
        if isinstance(roles, list)
        else frozenset()
    )


def require_roles(*allowed_roles: str) -> Callable[[frozenset[str]], None]:
    if not allowed_roles:
        raise ValueError("At least one role must be specified")

    def check_roles(
        roles: Annotated[frozenset[str], Depends(authenticate_request)],
    ) -> None:
        if roles.isdisjoint(allowed_roles):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role",
            )

    return check_roles
