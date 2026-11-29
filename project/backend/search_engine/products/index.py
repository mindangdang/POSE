from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from project.backend.search_engine.products.entities import Product, merge_products
from project.backend.search_engine.products.representation import (
    Channel,
    compatible_similarity,
    product_text,
)
from project.backend.search_engine.retrieval.sparse import bm25_text_scores
from project.backend.search_engine.schemas import EmbeddingSpace, EmbeddingVector


@dataclass(frozen=True)
class ProductHit:
    product: Product
    score: float


class ProductIndex(Protocol):
    async def get(self, product_id: str) -> Product | None: ...
    async def upsert(self, products: list[Product]) -> None: ...
    async def cached_vector(
        self, product: Product, channel: Channel, space: EmbeddingSpace
    ) -> EmbeddingVector | None: ...
    async def put_vector(
        self, product: Product, channel: Channel, vector: EmbeddingVector
    ) -> None: ...
    async def latest_vector(
        self, product: Product, channel: Channel
    ) -> EmbeddingVector | None: ...
    async def search(
        self,
        channel: Channel,
        query: EmbeddingVector,
        limit: int,
        categories: list[str],
    ) -> list[ProductHit]: ...
    async def lexical(
        self, query: str, limit: int, categories: list[str]
    ) -> list[ProductHit]: ...


class MemoryProductIndex:
    """Exact reference index, also the explicitly selected fixture runtime."""

    def __init__(self) -> None:
        self.products: dict[str, Product] = {}
        self.vectors: dict[tuple[str, Channel, str, str], EmbeddingVector] = {}

    async def get(self, product_id: str) -> Product | None:
        return self.products.get(product_id)

    async def upsert(self, products: list[Product]) -> None:
        for product in merge_products([*self.products.values(), *products]):
            old = self.products.get(product.product_id)
            if old and old.content_hash != product.content_hash:
                self.vectors = {
                    key: value
                    for key, value in self.vectors.items()
                    if key[0] != product.product_id
                }
            self.products[product.product_id] = product

    async def cached_vector(
        self, product: Product, channel: Channel, space: EmbeddingSpace
    ) -> EmbeddingVector | None:
        return self.vectors.get(
            (product.product_id, channel, space.model_dump_json(), product.content_hash)
        )

    async def put_vector(
        self, product: Product, channel: Channel, vector: EmbeddingVector
    ) -> None:
        current = self.products.get(product.product_id)
        if current is None or current.content_hash != product.content_hash:
            return
        self.vectors[
            (
                product.product_id,
                channel,
                vector.space.model_dump_json(),
                product.content_hash,
            )
        ] = vector

    async def latest_vector(
        self, product: Product, channel: Channel
    ) -> EmbeddingVector | None:
        return next(
            (
                value
                for key, value in reversed(self.vectors.items())
                if key[0] == product.product_id
                and key[1] == channel
                and key[3] == product.content_hash
            ),
            None,
        )

    async def search(
        self,
        channel: Channel,
        query: EmbeddingVector,
        limit: int,
        categories: list[str],
    ) -> list[ProductHit]:
        hits = []
        for product in self.products.values():
            if categories and product.category not in categories:
                continue
            vector = await self.cached_vector(product, channel, query.space)
            if vector is not None:
                score = compatible_similarity(query, vector)
                if score > 0:
                    hits.append(ProductHit(product, score))
        return sorted(hits, key=lambda hit: (-hit.score, hit.product.product_id))[
            :limit
        ]

    async def lexical(
        self, query: str, limit: int, categories: list[str]
    ) -> list[ProductHit]:
        products = [
            p
            for p in self.products.values()
            if not categories or p.category in categories
        ]
        hits = [
            ProductHit(p, score)
            for p, score in zip(
                products, bm25_text_scores(query, [product_text(p) for p in products])
            )
        ]
        return sorted(
            (hit for hit in hits if hit.score > 0),
            key=lambda hit: (-hit.score, hit.product.product_id),
        )[:limit]
