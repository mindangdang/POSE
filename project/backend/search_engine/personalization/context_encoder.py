from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timezone

from project.backend.search_engine.personalization.preferences import (
    conflicts_with_intent,
)
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.encoding import TextEncoder
from project.backend.search_engine.products.index import ProductIndex
from project.backend.search_engine.products.representation import (
    Channel,
    compatible_similarity,
    fuse_vectors,
)
from project.backend.search_engine.retrieval.sparse import tokenize
from project.backend.search_engine.schemas import (
    EmbeddingVector,
    Preference,
    SearchRequest,
    SearchIntent,
)


@dataclass
class ContextQueryRepresentation:
    vectors: dict[Channel, EmbeddingVector]
    selected_preferences: list[Preference] = field(default_factory=list)
    preference_relevance: dict[str, float] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def intent_text(intent: SearchIntent) -> str:
    return " ".join(
        [
            intent.original_query,
            intent.objective,
            *intent.target_categories,
            *(s.value for s in intent.functional_intents),
            *(s.value for s in intent.aesthetic_intents),
            *(s.value for s in intent.contextual_intents),
            *(s.value for s in intent.need_hypotheses),
            *(
                category
                for need in intent.need_hypotheses
                for category in need.product_categories
                if not intent.target_categories
            ),
            *(s.value for s in intent.soft_preferences),
            *(
                f"{c.attribute} {c.value}"
                for c in intent.criteria
                if c.operator.value != "neq"
            ),
        ]
    )[:6000]


async def encode_context(
    request: SearchRequest,
    intent: SearchIntent,
    preferences: list[Preference],
    encoder: TextEncoder,
    index: ProductIndex,
    config: PipelineConfig,
) -> ContextQueryRepresentation:
    original, structured = await encoder.encode(
        [intent.original_query, intent_text(intent)]
    )
    result = ContextQueryRepresentation(vectors={"semantic": original})
    if config.context_strategy == "query_only":
        return result
    anchor = fuse_vectors([(0.65, original), (0.35, structured)])
    # Scope is an eligibility rule, not a weak score multiplier.
    eligible = [
        p
        for p in preferences
        if request.personalization_enabled
        and (
            p.scope.value != "session"
            or (p.session_id is not None and p.session_id == request.context.session_id)
        )
        and (
            p.scope.value != "domain"
            or p.domain in [*intent.target_categories, request.context.task_context]
        )
        and not conflicts_with_intent(p, intent)
    ]
    eligible.sort(key=lambda p: (-p.weight * p.confidence, p.id))
    eligible = eligible[:100]
    text_preferences = [p for p in eligible if p.modality != "visual"]
    missing = [
        p
        for p in text_preferences
        if p.embedding is None or p.embedding_space != anchor.space
    ]
    for start in range(0, len(missing), 32):
        chunk = missing[start : start + 32]
        vectors = await encoder.encode([f"{p.attribute} {p.value}" for p in chunk])
        for preference, vector in zip(chunk, vectors):
            preference.embedding, preference.embedding_space = (
                vector.values,
                vector.space,
            )
    query_terms = set(tokenize(intent_text(intent)))
    weighted: list[tuple[float, Preference, EmbeddingVector]] = []
    for preference in text_preferences:
        assert preference.embedding is not None
        vector = EmbeddingVector(space=anchor.space, values=preference.embedding)
        similarity = max(0, compatible_similarity(structured, vector))
        scope_related = (
            preference.domain in intent.target_categories
            if preference.domain
            else False
        )
        lexical_related = bool(query_terms & set(tokenize(preference.attribute)))
        relevance = max(
            similarity, 0.8 if scope_related else 0.5 if lexical_related else 0
        )
        age = max(
            0,
            (datetime.now(timezone.utc) - preference.updated_at).total_seconds()
            / 86400,
        )
        decay = math.exp(-age / 180) if preference.source.value == "inferred" else 1
        strength = relevance * preference.weight * preference.confidence * decay
        if strength > 0.02:
            weighted.append((strength, preference, vector))
    weighted.sort(key=lambda item: (-item[0], item[1].id))
    weighted = weighted[:8]
    result.selected_preferences = [p for _, p, _ in weighted]
    result.preference_relevance = {p.id: weight for weight, p, _ in weighted}
    if config.context_strategy == "concatenation":
        text = intent_text(intent)
        text += " " + (request.context.task_context or "")[:500]
        # Do not encode negatives as positive search targets.
        text += (
            " "
            + " ".join(p.value for _, p, _ in weighted if p.polarity == "positive")[
                :1000
            ]
        )
        result.vectors["semantic"] = (await encoder.encode([text[:8000]]))[0]
    else:
        positive = [
            (weight, vector)
            for weight, p, vector in weighted
            if p.polarity == "positive"
        ]
        total = sum(weight for weight, _ in positive)
        # Absolute mass preserves weak evidence. No per-group softmax expansion.
        parts = [(1.0, anchor)] + [
            (config.preference_mass * weight / max(1, total), vector)
            for weight, vector in positive
        ]
        result.vectors["semantic"] = fuse_vectors(parts)
    functional = " ".join(
        [
            *(s.value for s in intent.functional_intents),
            *(s.value for s in intent.need_hypotheses),
        ]
    )
    contextual = " ".join(
        [
            *(s.value for s in intent.contextual_intents),
            request.context.task_context or "",
        ]
    )
    for channel, text in (("functional", functional), ("contextual", contextual)):
        if text.strip():
            result.vectors[channel] = (await encoder.encode([text[:4000]]))[0]  # type: ignore[index]
    # A reference product uses only a recorded, versioned image vector. No URL fetch here.
    visual_preferences = [
        p
        for p in eligible
        if p.modality == "visual"
        and p.embedding_space
        and p.embedding
        and (p.domain in intent.target_categories or p.scope.value == "session")
    ]
    result.selected_preferences.extend(visual_preferences)
    positive_visual = [p for p in visual_preferences if p.polarity == "positive"]
    if positive_visual:
        first_space = positive_visual[0].embedding_space
        compatible = [p for p in positive_visual if p.embedding_space == first_space]
        parts = [
            (
                p.weight * p.confidence,
                EmbeddingVector(space=p.embedding_space, values=p.embedding),
            )
            for p in compatible
            if p.embedding_space is not None and p.embedding is not None
        ]
        if parts and sum(weight for weight, _ in parts) > 0:
            result.vectors["visual"] = fuse_vectors(parts)
    references: list[EmbeddingVector] = []
    for pid in intent.reference_product_ids:
        product = await index.get(pid)
        reference_vector = (
            await index.latest_vector(product, "visual") if product else None
        )
        if reference_vector:
            references.append(reference_vector)
    if references:
        result.vectors["visual"] = fuse_vectors(
            [
                (1.0, vector)
                for vector in references
                if vector.space == references[0].space
            ]
        )
    if len(references) < len(intent.reference_product_ids):
        result.warnings.append(
            "일부 참조 상품에는 버전이 확인된 시각 벡터가 없어 이미지 검색에서 제외했습니다."
        )
    return result
