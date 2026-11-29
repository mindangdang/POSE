from __future__ import annotations

from pathlib import Path
from typing import Literal
import math

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PipelineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    version: str = "product-v1"
    context_strategy: Literal["query_only", "concatenation", "fusion"] = "fusion"
    fusion: Literal["rrf", "weighted_rrf", "weighted_score"] = "weighted_rrf"
    channel_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "lexical": 0.2,
            "semantic": 0.45,
            "functional": 0.2,
            "contextual": 0.1,
            "visual": 0.25,
            "external": 0.1,
        }
    )
    channel_top_k: int = Field(default=30, ge=1, le=500)
    candidate_budget: int = Field(default=60, ge=1, le=500)
    reranker_top_k: int = Field(default=20, ge=0, le=30)
    max_external_calls: int = Field(default=1, ge=0, le=2)
    deadline_seconds: float = Field(default=30, gt=0, le=120)
    preference_mass: float = Field(default=0.3, ge=0, le=0.4)
    min_relevance: float = Field(default=0.08, ge=0, le=1)
    negative_penalty: float = Field(default=0.3, ge=0, le=1)
    offer_max_age_hours: float = Field(default=24, gt=0)
    utility_enabled: bool = True
    evaluation_dataset: str | None = None
    selection_split: Literal["development"] | None = None

    @field_validator("channel_weights")
    @classmethod
    def valid_weights(cls, values: dict[str, float]) -> dict[str, float]:
        if set(values) - {
            "lexical",
            "semantic",
            "functional",
            "contextual",
            "visual",
            "external",
        }:
            raise ValueError("Unknown retrieval channel")
        if (
            not values
            or any(not math.isfinite(v) or v < 0 for v in values.values())
            or not any(values.values())
        ):
            raise ValueError(
                "Channel weights must be finite, nonnegative and have positive mass"
            )
        return values

    @classmethod
    def load(cls, path: str | None) -> PipelineConfig:
        return cls.model_validate_json(Path(path).read_text()) if path else cls()
