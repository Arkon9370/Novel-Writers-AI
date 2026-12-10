"""Optional owner-scoped bearer authentication for shared deployments."""
import os
import time
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from memory.sql_models import Project, User
from memory.sql_store import get_or_create_user, session_scope

_bearer = HTTPBearer(auto_error=False)
_AUDIENCE = "novel-writer"


def issue_token(email: str) -> str:
    secret = os.environ.get("NOVEL_AUTH_SECRET", "")
    if len(secret) < 32:
        raise ValueError("Set NOVEL_AUTH_SECRET to a random value of at least 32 characters.")
    user = get_or_create_user(email.strip().lower())
    now = int(time.time())
    return jwt.encode({"sub": user.id, "aud": _AUDIENCE, "iat": now, "exp": now + 86400}, secret, algorithm="HS256")


def authenticate(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]) -> str | None:
    secret = os.environ.get("NOVEL_AUTH_SECRET")
    if not secret:
        return None
    if len(secret) < 32:
        raise HTTPException(503, "Authentication is misconfigured.")
    if credentials:
        try:
            token = jwt.decode(credentials.credentials, secret, algorithms=["HS256"], audience=_AUDIENCE,
                               options={"require": ["sub", "iat", "exp", "aud"]})
            with session_scope() as session:
                if session.get(User, token["sub"]):
                    return token["sub"]
        except jwt.InvalidTokenError:
            pass
    raise HTTPException(401, "Valid bearer token required.", headers={"WWW-Authenticate": "Bearer"})


Principal = Annotated[str | None, Depends(authenticate)]


def authorize_project(project_id: str, principal: str | None) -> Project:
    with session_scope() as session:
        project = session.get(Project, project_id)
        if project is None or (principal and project.user_id != principal):
            raise HTTPException(404, "Project not found")
        return project
