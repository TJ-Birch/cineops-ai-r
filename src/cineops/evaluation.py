from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from cineops.extraction import ExtractionProvider, ExtractionResult


@dataclass(frozen=True)
class EvaluationMetrics:
    schema_validity: float
    scene_precision: float
    scene_recall: float
    requirement_recall: float

    def passes(self) -> bool:
        return (
            self.schema_validity == 1.0
            and self.scene_precision >= 0.95
            and self.scene_recall >= 0.95
            and self.requirement_recall >= 0.80
        )


def evaluate_extraction(provider: ExtractionProvider, cases_path: Path) -> EvaluationMetrics:
    cases: list[dict[str, object]] = json.loads(cases_path.read_text())
    valid = 0
    predicted_scenes = 0
    expected_scenes = 0
    matched_scenes = 0
    expected_requirements = 0
    matched_requirements = 0
    for case in cases:
        expected = case["expected"]
        assert isinstance(expected, dict)
        try:
            result = ExtractionResult.model_validate(provider.extract(str(case["screenplay"])))
            valid += 1
        except ValidationError:
            continue
        expected_headings = set(expected["headings"])
        predicted_headings = {scene.heading for scene in result.scenes}
        predicted_scenes += len(predicted_headings)
        expected_scenes += len(expected_headings)
        matched_scenes += len(predicted_headings & expected_headings)
        expected_categories = set(expected["requirement_categories"])
        predicted_categories = {
            requirement.category for scene in result.scenes for requirement in scene.requirements
        }
        expected_requirements += len(expected_categories)
        matched_requirements += len(predicted_categories & expected_categories)
    count = len(cases) or 1
    return EvaluationMetrics(
        schema_validity=valid / count,
        scene_precision=matched_scenes / max(predicted_scenes, 1),
        scene_recall=matched_scenes / max(expected_scenes, 1),
        requirement_recall=matched_requirements / max(expected_requirements, 1),
    )


def reliable_extract(
    provider: ExtractionProvider, screenplay: str, attempts: int = 3
) -> ExtractionResult:
    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return ExtractionResult.model_validate(provider.extract(screenplay))
        except (ValidationError, TimeoutError, ValueError) as error:
            last_error = error
    raise RuntimeError(f"Extraction failed after {attempts} attempts") from last_error


def main() -> int:
    from cineops.extraction import RuleBasedProvider

    root = Path(__file__).parents[2]
    metrics = evaluate_extraction(RuleBasedProvider(), root / "evals" / "extraction_cases.json")
    print(json.dumps(metrics.__dict__, indent=2))
    return 0 if metrics.passes() else 1


if __name__ == "__main__":
    raise SystemExit(main())
