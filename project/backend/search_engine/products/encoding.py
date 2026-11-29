from __future__ import annotations

from project.backend.search_engine.models import SearchModelClient
from project.backend.search_engine.products.entities import Product
from project.backend.search_engine.products.index import ProductIndex
from project.backend.search_engine.products.representation import (
    TEXT_CHANNELS,
    product_text,
)
from project.backend.search_engine.retrieval.dense import hashing_embedding
from project.backend.search_engine.schemas import EmbeddingSpace, EmbeddingVector

HASH_SPACE = EmbeddingSpace(
    model_id="pose-hashing-fallback-v1",
    model_version="v1",
    dimension=256,
    pooling_method="hashing",
    preprocessing_version="whitespace-v1",
)


class TextEncoder:
    """One request uses one space. A later model failure disables that channel."""

    def __init__(self, client: SearchModelClient | None) -> None:
        self.client = client
        self.space: EmbeddingSpace | None = None
        self.calls = 0
        self.fallback = False

    async def encode(self, texts: list[str]) -> list[EmbeddingVector]:
        if not texts:
            return []
        if self.space != HASH_SPACE and self.client is not None:
            self.calls += 1
            batch = await self.client.embed(texts)
            if batch is not None and len(batch.embeddings) == len(texts):
                if self.space is not None and batch.space != self.space:
                    raise ValueError("Embedding space changed during request")
                self.space = batch.space
                return [
                    EmbeddingVector(space=batch.space, values=v)
                    for v in batch.embeddings
                ]
            if self.space is not None:
                raise RuntimeError(
                    "Embedding channel unavailable after context encoding"
                )
        self.space = HASH_SPACE
        self.fallback = True
        return [
            EmbeddingVector(
                space=HASH_SPACE, values=hashing_embedding(text, HASH_SPACE.dimension)
            )
            for text in texts
        ]


async def index_products(
    index: ProductIndex, encoder: TextEncoder, products: list[Product]
) -> int:
    if encoder.space is None:
        raise ValueError("Select query space before indexing")
    await index.upsert(products)
    missing = [
        (product, channel, product_text(product, channel))
        for product in products
        for channel in TEXT_CHANNELS
        if product_text(product, channel)
        and await index.cached_vector(product, channel, encoder.space) is None
    ]
    for start in range(0, len(missing), 32):
        chunk = missing[start : start + 32]
        vectors = await encoder.encode([text for _, _, text in chunk])
        for (product, channel, _), vector in zip(chunk, vectors):
            await index.put_vector(product, channel, vector)
    return len(missing)
