from __future__ import annotations

import math

from project.backend.search_engine.personalization.context_encoder import (
    ContextQueryRepresentation,
    intent_text,
)
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.index import ProductIndex
from project.backend.search_engine.products.representation import (
    Channel,
    compatible_similarity,
    product_text,
)
from project.backend.search_engine.ranking.constraints import assess_intent
from project.backend.search_engine.ranking.product_constraints import select_offer
from project.backend.search_engine.retrieval.products import RetrievalResult
from project.backend.search_engine.retrieval.sparse import tokenize
from project.backend.search_engine.schemas import (
    EmbeddingVector,
    RankingFeatures,
    SearchIntent,
    SearchResult,
)


async def rank_products(
    retrieval: RetrievalResult,
    intent: SearchIntent,
    context: ContextQueryRepresentation,
    index: ProductIndex,
    config: PipelineConfig,
    limit: int,
    reranker_scores: dict[str, float] | None = None,
) -> tuple[list[SearchResult], list[SearchResult], int]:
    results: list[SearchResult] = []
    excluded = retrieval.excluded_count
    max_fused = max(retrieval.fused_scores.values(), default=1) or 1
    wanted = set(tokenize(intent_text(intent)))
    for product in retrieval.products:
        candidate, violated = select_offer(product, intent, config)
        if violated or candidate is None:
            excluded += 1
            continue
        evaluations, _, unknown = assess_intent(candidate, intent)
        body = " ".join(
            product_text(product, channel)
            for channel in ("semantic", "functional", "contextual")
        )
        terms = set(tokenize(body))
        lexical = len(wanted & terms) / max(1, len(wanted))
        relevance = lexical
        for channel, query_vector in context.vectors.items():
            if channel == "visual" or query_vector.space.pooling_method == "hashing":
                continue
            if config.channel_weights.get(channel, 0) <= 0:
                continue
            vector = await index.cached_vector(product, channel, query_vector.space)
            if vector:
                relevance = max(
                    relevance, max(0, compatible_similarity(query_vector, vector))
                )
        # Visual-only candidates are eligible if the requested image channel actually retrieved them.
        visual_hits = retrieval.channel_hits.get("visual", [])
        visual_score = next(
            (
                hit.score
                for hit in visual_hits
                if hit.product.product_id == product.product_id
            ),
            0,
        )
        relevance = max(relevance, visual_score)
        if relevance < config.min_relevance:
            continue
        positive = negative = 0.0
        for polarity, signals in (
            ("positive", intent.soft_preferences),
            ("negative", intent.negative_preferences),
        ):
            for signal in signals:
                signal_terms = set(tokenize(signal.value))
                match = len(signal_terms & terms) / max(1, len(signal_terms))
                strength = match * signal.importance * signal.confidence
                if polarity == "negative":
                    negative += strength
                else:
                    positive += strength
        for preference in context.selected_preferences:
            match = len(set(tokenize(preference.value)) & terms) / max(
                1, len(set(tokenize(preference.value)))
            )
            if preference.embedding and preference.embedding_space:
                preference_channel: Channel = (
                    "visual" if preference.modality == "visual" else "semantic"
                )
                stored = await index.cached_vector(
                    product, preference_channel, preference.embedding_space
                )
                if stored:
                    match = max(
                        match,
                        max(
                            0,
                            compatible_similarity(
                                EmbeddingVector(
                                    space=preference.embedding_space,
                                    values=preference.embedding,
                                ),
                                stored,
                            ),
                        ),
                    )
            strength = match * preference.weight * preference.confidence
            if preference.polarity == "negative":
                negative += strength
            else:
                positive += strength
        positive, negative = min(1, positive), min(1, negative)
        uncertainty = sum(e.status == "unknown" for e in evaluations) / max(
            1, len(evaluations)
        )
        fused = retrieval.fused_scores.get(product.product_id, 0) / max_fused
        # Fusion is an ordering feature, never the acceptance probability.
        score = 0.65 * fused + 0.35 * relevance
        if reranker_scores and product.product_id in reranker_scores:
            cross = 1 / (
                1 + math.exp(-max(-20, min(20, reranker_scores[product.product_id])))
            )
            score = 0.65 * score + 0.35 * cross
        if config.utility_enabled:
            score += 0.15 * positive - 0.15 * uncertainty
        score -= config.negative_penalty * negative
        reasons = ["상품 정보에 검색 의도와 관련된 근거가 있습니다"]
        if positive:
            reasons.append("저장한 선호와 일치하는 단서가 있습니다")
        if unknown:
            reasons.append("필수 조건 중 확인되지 않은 항목이 있습니다")
        results.append(
            SearchResult(
                document=candidate,
                rank=0,
                score=max(0, min(1, score)),
                verified=not unknown,
                reason="; ".join(reasons),
                evaluations=evaluations,
                satisfied_criteria=[
                    e.criterion_id for e in evaluations if e.status == "satisfied"
                ],
                uncertain_criteria=[
                    e.criterion_id for e in evaluations if e.status == "unknown"
                ],
                features=RankingFeatures(
                    query_relevance=min(1, relevance),
                    preference_compatibility=positive,
                    negative_preference_match=negative,
                    constraint_satisfaction=0 if unknown else 1,
                    evidence_quality=1 if product.source_evidence else 0.5,
                    content_availability=1,
                    uncertainty=uncertainty,
                ),
            )
        )
    results.sort(key=lambda result: (-result.score, result.document.document_id))
    verified = [r for r in results if r.verified][:limit]
    unverified = [r for r in results if not r.verified][: max(0, limit - len(verified))]
    for rank, result in enumerate([*verified, *unverified], 1):
        result.rank = rank
    return verified, unverified, excluded
