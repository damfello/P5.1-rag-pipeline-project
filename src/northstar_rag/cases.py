"""Evaluation cases: the labelled questions (contract validated on load)."""

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator


class EvaluationCase(BaseModel):
    """One labelled question from calibration.json or questions.json."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(min_length=1)
    question: str = Field(min_length=1)
    expected_sources: list[str]
    required_terms: list[str]
    should_abstain: bool

    @model_validator(mode="after")
    def labels_match_the_decision(self) -> "EvaluationCase":
        if self.should_abstain and (self.expected_sources or self.required_terms):
            raise ValueError(f"{self.id}: an abstention case has no sources or terms")
        if not self.should_abstain and not (
            self.expected_sources and self.required_terms
        ):
            raise ValueError(f"{self.id}: a supported case needs sources and terms")
        return self


def load_cases(path: Path) -> list[EvaluationCase]:
    """Load and validate a case file; IDs must be unique."""

    cases = TypeAdapter(list[EvaluationCase]).validate_python(
        json.loads(path.read_text(encoding="utf-8"))
    )
    ids = [case.id for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path.name}: case IDs must be unique")
    return cases
