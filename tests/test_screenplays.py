from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from cineops.database import Base, Project
from cineops.screenplays import ScreenplayUploadError, extract_screenplay, store_screenplay


@pytest.fixture
def session() -> Session:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    session.add(Project(name="Upload Test"))
    session.commit()
    return session


def test_upload_versioning_and_duplicate_detection(session: Session, tmp_path: Path) -> None:
    project = session.query(Project).one()
    first, duplicate = store_screenplay(
        session, project.id, "draft.txt", "text/plain", b"INT. CAFE - DAY", tmp_path, 1000
    )
    same, is_duplicate = store_screenplay(
        session, project.id, "copy.txt", "text/plain", b"INT. CAFE - DAY", tmp_path, 1000
    )
    second, _ = store_screenplay(
        session, project.id, "revision.txt", "text/plain", b"EXT. ROOFTOP - NIGHT", tmp_path, 1000
    )
    assert duplicate is False
    assert is_duplicate is True
    assert same.id == first.id
    assert second.version_number == 2
    assert first.extracted_text == "INT. CAFE - DAY"
    assert (tmp_path / first.storage_key).is_file()


@pytest.mark.parametrize(
    ("content_type", "content", "message"),
    [
        ("image/png", b"png", "Only UTF-8 text and PDF"),
        ("text/plain", b"", "between 1 and 2"),
        ("text/plain", b"too long", "between 1 and 2"),
    ],
)
def test_upload_rejects_unsafe_files(
    session: Session, tmp_path: Path, content_type: str, content: bytes, message: str
) -> None:
    project = session.query(Project).one()
    with pytest.raises(ScreenplayUploadError, match=message):
        store_screenplay(session, project.id, "bad", content_type, content, tmp_path, 2)


def test_malformed_pdf_fails_cleanly() -> None:
    with pytest.raises(ScreenplayUploadError, match="PDF could not be parsed"):
        extract_screenplay(b"not-a-pdf", "application/pdf")


def test_text_line_evidence_is_preserved() -> None:
    result = extract_screenplay(b"INT. ROOM - DAY\nAction", "text/plain")
    assert result.text.splitlines()[1] == "Action"
    assert result.page_offsets == [1]
