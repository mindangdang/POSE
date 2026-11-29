from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.entities import Offer, Product
from project.backend.search_engine.ranking.constraints import assess_intent
from project.backend.search_engine.schemas import SearchCandidate, SearchIntent


def product_candidate(
    product: Product, offer: Offer | None, config: PipelineConfig
) -> SearchCandidate:
    url = offer.product_url if offer else product.source_evidence[0]
    metadata = {
        key: fact.value
        for key, fact in product.attributes.items()
        if fact.source != "model_inference" and fact.confidence >= 0.8
    }
    if product.category:
        metadata["category"] = product.category
    if product.brand:
        metadata["brand"] = product.brand
    fresh = bool(
        offer
        and offer.observed_at
        and datetime.now(timezone.utc) - timedelta(hours=config.offer_max_age_hours)
        <= offer.observed_at
        <= datetime.now(timezone.utc) + timedelta(minutes=5)
    )
    if offer and fresh:
        if offer.price is not None:
            metadata.update(price=offer.price, currency=offer.currency)
        if offer.availability != "unknown":
            metadata["availability"] = offer.availability
    return SearchCandidate(
        document_id=product.product_id,
        product=product,
        canonical_url=url,
        source_url=url,
        title=product.title,
        snippet=product.description[:500],
        content=product.description,
        source=offer.source if offer else "product_corpus",
        document_type="product",
        metadata=metadata,
        fetched_at=offer.observed_at if offer else None,
    )


def select_offer(
    product: Product, intent: SearchIntent, config: PipelineConfig
) -> tuple[SearchCandidate | None, bool]:
    choices = []
    offers: list[Offer | None] = list(product.offers) or [None]
    for offer in offers:
        if offer is None and not product.source_evidence:
            continue
        candidate = product_candidate(product, offer, config)
        _, violated, unknown = assess_intent(candidate, intent)
        if not violated:
            choices.append(
                (
                    unknown,
                    offer.price if offer and offer.price is not None else math.inf,
                    candidate,
                )
            )
    if not choices:
        return None, True
    choices.sort(key=lambda item: (item[0], item[1], item[2].canonical_url))
    chosen = choices[0][2]
    # Only expose compatible offers; never combine the price of one with stock of another.
    allowed_urls = {
        candidate.canonical_url
        for unknown, _, candidate in choices
        if unknown == choices[0][0]
    }
    chosen.product = product.model_copy(
        update={"offers": [o for o in product.offers if o.product_url in allowed_urls]}
    )
    return chosen, False
