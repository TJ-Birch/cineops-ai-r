from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from cineops.database import (
    ProductionRequirement,
    ProjectMembership,
    ProposedChange,
    Recommendation,
    ResearchReport,
    Scene,
    ScreenplayVersion,
    User,
)

ROLE_PERMISSIONS = {
    "owner": {"read", "write", "admin"},
    "editor": {"read", "write"},
    "viewer": {"read"},
}


class AuthError(ValueError):
    pass


def hash_password(password: str, salt: bytes | None = None) -> str:
    if len(password) < 12:
        raise AuthError("Password must be at least 12 characters")
    actual_salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), actual_salt, 310_000)
    return f"pbkdf2_sha256$310000${actual_salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(actual.hex(), expected)
    except (ValueError, TypeError):
        return False


def issue_token(user_id: int, secret: str, lifetime_seconds: int = 3600) -> str:
    payload = {
        "sub": user_id,
        "exp": int((datetime.now(timezone.utc) + timedelta(seconds=lifetime_seconds)).timestamp()),
    }
    body = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode()).rstrip(
        b"="
    )
    signature = hmac.new(secret.encode(), body, hashlib.sha256).digest()
    encoded_signature = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    return f"{body.decode()}.{encoded_signature}"


def verify_token(token: str, secret: str) -> int:
    try:
        body_text, signature_text = token.split(".", 1)
        body = body_text.encode()
        expected = hmac.new(secret.encode(), body, hashlib.sha256).digest()
        supplied = base64.urlsafe_b64decode(signature_text + "=" * (-len(signature_text) % 4))
        if not hmac.compare_digest(expected, supplied):
            raise AuthError("Invalid token")
        decoded = base64.urlsafe_b64decode(body_text + "=" * (-len(body_text) % 4))
        payload: dict[str, Any] = json.loads(decoded)
        if int(payload["exp"]) < int(datetime.now(timezone.utc).timestamp()):
            raise AuthError("Token expired")
        return int(payload["sub"])
    except (KeyError, ValueError, TypeError, json.JSONDecodeError) as error:
        raise AuthError("Invalid token") from error


def authorize_project(session: Session, user_id: int, project_id: int, permission: str) -> str:
    membership = session.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == user_id,
        )
    )
    if membership is None or permission not in ROLE_PERMISSIONS.get(membership.role, set()):
        raise AuthError("Project access denied")
    return membership.role


def project_for_resource(session: Session, resource: str, resource_id: int) -> int | None:
    if resource == "projects":
        return resource_id
    if resource == "screenplays":
        screenplay = session.get(ScreenplayVersion, resource_id)
        return screenplay.project_id if screenplay else None
    if resource == "scenes":
        scene = session.get(Scene, resource_id)
        return scene.screenplay.project_id if scene else None
    if resource == "requirements":
        requirement = session.get(ProductionRequirement, resource_id)
        return requirement.scene.screenplay.project_id if requirement else None
    if resource == "recommendations":
        recommendation = session.get(Recommendation, resource_id)
        return recommendation.project_id if recommendation else None
    if resource == "proposals":
        proposal = session.get(ProposedChange, resource_id)
        return proposal.project_id if proposal else None
    if resource == "research":
        report = session.get(ResearchReport, resource_id)
        return report.project_id if report else None
    return None


def create_user(session: Session, email: str, display_name: str, password: str) -> User:
    if session.scalar(select(User).where(User.email == email.lower())):
        raise AuthError("Email is already registered")
    user = User(
        email=email.lower(),
        display_name=display_name,
        password_hash=hash_password(password),
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate_user(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == email.lower()))
    if user is None or not verify_password(password, user.password_hash):
        raise AuthError("Invalid credentials")
    return user


def issue_file_grant(storage_key: str, user_id: int, secret: str, seconds: int = 300) -> str:
    digest = hashlib.sha256(storage_key.encode()).hexdigest()
    return issue_token(user_id, f"{secret}:{digest}", seconds)


def verify_file_grant(token: str, storage_key: str, secret: str) -> int:
    digest = hashlib.sha256(storage_key.encode()).hexdigest()
    return verify_token(token, f"{secret}:{digest}")
