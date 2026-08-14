from pathlib import Path

import pytest

from cineops.evaluation import evaluate_extraction, reliable_extract
from cineops.extraction import RuleBasedProvider


def test_offline_extraction_evaluation_passes_release_thresholds() -> None:
    cases = Path(__file__).parents[1] / "evals" / "extraction_cases.json"
    metrics = evaluate_extraction(RuleBasedProvider(), cases)
    assert metrics.passes()
    assert metrics.schema_validity == 1


def test_provider_timeout_and_malformed_output_are_retried() -> None:
    class FlakyProvider:
        name = "flaky"
        model_version = "test"
        prompt_version = "test"

        def __init__(self) -> None:
            self.calls = 0

        def extract(self, screenplay: str) -> dict[str, object]:
            self.calls += 1
            if self.calls == 1:
                raise TimeoutError("timeout")
            if self.calls == 2:
                return {"bad": "shape"}
            return RuleBasedProvider().extract(screenplay)

    provider = FlakyProvider()
    result = reliable_extract(provider, "INT. ROOM - DAY\nAction", attempts=3)
    assert len(result.scenes) == 1
    assert provider.calls == 3


def test_exhausted_provider_retries_fail_without_partial_result() -> None:
    class BrokenProvider:
        name = "broken"
        model_version = "test"
        prompt_version = "test"

        def extract(self, screenplay: str) -> dict[str, object]:
            raise TimeoutError("offline")

    with pytest.raises(RuntimeError, match="after 2 attempts"):
        reliable_extract(BrokenProvider(), "INT. ROOM - DAY", attempts=2)
