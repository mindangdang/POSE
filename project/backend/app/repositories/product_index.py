from __future__ import annotations

import hashlib

from sqlalchemy import DateTime, cast, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from project.backend.app.db.models.product_search import (
    IndexedProduct,
    ProductOffer,
    ProductVector,
)
from project.backend.search_engine.products.entities import Product, merge_products
from project.backend.search_engine.products.index import ProductHit
from project.backend.search_engine.products.representation import Channel, product_text
from project.backend.search_engine.schemas import EmbeddingSpace, EmbeddingVector


def space_key(space: EmbeddingSpace) -> str:
    return hashlib.sha256(space.model_dump_json().encode()).hexdigest()


class PostgresProductIndex:
    """Exact vector search is the baseline. No mixed-space ANN index or implicit DB URL."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory
        self._vectors: dict[tuple[str, Channel, str, str], EmbeddingVector] = {}

    async def get(self, product_id: str) -> Product | None:
        return (await self._get_many([product_id])).get(product_id)

    async def _get_many(self, product_ids: list[str]) -> dict[str, Product]:
        if not product_ids:
            return {}
        async with self.session_factory() as db:
            rows = (
                await db.scalars(
                    select(IndexedProduct).where(
                        IndexedProduct.product_id.in_(product_ids)
                    )
                )
            ).all()
            offers = (
                await db.scalars(
                    select(ProductOffer).where(ProductOffer.product_id.in_(product_ids))
                )
            ).all()
            return {
                row.product_id: Product.model_validate(
                    {
                        **row.payload,
                        "offers": [
                            o.payload for o in offers if o.product_id == row.product_id
                        ],
                    }
                )
                for row in rows
            }

    async def upsert(self, products: list[Product]) -> None:
        async with self.session_factory() as db:
            for product in merge_products(products):
                values = dict(
                    product_id=product.product_id,
                    category=product.category,
                    search_text=product_text(product),
                    content_hash=product.content_hash,
                    payload=product.model_dump(mode="json", exclude={"offers"}),
                )
                await db.execute(
                    insert(IndexedProduct)
                    .values(**values)
                    .on_conflict_do_update(
                        index_elements=[IndexedProduct.product_id],
                        set_={k: v for k, v in values.items() if k != "product_id"},
                        where=cast(
                            IndexedProduct.payload["updated_at"].astext,
                            DateTime(timezone=True),
                        )
                        <= product.updated_at,
                    )
                )
                stored_hash = await db.scalar(
                    select(IndexedProduct.content_hash).where(
                        IndexedProduct.product_id == product.product_id
                    )
                )
                self._vectors = {
                    key: value
                    for key, value in self._vectors.items()
                    if key[0] != product.product_id or key[3] == stored_hash
                }
                await db.execute(
                    delete(ProductVector).where(
                        ProductVector.product_id == product.product_id,
                        ProductVector.content_hash != stored_hash,
                    )
                )
                for offer in product.offers:
                    values_offer = dict(
                        offer_id=offer.offer_id,
                        product_id=product.product_id,
                        payload=offer.model_dump(mode="json"),
                        observed_at=offer.observed_at,
                    )
                    stmt = insert(ProductOffer).values(**values_offer)
                    await db.execute(
                        stmt.on_conflict_do_update(
                            index_elements=[ProductOffer.offer_id],
                            set_={
                                "payload": stmt.excluded.payload,
                                "observed_at": stmt.excluded.observed_at,
                            },
                            where=(ProductOffer.product_id == product.product_id)
                            & (
                                ProductOffer.observed_at.is_(None)
                                | (
                                    stmt.excluded.observed_at
                                    >= ProductOffer.observed_at
                                )
                            ),
                        )
                    )
            await db.commit()

    async def cached_vector(
        self, product: Product, channel: Channel, space: EmbeddingSpace
    ) -> EmbeddingVector | None:
        key = (product.product_id, channel, space_key(space), product.content_hash)
        if key in self._vectors:
            return self._vectors[key]
        async with self.session_factory() as db:
            row = (
                await db.scalars(
                    select(ProductVector).where(
                        ProductVector.product_id == product.product_id,
                        ProductVector.channel == channel,
                        ProductVector.space_key == space_key(space),
                        ProductVector.content_hash == product.content_hash,
                    )
                )
            ).first()
            if row:
                self._vectors[key] = EmbeddingVector(
                    space=space, values=list(row.embedding)
                )
            return self._vectors.get(key)

    async def put_vector(
        self, product: Product, channel: Channel, vector: EmbeddingVector
    ) -> None:
        async with self.session_factory() as db:
            current_hash = await db.scalar(
                select(IndexedProduct.content_hash)
                .where(IndexedProduct.product_id == product.product_id)
                .with_for_update()
            )
            if current_hash != product.content_hash:
                return  # A newer import won while this vector was being computed.
            values = dict(
                product_id=product.product_id,
                channel=channel,
                space_key=space_key(vector.space),
                space=vector.space.model_dump(),
                dimension=vector.space.dimension,
                content_hash=product.content_hash,
                embedding=vector.values,
            )
            stmt = insert(ProductVector).values(**values)
            await db.execute(
                stmt.on_conflict_do_update(
                    index_elements=[
                        ProductVector.product_id,
                        ProductVector.channel,
                        ProductVector.space_key,
                    ],
                    set_={
                        "embedding": stmt.excluded.embedding,
                        "content_hash": stmt.excluded.content_hash,
                        "indexed_at": func.now(),
                    },
                )
            )
            await db.commit()
        self._vectors[
            (product.product_id, channel, space_key(vector.space), product.content_hash)
        ] = vector

    async def latest_vector(
        self, product: Product, channel: Channel
    ) -> EmbeddingVector | None:
        async with self.session_factory() as db:
            row = (
                await db.scalars(
                    select(ProductVector)
                    .where(
                        ProductVector.product_id == product.product_id,
                        ProductVector.channel == channel,
                        ProductVector.content_hash == product.content_hash,
                    )
                    .order_by(ProductVector.indexed_at.desc())
                    .limit(1)
                )
            ).first()
            return (
                EmbeddingVector(
                    space=EmbeddingSpace.model_validate(row.space),
                    values=list(row.embedding),
                )
                if row
                else None
            )

    async def search(
        self,
        channel: Channel,
        query: EmbeddingVector,
        limit: int,
        categories: list[str],
    ) -> list[ProductHit]:
        if limit <= 0 or not any(query.values):
            return []
        # Materialize the exact-space subset before vector arithmetic: PostgreSQL can
        # otherwise reorder predicates and evaluate distance on a different dimension.
        subset = (
            select(ProductVector)
            .join(IndexedProduct, IndexedProduct.product_id == ProductVector.product_id)
            .where(
                ProductVector.channel == channel,
                ProductVector.space_key == space_key(query.space),
                ProductVector.space == query.space.model_dump(),
                ProductVector.dimension == query.space.dimension,
                ProductVector.content_hash == IndexedProduct.content_hash,
            )
        )
        if categories:
            subset = subset.where(IndexedProduct.category.in_(categories))
        vectors = subset.cte("compatible_vectors").prefix_with("MATERIALIZED")
        distance = vectors.c.embedding.cosine_distance(query.values)
        statement = (
            select(
                vectors.c.product_id,
                distance.label("distance"),
                vectors.c.embedding,
                vectors.c.content_hash,
            )
            .order_by(distance, vectors.c.product_id)
            .limit(limit)
        )
        async with self.session_factory() as db:
            rows = (await db.execute(statement)).all()
        result = []
        products = await self._get_many([row[0] for row in rows])
        for pid, dist, embedding, content_hash in rows:
            product = products.get(pid)
            if product is not None and dist is not None and 1 - dist > 0:
                self._vectors[(pid, channel, space_key(query.space), content_hash)] = (
                    EmbeddingVector(space=query.space, values=list(embedding))
                )
                result.append(ProductHit(product, 1 - float(dist)))
        return result

    async def lexical(
        self, query: str, limit: int, categories: list[str]
    ) -> list[ProductHit]:
        document = func.to_tsvector("simple", IndexedProduct.search_text)
        tsquery = func.plainto_tsquery("simple", query)
        score = func.ts_rank_cd(document, tsquery)
        statement = select(IndexedProduct.product_id, score).where(
            document.op("@@")(tsquery)
        )
        if categories:
            statement = statement.where(IndexedProduct.category.in_(categories))
        async with self.session_factory() as db:
            rows = (
                await db.execute(
                    statement.order_by(score.desc(), IndexedProduct.product_id).limit(
                        limit
                    )
                )
            ).all()
        result = []
        products = await self._get_many([row[0] for row in rows])
        for pid, value in rows:
            product = products.get(pid)
            if product:
                result.append(ProductHit(product, float(value)))
        return result
