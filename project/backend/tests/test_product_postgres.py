from __future__ import annotations

import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from project.backend.app.db.base import Base
from project.backend.app.db.models.product_search import (
    IndexedProduct,
    ProductOffer,
    ProductVector,
)
from project.backend.app.repositories.product_index import PostgresProductIndex
from project.backend.search_engine.products.encoding import TextEncoder, index_products
from project.backend.search_engine.schemas import EmbeddingSpace, EmbeddingVector
from project.backend.search_engine.sources.product_fixture import fixture_products


@pytest.mark.integration
async def test_product_offers_pgvector_space_and_content_invalidation() -> None:
    raw = os.getenv("POSE_TEST_DATABASE_URL")
    if not raw:
        pytest.skip("POSE_TEST_DATABASE_URL not configured")
    url = make_url(raw).set(drivername="postgresql+psycopg")
    assert url.database == "pose_test", "Only disposable pose_test database is allowed"
    schema = f"pose_product_it_{uuid4().hex}"
    admin = create_async_engine(url)
    async with admin.begin() as db:
        await db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await db.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_async_engine(
        url,
        connect_args={"options": f"-c search_path={schema},public"},
        execution_options={"schema_translate_map": {None: schema}},
    )
    try:
        async with engine.begin() as db:
            await db.run_sync(
                lambda connection: Base.metadata.create_all(
                    connection,
                    tables=[
                        IndexedProduct.__table__,
                        ProductOffer.__table__,
                        ProductVector.__table__,
                    ],
                )
            )
        index = PostgresProductIndex(async_sessionmaker(engine, expire_on_commit=False))
        products = fixture_products()[:2]
        await index.upsert(products)
        space = EmbeddingSpace(
            model_id="test-only", model_version="v1", dimension=2, pooling_method="test"
        )
        first = EmbeddingVector(space=space, values=[1, 0])
        second = EmbeddingVector(space=space, values=[0, 1])
        await index.put_vector(products[0], "semantic", first)
        await index.put_vector(products[1], "semantic", second)
        # Context changes are passed to the actual SQL <=> operator, before LIMIT.
        assert (await index.search("semantic", first, 1, []))[
            0
        ].product.product_id == products[0].product_id
        assert (await index.search("semantic", second, 1, []))[
            0
        ].product.product_id == products[1].product_id
        other_space = space.model_copy(update={"preprocessing_version": "different"})
        assert (
            await index.search(
                "semantic", EmbeddingVector(space=other_space, values=[1, 0]), 2, []
            )
            == []
        )
        from project.backend.search_engine.pipeline import SearchPipeline
        from project.backend.search_engine.products.config import PipelineConfig
        from project.backend.search_engine.schemas import (
            EmbeddingBatch,
            Preference,
            SearchIntent,
            SearchRequest,
        )

        class ConstantQueryModel:
            async def embed(self, texts):
                return EmbeddingBatch(
                    space=space, embeddings=[[0.7, 0.7] for _ in texts]
                )

            async def rerank(self, query, documents):
                return None

        pipeline = SearchPipeline(
            index,
            model_client=ConstantQueryModel(),
            config=PipelineConfig(
                channel_weights={"semantic": 1}, channel_top_k=1, candidate_budget=1
            ),
        )
        req = SearchRequest(
            input_type="structured_intent",
            intent=SearchIntent(
                original_query="가방", objective="가방", target_categories=["가방"]
            ),
        )
        selected = []
        for values in ([1.0, 0.0], [0.0, 1.0]):
            pref = Preference(
                attribute="가방",
                value="taste",
                domain="가방",
                weight=1,
                embedding=values,
                embedding_space=space,
            )
            response = await pipeline.run(req, "u", [pref])
            selected.append(response.candidate_ids[0])
        assert selected == [products[0].product_id, products[1].product_id]
        # A different dimension in the same table must not cause mixed-dimension SQL errors.
        other_dim = space.model_copy(update={"dimension": 3})
        await index.put_vector(
            products[0], "semantic", EmbeddingVector(space=other_dim, values=[0, 0, 1])
        )
        assert (await index.search("semantic", first, 1, []))[
            0
        ].product.product_id == products[0].product_id
        loaded = await index.get(products[0].product_id)
        assert loaded.offers[0].price == products[0].offers[0].price
        assert await index.cached_vector(loaded, "semantic", space) == first
        stale = loaded.model_copy(
            update={
                "description": "obsolete content",
                "updated_at": loaded.updated_at - timedelta(days=1),
                "offers": [
                    loaded.offers[0].model_copy(
                        update={
                            "price": 1,
                            "observed_at": loaded.offers[0].observed_at
                            - timedelta(days=1),
                        }
                    )
                ],
            }
        )
        await index.upsert([stale])
        fresh = await index.get(loaded.product_id)
        assert fresh.content_hash == loaded.content_hash
        assert fresh.offers[0].price == loaded.offers[0].price
        assert await index.cached_vector(fresh, "semantic", space) == first
        await index.put_vector(stale, "semantic", second)
        assert (await index.latest_vector(fresh, "semantic")).space == other_dim
        assert await index.cached_vector(fresh, "semantic", space) == first
        changed = loaded.model_copy(update={"description": "new content"})
        await index.upsert([changed])
        assert await index.cached_vector(changed, "semantic", space) is None
        assert await index.cached_vector(loaded, "semantic", space) is None
        encoder = TextEncoder(None)
        await encoder.encode(["query"])
        assert await index_products(index, encoder, [changed]) > 0
        assert await index_products(index, encoder, [changed]) == 0
    finally:
        await engine.dispose()
        async with admin.begin() as db:
            await db.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin.dispose()
