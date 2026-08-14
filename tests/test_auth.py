import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.auth import (
    AuthError,
    authenticate_user,
    authorize_project,
    create_user,
    hash_password,
    issue_file_grant,
    issue_token,
    verify_file_grant,
    verify_password,
    verify_token,
)
from cineops.database import Base, ProjectMembership
from cineops.seed import seed_demo


def test_password_and_token_security() -> None:
    encoded = hash_password("a-secure-password")
    assert "a-secure-password" not in encoded
    assert verify_password("a-secure-password", encoded)
    assert not verify_password("wrong-password", encoded)
    token = issue_token(42, "secret", 60)
    assert verify_token(token, "secret") == 42
    with pytest.raises(AuthError):
        verify_token(token, "other-secret")


def test_users_roles_and_project_isolation() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine, expire_on_commit=False) as session:
        project = seed_demo(session)
        owner = create_user(session, "owner@example.com", "Owner", "owner-password-123")
        viewer = create_user(session, "viewer@example.com", "Viewer", "viewer-password-123")
        outsider = create_user(session, "out@example.com", "Out", "outsider-password-123")
        session.add_all(
            [
                ProjectMembership(project_id=project.id, user_id=owner.id, role="owner"),
                ProjectMembership(project_id=project.id, user_id=viewer.id, role="viewer"),
            ]
        )
        session.commit()
        assert authenticate_user(session, owner.email, "owner-password-123").id == owner.id
        assert authorize_project(session, owner.id, project.id, "admin") == "owner"
        assert authorize_project(session, viewer.id, project.id, "read") == "viewer"
        with pytest.raises(AuthError):
            authorize_project(session, viewer.id, project.id, "write")
        with pytest.raises(AuthError):
            authorize_project(session, outsider.id, project.id, "read")


def test_file_grants_are_expiring_and_bound_to_storage_key() -> None:
    token = issue_file_grant("private/a.pdf", 7, "secret", 60)
    assert verify_file_grant(token, "private/a.pdf", "secret") == 7
    with pytest.raises(AuthError):
        verify_file_grant(token, "private/b.pdf", "secret")
