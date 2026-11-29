from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from project.backend.search_engine.products.entities import Product


class CriterionOperator(str, Enum):
    EQ = "eq"
    NEQ = "neq"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    CONTAINS = "contains"
    SEMANTIC_MATCH = "semantic_match"


class CriterionSource(str, Enum):
    EXPLICIT = "explicit"
    INFERRED = "inferred"
    USER_MEMORY = "user_memory"
    SESSION_CONTEXT = "session_context"
    EXTERNAL_AGENT = "external_agent"


class CriterionValueType(str, Enum):
    AUTO = "auto"
    NUMERIC = "numeric"
    DATE = "date"
    BOOLEAN = "boolean"
    ENUM = "enum"
    SEMANTIC = "semantic"


class Criterion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid4()))
    attribute: str = Field(min_length=1, max_length=120)
    operator: CriterionOperator
    value: str | float | bool | list[str]
    value_type: CriterionValueType = CriterionValueType.AUTO
    weight: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    is_hard_constraint: bool = False
    source: CriterionSource

    @model_validator(mode="after")
    def inferred_is_soft(self) -> "Criterion":
        if self.source == CriterionSource.INFERRED and self.is_hard_constraint:
            raise ValueError("Inferred requirements cannot be hard constraints")
        return self


class ConditionExpression(BaseModel):
    """Boolean composition for typed criteria using three-valued evaluation."""

    model_config = ConfigDict(extra="forbid")

    operator: Literal["and", "or", "not"] | None = None
    criterion: Criterion | None = None
    operands: list["ConditionExpression"] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_expression(self) -> "ConditionExpression":
        pending = [(self, 1)]
        count = 0
        while pending:
            node, depth = pending.pop()
            count += 1
            if depth > 8 or count > 64:
                raise ValueError("Conditions are limited to 8 levels and 64 nodes")
            pending.extend((child, depth + 1) for child in node.operands)
        if self.criterion is not None:
            if self.operator is not None or self.operands:
                raise ValueError("A leaf condition cannot have an operator or operands")
            return self
        if self.operator is None:
            raise ValueError("A condition requires either a criterion or an operator")
        if self.operator == "not" and len(self.operands) != 1:
            raise ValueError("NOT requires exactly one operand")
        if self.operator in {"and", "or"} and len(self.operands) < 2:
            raise ValueError("AND and OR require at least two operands")
        return self


class IntentSignal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str = Field(min_length=1, max_length=1000)
    source: Literal["explicit_user_input", "session_context", "long_term_preference", "behavioral_signal", "llm_inference", "external_agent"] = "explicit_user_input"
    confidence: float = Field(default=1, ge=0, le=1)
    importance: float = Field(default=1, ge=0, le=1)
    evidence: str | None = None


class NeedHypothesis(IntentSignal):
    product_categories: list[str] = Field(default_factory=list, max_length=5)


class SearchIntent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_query: str = Field(max_length=2000)
    objective: str = Field(min_length=1, max_length=4000)
    target_entity: str | None = None
    rewritten_query: str = ""
    target_categories: list[str] = Field(default_factory=list, max_length=10)
    need_hypotheses: list[NeedHypothesis] = Field(default_factory=list, max_length=8)
    functional_intents: list[IntentSignal] = Field(default_factory=list, max_length=10)
    aesthetic_intents: list[IntentSignal] = Field(default_factory=list, max_length=10)
    contextual_intents: list[IntentSignal] = Field(default_factory=list, max_length=10)
    soft_preferences: list[IntentSignal] = Field(default_factory=list, max_length=10)
    negative_preferences: list[IntentSignal] = Field(default_factory=list, max_length=10)
    reference_product_ids: list[str] = Field(default_factory=list, max_length=5)
    product_search_required: bool = True
    criteria: list[Criterion] = Field(default_factory=list, max_length=30)
    exclusions: list[Criterion] = Field(default_factory=list, max_length=30)
    condition: ConditionExpression | None = None
    sub_queries: list[str] = Field(default_factory=list, max_length=3)
    unresolved_information: list[str] = Field(default_factory=list)
    clarification_required: bool = False

    @model_validator(mode="after")
    def fill_rewrite(self) -> "SearchIntent":
        if not self.rewritten_query:
            self.rewritten_query = self.objective or self.original_query
        known: dict[str, Criterion] = {}
        pending = [self.condition] if self.condition else []
        expression_flags: set[bool] = set()
        all_criteria = [*self.criteria, *self.exclusions]
        while pending:
            node = pending.pop()
            if node.criterion:
                all_criteria.append(node.criterion)
                expression_flags.add(node.criterion.is_hard_constraint)
            else:
                pending.extend(node.operands)
        if len(expression_flags) > 1:
            raise ValueError("A condition expression cannot mix hard and soft leaves")
        for criterion in all_criteria:
            if criterion.id in known and criterion != known[criterion.id]:
                raise ValueError("A criterion ID must have one canonical definition")
            known[criterion.id] = criterion
        return self


class SearchContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locale: str = "ko-KR"
    session_id: str | None = Field(default=None, min_length=1, max_length=36)
    location: str | None = None
    task_context: str | None = None
    criteria_overrides: list[Criterion] | None = None
    exclusion_overrides: list[Criterion] | None = None


class PreferenceScope(str, Enum):
    SESSION = "session"
    DOMAIN = "domain"
    GLOBAL = "global"


class PreferenceSource(str, Enum):
    EXPLICIT = "explicit"
    INFERRED = "inferred"


class EmbeddingSpace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    model_id: str = Field(min_length=1)
    model_version: str = Field(min_length=1)
    dimension: int = Field(gt=0)
    pooling_method: str = Field(min_length=1)
    preprocessing_version: str = Field(default="text-v1", min_length=1)
    normalization: Literal["l2", "none"] = "l2"


class EmbeddingBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    space: EmbeddingSpace
    embeddings: list[list[float]]

    @field_validator("embeddings")
    @classmethod
    def validate_vectors(cls, vectors: list[list[float]], info):
        import math

        space = info.data.get("space")
        if space is None:
            return vectors
        for vector in vectors:
            if len(vector) != space.dimension or any(not math.isfinite(value) for value in vector):
                raise ValueError("Embedding dimensions or values do not match their declared space")
        return vectors


class EmbeddingVector(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    space: EmbeddingSpace
    values: list[float]

    @field_validator("values")
    @classmethod
    def validate_values(cls, values: list[float], info):
        import math

        space = info.data.get("space")
        if space is not None and (
            len(values) != space.dimension or any(not math.isfinite(value) for value in values)
        ):
            raise ValueError("Embedding dimensions or values do not match their declared space")
        return values


class Preference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(default_factory=lambda: str(uuid4()))
    user_id: str | None = None
    attribute: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=3000)
    polarity: Literal["positive", "negative"] = "positive"
    weight: float = Field(default=0.5, ge=0, le=1)
    confidence: float = Field(default=1.0, ge=0, le=1)
    scope: PreferenceScope = PreferenceScope.GLOBAL
    domain: str | None = None
    session_id: str | None = Field(default=None, min_length=1, max_length=36)
    source: PreferenceSource = PreferenceSource.EXPLICIT
    evidence_event_ids: list[str] = Field(default_factory=list)
    embedding: list[float] | None = None
    embedding_space: EmbeddingSpace | None = None
    product_id: str | None = None
    modality: Literal["text", "visual"] = "text"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SearchCandidate(BaseModel):
    model_config = ConfigDict(extra="allow")

    document_id: str
    product: Product | None = None
    canonical_url: str
    source_url: str
    title: str
    snippet: str = ""
    content: str = ""
    source: str = "unknown"
    document_type: str = "web_page"
    published_at: datetime | None = None
    fetched_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    embedding_model: str | None = None
    embedding_version: str | None = None
    embedding_dimension: int | None = None
    embedding_pooling_method: str | None = None
    embedding_content_hash: str | None = None
    embedding: list[float] | None = None
    retrieval_ranks: dict[str, int] = Field(default_factory=dict)

    @field_validator("canonical_url", "source_url")
    @classmethod
    def safe_http_url(cls, value: str) -> str:
        if not value.startswith(("https://", "http://")):
            raise ValueError("Only HTTP(S) URLs are supported")
        return value


class CriterionEvaluation(BaseModel):
    criterion_id: str
    document_id: str
    status: Literal["satisfied", "violated", "unknown"]
    confidence: float = Field(ge=0, le=1)
    evidence_excerpt: str | None = None
    evidence_url: str | None = None
    evidence_type: Literal["metadata", "content", "snippet", "none"] = "none"


class ConditionEvaluation(BaseModel):
    status: Literal["satisfied", "violated", "unknown"]
    confidence: float = Field(ge=0, le=1)
    evaluations: list[CriterionEvaluation] = Field(default_factory=list)


