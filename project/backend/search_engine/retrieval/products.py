from __future__ import annotations

import asyncio
from dataclasses import dataclass

from project.backend.search_engine.personalization.context_encoder import (
    ContextQueryRepresentation,
)
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.entities import Product
from project.backend.search_engine.products.index import ProductHit, ProductIndex
from project.backend.search_engine.retrieval.fusion import (
    weighted_reciprocal_rank_fusion,
)
from project.backend.search_engine.schemas import SearchIntent
from project.backend.search_engine.ranking.product_constraints import select_offer


@dataclass
class RetrievalResult:
    products: list[Product]
    channel_hits: dict[str, list[ProductHit]]
    fused_scores: dict[str, float]
    excluded_count: int = 0


def fuse_channels(
    channels: dict[str, list[ProductHit]], config: PipelineConfig
) -> dict[str, float]:
    active = {
        key: hits
        for key, hits in channels.items()
        if hits and config.channel_weights.get(key, 0) > 0
    }
    rankings = {
        key: list(dict.fromkeys(hit.product.product_id for hit in hits))
        for key, hits in active.items()
    }
    if config.fusion in {"rrf", "weighted_rrf"}:
        weights = {
            key: 1.0 if config.fusion == "rrf" else config.channel_weights[key]
            for key in active
        }
        return weighted_reciprocal_rank_fusion(rankings, weights)
    scores: dict[str, float] = {}
    total_weight = sum(config.channel_weights[key] for key in active) or 1
    for key, hits in active.items():
        # Explicit min/max normalization per channel; missing modalities contribute zero.
        low, high = min(hit.score for hit in hits), max(hit.score for hit in hits)
        for hit in hits:
            normalized = (hit.score - low) / (high - low) if high > low else 1.0
            scores[hit.product.product_id] = (
                scores.get(hit.product.product_id, 0)
                + config.channel_weights[key] * normalized / total_weight
            )
    return scores


async def retrieve_products(
    index: ProductIndex,
    intent: SearchIntent,
    context: ContextQueryRepresentation,
    config: PipelineConfig,
    external: list[Product] | None = None,
) -> RetrievalResult:
    channels = list(context.vectors)
    retrieved = await asyncio.gather(
        *(
            index.search(
                channel,
                context.vectors[channel],
                config.channel_top_k,
                intent.target_categories,
            )
            for channel in channels
        )
    )
    hits: dict[str, list[ProductHit]] = dict(zip(channels, retrieved))
    hits["lexical"] = await index.lexical(
        intent.rewritten_query, config.channel_top_k, intent.target_categories
    )
    if external:
        hits["external"] = [
            ProductHit(product, 1 / (rank + 1))
            for rank, product in enumerate(external)
            if not intent.target_categories
            or product.category in intent.target_categories
        ]
    fused = fuse_channels(hits, config)
    by_id = {
        hit.product.product_id: hit.product
        for channel in hits.values()
        for hit in channel
    }
    ordered = sorted(fused, key=lambda pid: (-fused[pid], pid))
    eligible = [
        pid for pid in ordered if not select_offer(by_id[pid], intent, config)[1]
    ]
    selected = eligible[: config.candidate_budget]
    return RetrievalResult(
        [by_id[pid] for pid in selected], hits, fused, len(ordered) - len(eligible)
    )
