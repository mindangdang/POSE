"""Explicit offline import: python -m project.backend.app.search.index_products --legacy."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from project.backend.app.db.models.product import Product as LegacyProduct
from project.backend.app.repositories.product_index import PostgresProductIndex
from project.backend.search_engine.models import ModelServerClient
from project.backend.search_engine.products.encoding import TextEncoder, index_products
from project.backend.search_engine.products.entities import Offer, Product
from project.backend.search_engine.products.representation import Channel
from project.backend.search_engine.schemas import EmbeddingVector


async def run(args: argparse.Namespace) -> None:
    url = os.environ.get("POSE_PRODUCT_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Set POSE_PRODUCT_DATABASE_URL explicitly; no implicit production database selection"
        )
    engine = create_async_engine(
        url.replace("postgresql://", "postgresql+psycopg://", 1)
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    index = PostgresProductIndex(factory)
    encoder = TextEncoder(None if args.hashing else ModelServerClient())
    await encoder.encode(["product corpus indexing"])
    if encoder.fallback and not args.hashing:
        raise RuntimeError(
            "Model unavailable. Use --hashing explicitly for a diagnostic index; no silent model replacement"
        )
    products: list[Product] = []
    if args.legacy:
        async with factory() as db:
            rows = (
                await db.scalars(select(LegacyProduct).order_by(LegacyProduct.id))
            ).all()
            for row in rows:
                pid = f"legacy-{row.id}"
                products.append(
                    Product(
                        product_id=pid,
                        title=row.title,
                        brand=row.brand,
                        category=row.category,
                        image_urls=[row.image_url]
                        if row.image_url
                        and row.image_url.startswith(("http://", "https://"))
                        else [],
                        source_evidence=[row.source_url],
                        offers=[
                            Offer(
                                offer_id=pid,
                                product_id=pid,
                                merchant=f"shop-{row.shop_id}",
                                product_url=row.source_url,
                                price=float(row.price) if row.price else None,
                                currency=row.currency,
                                availability="out_of_stock"
                                if row.is_soldout
                                else "unknown",
                                observed_at=None,
                                source="legacy_database",
                            )
                        ],
                    )
                )
    else:
        products = [
            Product.model_validate(item)
            for item in json.loads(Path(args.feed).read_text())
        ]
    generated = 0
    for start in range(0, len(products), 32):
        generated += await index_products(index, encoder, products[start : start + 32])
    # Optional vectors come from a trusted offline encoder manifest, not client search input.
    if args.vectors:
        for item in json.loads(Path(args.vectors).read_text()):
            product = await index.get(item["product_id"])
            channel: Channel = item["channel"]
            if channel not in {"semantic", "functional", "contextual", "visual"}:
                raise ValueError("Unknown vector channel")
            if product is None or product.content_hash != item["content_hash"]:
                raise ValueError(
                    "Vector manifest refers to missing or stale product content"
                )
            await index.put_vector(
                product, channel, EmbeddingVector.model_validate(item["vector"])
            )
    await engine.dispose()
    print(
        json.dumps(
            {
                "products": len(products),
                "generated_vectors": generated,
                "embedding_space": encoder.space.model_dump()
                if encoder.space
                else None,
            }
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Import permitted products without changing legacy data"
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--legacy", action="store_true")
    source.add_argument(
        "--feed", help="Product JSON array from a feed you are authorized to store"
    )
    parser.add_argument("--hashing", action="store_true")
    parser.add_argument("--vectors", help="Versioned vector JSON manifest")
    asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    main()
