from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from pypdf import PdfReader
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from cineops.database import Project, ScreenplayVersion

SUPPORTED_TYPES = {"text/plain", "application/pdf"}


class ScreenplayUploadError(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedScreenplay:
    text: str
    page_offsets: list[int]


def extract_screenplay(content: bytes, content_type: str) -> ExtractedScreenplay:
    if content_type == "text/plain":
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ScreenplayUploadError("Text screenplays must use UTF-8 encoding") from error
        if not text.strip():
            raise ScreenplayUploadError("Screenplay is empty")
        return ExtractedScreenplay(text=text, page_offsets=[1])
    if content_type == "application/pdf":
        try:
            pages = [
                (page.extract_text() or "").strip() for page in PdfReader(BytesIO(content)).pages
            ]
        except Exception as error:
            raise ScreenplayUploadError("PDF could not be parsed") from error
        if not any(pages):
            raise ScreenplayUploadError("PDF contains no extractable text")
        offsets: list[int] = []
        line = 1
        for page in pages:
            offsets.append(line)
            line += page.count("\n") + 1
        return ExtractedScreenplay(text="\n\f\n".join(pages), page_offsets=offsets)
    raise ScreenplayUploadError("Only UTF-8 text and PDF screenplays are supported")


def store_screenplay(
    session: Session,
    project_id: int,
    filename: str,
    content_type: str,
    content: bytes,
    upload_dir: Path,
    max_bytes: int,
) -> tuple[ScreenplayVersion, bool]:
    project = session.get(Project, project_id)
    if project is None:
        raise ScreenplayUploadError("Project does not exist")
    if content_type not in SUPPORTED_TYPES:
        raise ScreenplayUploadError("Only UTF-8 text and PDF screenplays are supported")
    if not content or len(content) > max_bytes:
        raise ScreenplayUploadError(f"File must be between 1 and {max_bytes} bytes")
    digest = sha256(content).hexdigest()
    duplicate = session.scalar(
        select(ScreenplayVersion).where(
            ScreenplayVersion.project_id == project_id,
            ScreenplayVersion.content_sha256 == digest,
        )
    )
    if duplicate is not None:
        return duplicate, True
    extracted = extract_screenplay(content, content_type)
    current_version = session.scalar(
        select(func.max(ScreenplayVersion.version_number)).where(
            ScreenplayVersion.project_id == project_id
        )
    )
    suffix = ".pdf" if content_type == "application/pdf" else ".txt"
    storage_key = f"project-{project_id}/{uuid4().hex}{suffix}"
    destination = upload_dir / storage_key
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    version = ScreenplayVersion(
        project_id=project_id,
        version_number=(current_version or 0) + 1,
        filename=Path(filename).name,
        content_type=content_type,
        storage_key=storage_key,
        content_sha256=digest,
        extracted_text=extracted.text,
        processing_status="complete",
    )
    session.add(version)
    session.commit()
    session.refresh(version)
    return version, False
