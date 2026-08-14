from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete
from sqlalchemy.orm import Session

from cineops.database import ProductionRequirement, Scene, ScreenplayVersion

EXTRACTION_SCHEMA_VERSION = "1.0"
HEADING = re.compile(
    r"^(?P<ie>INT\.?|EXT\.?|INT\.?/EXT\.?)\s+(?P<location>.+?)\s+-\s+(?P<time>DAY|NIGHT|DAWN|DUSK|CONTINUOUS)$",
    re.IGNORECASE,
)


class RequirementResult(BaseModel):
    department: str
    category: str
    description: str
    source_excerpt: str
    source_page: int = Field(ge=1)
    confidence: float = Field(ge=0, le=1)


class SceneResult(BaseModel):
    scene_number: str
    heading: str
    location: str
    interior_exterior: str
    time_of_day: str
    source_page: int = Field(ge=1)
    source_start_line: int = Field(ge=1)
    source_end_line: int = Field(ge=1)
    complexity_score: float = Field(ge=0, le=1)
    requirements: list[RequirementResult] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    schema_version: str
    scenes: list[SceneResult]


class ExtractionProvider(Protocol):
    name: str
    model_version: str
    prompt_version: str

    def extract(self, screenplay: str) -> dict[str, object]: ...


@dataclass
class RuleBasedProvider:
    name: str = "local"
    model_version: str = "rules-v1"
    prompt_version: str = "extraction-v1"

    def extract(self, screenplay: str) -> dict[str, object]:
        lines = screenplay.splitlines()
        headings = [
            (index, match)
            for index, line in enumerate(lines)
            if (match := HEADING.match(line.strip()))
        ]
        scenes: list[dict[str, object]] = []
        for position, (start, match) in enumerate(headings):
            end = headings[position + 1][0] - 1 if position + 1 < len(headings) else len(lines) - 1
            body = lines[start + 1 : end + 1]
            requirements = self._requirements(body, start + 2)
            complexity = min(1.0, 0.1 + len(requirements) * 0.12)
            scenes.append(
                {
                    "scene_number": str(position + 1),
                    "heading": lines[start].strip(),
                    "location": match.group("location").strip(),
                    "interior_exterior": match.group("ie").replace(".", "").upper(),
                    "time_of_day": match.group("time").upper(),
                    "source_page": 1,
                    "source_start_line": start + 1,
                    "source_end_line": end + 1,
                    "complexity_score": complexity,
                    "requirements": requirements,
                }
            )
        return {"schema_version": EXTRACTION_SCHEMA_VERSION, "scenes": scenes}

    def _requirements(self, lines: list[str], first_line: int) -> list[dict[str, object]]:
        keywords = {
            "umbrella": ("art", "prop"),
            "car": ("transportation", "vehicle"),
            "uniform": ("wardrobe", "costume"),
            "explosion": ("stunts", "special_effect"),
            "crowd": ("casting", "extras"),
        }
        results: list[dict[str, object]] = []
        for offset, line in enumerate(lines):
            lowered = line.lower()
            for keyword, (department, category) in keywords.items():
                if re.search(rf"\b{re.escape(keyword)}\b", lowered):
                    results.append(
                        {
                            "department": department,
                            "category": category,
                            "description": keyword.title(),
                            "source_excerpt": line.strip(),
                            "source_page": 1,
                            "confidence": 0.85,
                            "source_line": first_line + offset,
                        }
                    )
        return results


class ExtractionError(ValueError):
    pass


def analyze_screenplay(
    session: Session, screenplay: ScreenplayVersion, provider: ExtractionProvider
) -> list[Scene]:
    if not screenplay.extracted_text:
        raise ExtractionError("Screenplay has no extracted text")
    try:
        result = ExtractionResult.model_validate(provider.extract(screenplay.extracted_text))
    except (ValidationError, TypeError, ValueError) as error:
        raise ExtractionError("Provider returned invalid structured output") from error
    if result.schema_version != EXTRACTION_SCHEMA_VERSION:
        raise ExtractionError("Unsupported extraction schema version")
    session.execute(delete(Scene).where(Scene.screenplay_id == screenplay.id))
    stored: list[Scene] = []
    for extracted_scene in result.scenes:
        scene = Scene(
            screenplay_id=screenplay.id,
            scene_number=extracted_scene.scene_number,
            heading=extracted_scene.heading,
            location=extracted_scene.location,
            interior_exterior=extracted_scene.interior_exterior,
            time_of_day=extracted_scene.time_of_day,
            source_page=extracted_scene.source_page,
            source_start_line=extracted_scene.source_start_line,
            source_end_line=extracted_scene.source_end_line,
            complexity_score=extracted_scene.complexity_score,
        )
        for requirement in extracted_scene.requirements:
            scene.requirements.append(
                ProductionRequirement(
                    department=requirement.department,
                    category=requirement.category,
                    description=requirement.description,
                    source_excerpt=requirement.source_excerpt,
                    source_page=requirement.source_page,
                    provider=provider.name,
                    model_version=provider.model_version,
                    prompt_version=provider.prompt_version,
                    confidence=requirement.confidence,
                    review_status="pending",
                )
            )
        stored.append(scene)
        session.add(scene)
    session.commit()
    return stored
