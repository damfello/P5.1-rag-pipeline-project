"""Frozen run configurations, read from configs/frozen.toml (ADR 0021)."""

import hashlib
import tomllib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .embeddings import SPECS
from .indexing import Strategy

DEFAULT_CONFIG = Path("configs/frozen.toml")


class RunSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    embedding_model: str
    strategy: Strategy
    k: int = Field(ge=1)
    min_score: float = Field(ge=-1.0, le=1.0)

    @field_validator("embedding_model")
    @classmethod
    def known_model(cls, value: str) -> str:
        if value not in SPECS:
            raise ValueError(f"unknown embedding model {value!r}")
        return value


class GenerationSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    generator: Literal["extractive"]
    max_sentences: int = Field(ge=1)


class FrozenConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    frozen_on: str
    calibrated_on: str
    selected: str
    generation: GenerationSettings
    runs: dict[str, RunSettings]

    @model_validator(mode="after")
    def selected_run_exists(self) -> "FrozenConfig":
        if self.selected not in self.runs:
            raise ValueError(f"selected run {self.selected!r} is not defined")
        return self

    def run(self, name: str | None) -> tuple[str, RunSettings]:
        """The named run, or the selected one when no name is given."""

        name = name or self.selected
        if name not in self.runs:
            raise ValueError(f"unknown run {name!r}; choose one of {sorted(self.runs)}")
        return name, self.runs[name]


def load_frozen(path: Path = DEFAULT_CONFIG) -> tuple[FrozenConfig, str]:
    """The validated configuration and the SHA-256 of its content.

    Line endings are normalised first, so a Windows checkout (CRLF) and a
    Linux one (LF) of the same file give the same hash.
    """

    raw = path.read_bytes().replace(b"\r\n", b"\n")
    config = FrozenConfig.model_validate(tomllib.loads(raw.decode("utf-8")))
    return config, hashlib.sha256(raw).hexdigest()
