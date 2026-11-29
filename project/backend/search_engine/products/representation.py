from __future__ import annotations

from typing import Literal

from project.backend.search_engine.products.entities import Product
from project.backend.search_engine.schemas import EmbeddingVector

Channel = Literal["semantic", "functional", "contextual", "visual"]
TEXT_CHANNELS: tuple[Channel, ...] = ("semantic", "functional", "contextual")


def product_text(product: Product, channel: Channel = "semantic") -> str:
    if channel == "functional":
        return " ".join(
            str(f.value) for f in [*product.functional_attributes, *product.affordances]
        )
    if channel == "contextual":
        return " ".join(str(f.value) for f in product.contextual_attributes)
    if channel == "visual":
        return ""  # A text surrogate must never be labeled image retrieval.
    return " ".join(
        filter(
            None,
            [
                product.title,
                product.brand,
                product.category,
                product.description,
                *(str(f.value) for f in product.aesthetic_attributes),
            ],
        )
    )


def compatible_similarity(left: EmbeddingVector, right: EmbeddingVector) -> float:
    from project.backend.search_engine.retrieval.dense import cosine_similarity

    return cosine_similarity(left, right)


def fuse_vectors(parts: list[tuple[float, EmbeddingVector]]) -> EmbeddingVector:
    import math

    if not parts or any(vector.space != parts[0][1].space for _, vector in parts):
        raise ValueError("Vector fusion requires one fully compatible embedding space")
    values = [
        sum(weight * vector.values[i] for weight, vector in parts)
        for i in range(parts[0][1].space.dimension)
    ]
    norm = math.sqrt(sum(value * value for value in values))
    return EmbeddingVector(
        space=parts[0][1].space, values=[v / norm for v in values] if norm else values
    )