class RankingFeatures(BaseModel):
    query_relevance: float = Field(ge=0, le=1)
    preference_compatibility: float = Field(ge=0, le=1)
    constraint_satisfaction: float = Field(ge=0, le=1)
    evidence_quality: float = Field(ge=0, le=1)
    content_availability: float = Field(ge=0, le=1)
    uncertainty: float = Field(ge=0, le=1)
    negative_preference_match: float = Field(default=0, ge=0, le=1)


class SearchResult(BaseModel):
    document: SearchCandidate
    rank: int
    score: float = Field(ge=0, le=1)
    verified: bool
    reason: str
    satisfied_criteria: list[str] = Field(default_factory=list)
    uncertain_criteria: list[str] = Field(default_factory=list)
    evaluations: list[CriterionEvaluation] = Field(default_factory=list)
    features: RankingFeatures


class SearchTraceSpan(BaseModel):
    node: str
    status: str
    latency_ms: float = Field(ge=0)
    attributes: dict[str, Any] = Field(default_factory=dict)


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_type: Literal["natural_language", "structured_intent"] = "natural_language"
    query: str = Field(default="", max_length=2000)
    intent: SearchIntent | None = None
    session_id: str | None = Field(default=None, min_length=1, max_length=36)
    personalization_enabled: bool = True
    limit: int = Field(default=10, ge=1, le=10)
    context: SearchContext = Field(default_factory=SearchContext)

    @model_validator(mode="after")
    def validate_input(self) -> "SearchRequest":
        if self.input_type == "structured_intent":
            if self.intent is None:
                raise ValueError("structured_intent requires intent")
            self.query = self.intent.original_query or self.intent.objective
        elif not self.query.strip() or self.intent is not None:
            raise ValueError("natural_language requires a nonempty query and no intent")
        return self


class NaturalLanguageSearchRequest(SearchRequest):
    input_type: Literal["natural_language"] = "natural_language"  # type: ignore[assignment]


class StructuredIntentSearchRequest(SearchRequest):
    input_type: Literal["structured_intent"] = "structured_intent"  # type: ignore[assignment]


class SearchResponse(BaseModel):
    search_id: str
    session_id: str | None = None
    execution_id: str | None = None
    status: Literal["queued", "running", "completed", "partial", "cancelled", "failed", "clarification_required"]
    intent: SearchIntent | None = None
    preferences_used: list[str] = Field(default_factory=list)
    verified_results: list[SearchResult] = Field(default_factory=list)
    unverified_results: list[SearchResult] = Field(default_factory=list)
    excluded_result_count: int = 0
    tool_calls: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    trace: list[SearchTraceSpan] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
    pipeline_version: str = "product-v1"
    candidate_ids: list[str] = Field(default_factory=list)
    channel_candidates: dict[str, list[str]] = Field(default_factory=dict)


class FeedbackType(str, Enum):
    RESULT_CLICK = "RESULT_CLICK"
    RESULT_SAVE = "RESULT_SAVE"
    RESULT_DISMISS = "RESULT_DISMISS"
    RESULT_LIKE = "RESULT_LIKE"
    RESULT_DISLIKE = "RESULT_DISLIKE"
    CRITERION_CORRECTION = "CRITERION_CORRECTION"
    PREFERENCE_UPDATE = "PREFERENCE_UPDATE"
    PAIRWISE_PREFERENCE = "PAIRWISE_PREFERENCE"


class SearchFeedback(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(min_length=1, max_length=200)
    search_id: str
    document_id: str | None = None
    compared_document_id: str | None = None
    original_rank: int | None = Field(default=None, ge=1)
    feedback_type: FeedbackType
    feedback_reason: str | None = None
    affected_criterion: str | None = None
    feedback_scope: Literal["session", "related_searches"] = "session"
    preference: Preference | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def explicit_preference_for_learning(self) -> "SearchFeedback":
        if self.feedback_type == FeedbackType.PREFERENCE_UPDATE and self.preference is None:
            raise ValueError("PREFERENCE_UPDATE requires an explicit preference")
        if self.feedback_type == FeedbackType.PAIRWISE_PREFERENCE and (
            not self.document_id or not self.compared_document_id or self.document_id == self.compared_document_id
        ):
            raise ValueError("Pairwise feedback requires distinct exposed preferred and compared products")
        return self

