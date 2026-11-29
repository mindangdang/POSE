from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from project.backend.search_engine.personalization.context_encoder import (
    ContextQueryRepresentation,
    encode_context,
)
from project.backend.search_engine.pipeline import SearchPipeline
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.encoding import (
    HASH_SPACE,
    TextEncoder,
    index_products,
)
from project.backend.search_engine.products.entities import ProductFact, merge_products
from project.backend.search_engine.products.index import MemoryProductIndex, ProductHit
from project.backend.search_engine.products.representation import (
    compatible_similarity,
    fuse_vectors,
)
from project.backend.search_engine.ranking.products import rank_products, select_offer
from project.backend.search_engine.retrieval.products import (
    fuse_channels,
    retrieve_products,
    RetrievalResult,
)
from project.backend.search_engine.schemas import (
    ConditionExpression,
    Criterion,
    EmbeddingBatch,
    EmbeddingSpace,
    EmbeddingVector,
    Preference,
    SearchIntent,
    SearchRequest,
)
from project.backend.search_engine.sources.product_fixture import fixture_products


SPACE = EmbeddingSpace(
    model_id="test-encoder",
    model_version="test-only",
    dimension=2,
    pooling_method="test",
)


def vector(x: float, y: float, space: EmbeddingSpace = SPACE) -> EmbeddingVector:
    return EmbeddingVector(space=space, values=[x, y])


def hard(attribute: str, value: str | float, operator: str = "eq") -> Criterion:
    return Criterion.model_validate(
        dict(
            attribute=attribute,
            value=value,
            operator=operator,
            source="explicit",
            is_hard_constraint=True,
            weight=1,
            confidence=1,
        )
    )


def intent(query: str = "가방", **kwargs) -> SearchIntent:
    return SearchIntent(original_query=query, objective=query, **kwargs)


def request(value: SearchIntent | None = None, **kwargs) -> SearchRequest:
    return SearchRequest(
        input_type="structured_intent", intent=value or intent(), **kwargs
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("model_id", "different"),
        ("model_version", "revision2"),
        ("pooling_method", "mean"),
        ("preprocessing_version", "v2"),
        ("normalization", "none"),
    ],
)
def test_every_embedding_contract_field_is_checked(field, value) -> None:
    other = SPACE.model_copy(update={field: value})
    with pytest.raises(ValueError):
        compatible_similarity(vector(1, 0), vector(1, 0, other))
    with pytest.raises(ValueError):
        fuse_vectors([(1, vector(1, 0)), (1, vector(1, 0, other))])


def test_strict_input_and_inferred_hard_constraints() -> None:
    with pytest.raises(ValidationError):
        SearchRequest(query="")
    with pytest.raises(ValidationError):
        SearchRequest(input_type="structured_intent")
    with pytest.raises(ValidationError):
        Criterion.model_validate(
            {**hard("price", 100).model_dump(), "source": "inferred"}
        )


@pytest.mark.asyncio
async def test_product_offer_merge_preserves_variants_and_observation_freshness() -> (
    None
):
    first, second = fixture_products()[:2]
    old_offer = first.offers[0].model_copy(
        update={
            "observed_at": datetime.now(timezone.utc) - timedelta(days=4),
            "price": 1,
        }
    )
    duplicate = first.model_copy(
        update={
            "offers": [
                old_offer,
                first.offers[0].model_copy(update={"offer_id": "another-merchant"}),
            ]
        }
    )
    merged = merge_products([first, duplicate, second])
    assert len(merged) == 2
    assert len(merged[0].offers) == 2
    assert merged[0].offers[0].price == first.offers[0].price
    assert (
        first.content_hash
        == first.model_copy(update={"offers": [old_offer]}).content_hash
    )


@pytest.mark.asyncio
async def test_context_vector_changes_actual_index_candidates_and_opt_out() -> None:
    products = fixture_products()[:2]
    index = MemoryProductIndex()
    await index.upsert(products)
    await index.put_vector(products[0], "semantic", vector(1, 0))
    await index.put_vector(products[1], "semantic", vector(0, 1))

    class Model:
        async def embed(self, texts):
            return EmbeddingBatch(space=SPACE, embeddings=[[0.7, 0.7] for _ in texts])

    config = PipelineConfig(
        channel_top_k=1, candidate_budget=1, channel_weights={"semantic": 1}
    )
    chosen = []
    for values in ([1.0, 0.0], [0.0, 1.0]):
        preference = Preference(
            attribute="가방",
            value="taste",
            embedding=values,
            embedding_space=SPACE,
            weight=1,
            domain="가방",
        )
        req = request(intent(target_categories=["가방"]))
        rep = await encode_context(
            req, req.intent, [preference], TextEncoder(Model()), index, config
        )
        selected = await retrieve_products(index, req.intent, rep, config)
        chosen.append(selected.products[0].product_id)
    assert chosen == ["bag-black", "bag-color"]
    disabled = request(
        intent(target_categories=["가방"]), personalization_enabled=False
    )
    rep = await encode_context(
        disabled, disabled.intent, [preference], TextEncoder(Model()), index, config
    )
    assert rep.selected_preferences == []
    assert rep.vectors["semantic"].values[0] == pytest.approx(
        rep.vectors["semantic"].values[1]
    )


@pytest.mark.asyncio
async def test_visual_only_candidate_enters_fusion_and_missing_image_is_disabled() -> (
    None
):
    products = fixture_products()[:2]
    index = MemoryProductIndex()
    await index.upsert(products)
    await index.put_vector(products[1], "visual", vector(1, 0))
    rep = ContextQueryRepresentation(vectors={"visual": vector(1, 0)})
    output = await retrieve_products(
        index, intent("unrelatedwords"), rep, PipelineConfig()
    )
    assert [p.product_id for p in output.products] == ["bag-color"]
    assert output.channel_hits["visual"][0].product.product_id == "bag-color"
    req = request(intent(reference_product_ids=["missing"]))
    rep = await encode_context(
        req, req.intent, [], TextEncoder(None), index, PipelineConfig()
    )
    assert "visual" not in rep.vectors
    assert rep.warnings


@pytest.mark.asyncio
async def test_functional_vector_can_verify_relevance_without_word_overlap() -> None:
    index = MemoryProductIndex()
    product = fixture_products()[0]
    await index.upsert([product])
    await index.put_vector(product, "functional", vector(1, 0))
    rep = ContextQueryRepresentation(vectors={"functional": vector(1, 0)})
    config = PipelineConfig(channel_weights={"functional": 1})
    search_intent = intent("no-literal-overlap")
    retrieved = await retrieve_products(index, search_intent, rep, config)
    verified, _, _ = await rank_products(
        retrieved, search_intent, rep, index, config, 5
    )
    assert [r.document.document_id for r in verified] == [product.product_id]


@pytest.mark.asyncio
async def test_stored_product_and_preference_vectors_are_reused_and_content_invalidates() -> (
    None
):
    class Model:
        calls = 0

        async def embed(self, texts):
            self.calls += len(texts)
            return EmbeddingBatch(space=SPACE, embeddings=[[1.0, 0.0] for _ in texts])

    client = Model()
    encoder = TextEncoder(client)
    await encoder.encode(["query"])
    index = MemoryProductIndex()
    product = fixture_products()[0]
    assert await index_products(index, encoder, [product]) > 0
    calls = client.calls
    assert await index_products(index, encoder, [product]) == 0
    assert client.calls == calls
    pref = Preference(
        attribute="가방", value="bag", embedding=[1.0, 0.0], embedding_space=SPACE
    )
    req = request()
    await encode_context(req, req.intent, [pref], encoder, index, PipelineConfig())
    assert client.calls == calls + 2  # Query and structured intent only.
    changed = product.model_copy(update={"description": "changed description"})
    await index.upsert([changed])
    assert await index.cached_vector(changed, "semantic", SPACE) is None
    assert await index_products(index, encoder, [changed]) > 0


@pytest.mark.asyncio
async def test_context_batches_missing_vectors_after_scope_filtering() -> None:
    class Model:
        def __init__(self):
            self.batch_sizes = []

        async def embed(self, texts):
            self.batch_sizes.append(len(texts))
            return EmbeddingBatch(space=SPACE, embeddings=[[1.0, 0.0] for _ in texts])

    client = Model()
    preferences = [
        Preference(
            attribute="가방", value="wrong session", scope="session", session_id="other"
        )
        for _ in range(100)
    ] + [Preference(attribute="가방", value=f"taste {i}") for i in range(65)]
    req = request()
    result = await encode_context(
        req,
        req.intent,
        preferences,
        TextEncoder(client),
        MemoryProductIndex(),
        PipelineConfig(),
    )
    assert client.batch_sizes == [2, 32, 32, 1]
    assert len(result.selected_preferences) == 8
    assert all(p.embedding is None for p in preferences[:100])
    assert all(p.embedding_space == SPACE for p in preferences[100:])


@pytest.mark.asyncio
async def test_negative_only_profile_reduces_score() -> None:
    index = MemoryProductIndex()
    products = fixture_products()[:2]
    rep = ContextQueryRepresentation(vectors={})
    retrieval = RetrievalResult(products, {}, {p.product_id: 1 for p in products})
    config = PipelineConfig()
    before, _, _ = await rank_products(retrieval, intent(), rep, index, config, 10)
    rep.selected_preferences = [
        Preference(attribute="가방", value="black", polarity="negative", weight=1)
    ]
    after, _, _ = await rank_products(retrieval, intent(), rep, index, config, 10)
    scores_before = {r.document.document_id: r.score for r in before}
    scores_after = {r.document.document_id: r.score for r in after}
    assert scores_after["bag-black"] < scores_before["bag-black"]
    assert scores_after["bag-color"] == scores_before["bag-color"]


def test_canonical_or_not_and_price_constraints_on_same_offer() -> None:
    product = fixture_products()[0]
    a, b = hard("category", "가방"), hard("price", 10000, "lte")
    expression = ConditionExpression(
        operator="or",
        operands=[ConditionExpression(criterion=a), ConditionExpression(criterion=b)],
    )
    target = intent(criteria=[a, b], condition=expression)
    selected, excluded = select_offer(product, target, PipelineConfig())
    assert selected is not None and not excluded
    target.condition = ConditionExpression(operator="and", operands=expression.operands)
    assert select_offer(product, target, PipelineConfig())[1]
    target = intent(
        condition=ConditionExpression(
            operator="not", operands=[ConditionExpression(criterion=a)]
        )
    )
    assert select_offer(product, target, PipelineConfig())[1]
    stale = product.model_copy(
        update={"offers": [product.offers[0].model_copy(update={"observed_at": None})]}
    )
    selected, _ = select_offer(stale, intent(criteria=[b]), PipelineConfig())
    assert selected is not None
    assert "price" not in selected.metadata


@pytest.mark.asyncio
async def test_unverified_offers_and_inferred_facts_do_not_become_verified() -> None:
    product = fixture_products()[0]
    product.offers[0].observed_at = None
    product.attributes["width_cm"] = ProductFact(value=40, source="model_inference")
    pipeline = SearchPipeline(MemoryProductIndex(), seed_products=[product])
    response = await pipeline.run(
        request(
            intent(criteria=[hard("price", 50000, "lte"), hard("width_cm", 50, "lte")])
        ),
        "u",
    )
    assert response.verified_results == []
    assert len(response.unverified_results) == 1
    assert all(
        e.status == "unknown" for e in response.unverified_results[0].evaluations
    )


@pytest.mark.asyncio
async def test_structured_intent_bypasses_parser_and_discovers_abstract_need() -> None:
    class RejectParser:
        async def parse(self, request):
            raise AssertionError("Structured intent must not invoke parser")

    pipeline = SearchPipeline(
        MemoryProductIndex(), seed_products=fixture_products(), parser=RejectParser()
    )
    response = await pipeline.run(
        request(
            intent(
                "차분한 집중 환경",
                need_hypotheses=[{"value": "시각적 복잡성 감소"}],
                functional_intents=[{"value": "책상 정리"}],
            )
        ),
        "u",
    )
    assert "organizer" in response.candidate_ids
    assert "stand-small" in response.channel_candidates["functional"]
    assert response.status != "failed"
    response = await pipeline.run(request(intent("양자 우주선 반물질")), "u")
    assert not response.verified_results and not response.unverified_results
    response = await pipeline.run(request(intent(product_search_required=False)), "u")
    assert response.candidate_ids == [] and response.status == "completed"


@pytest.mark.asyncio
async def test_rrf_selected_candidates_reach_cross_encoder_not_insertion_order() -> (
    None
):
    products = fixture_products()

    class Model:
        seen = []

        async def embed(self, texts):
            return None

        async def rerank(self, query, documents):
            self.seen = [d["id"] for d in documents]
            return None

    model = Model()
    response = await SearchPipeline(
        MemoryProductIndex(),
        seed_products=list(reversed(products)),
        model_client=model,
        config=PipelineConfig(reranker_top_k=2),
    ).run(request(intent("minimal black commute bag")), "u")
    assert model.seen == response.candidate_ids[:2]
    assert model.seen[0] == "bag-black"


@pytest.mark.asyncio
async def test_deadline_fallback_enforces_hard_constraints_and_cancellation() -> None:
    class SlowModel:
        async def embed(self, texts):
            return None

        async def rerank(self, query, documents):
            await asyncio.sleep(10)

    pipeline = SearchPipeline(
        MemoryProductIndex(),
        seed_products=fixture_products(),
        model_client=SlowModel(),
        config=PipelineConfig(deadline_seconds=0.03),
    )
    response = await pipeline.run(
        request(intent(criteria=[hard("price", 50000, "lte")])), "u"
    )
    assert response.status == "partial"
    assert response.verified_results
    assert all(r.document.metadata["price"] <= 50000 for r in response.verified_results)
    task = asyncio.create_task(pipeline.run(request(), "u"))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_scope_conflict_and_weak_preferences_are_not_amplified() -> None:
    req = request(
        intent(target_categories=["가방"], criteria=[hard("color", "black")]),
        context={"session_id": "one"},
    )
    preferences = [
        Preference.model_validate(p)
        for p in [
            {"attribute": "color", "value": "white", "weight": 1},
            {
                "attribute": "가방",
                "value": "travel",
                "scope": "session",
                "session_id": "two",
            },
            {"attribute": "의자", "value": "wood", "scope": "domain", "domain": "의자"},
            {"attribute": "가방", "value": "black", "weight": 0.001},
        ]
    ]
    rep = await encode_context(
        req,
        req.intent,
        preferences,
        TextEncoder(None),
        MemoryProductIndex(),
        PipelineConfig(),
    )
    assert rep.selected_preferences == []
    assert rep.vectors["semantic"].space == HASH_SPACE


@pytest.mark.parametrize("method", ["rrf", "weighted_rrf", "weighted_score"])
def test_fusion_budget_dedup_and_weights(method) -> None:
    products = fixture_products()[:2]
    channels = {
        "semantic": [ProductHit(products[0], 0.9), ProductHit(products[1], 0.2)],
        "visual": [ProductHit(products[1], 0.8)],
    }
    config = PipelineConfig(
        fusion=method, channel_weights={"semantic": 0.1, "visual": 1}
    )
    scores = fuse_channels(channels, config)
    assert set(scores) == {"bag-black", "bag-color"}
    assert scores["bag-color"] > scores["bag-black"]


@pytest.mark.asyncio
async def test_hard_filter_precedes_total_candidate_budget() -> None:
    products = fixture_products()[:3]
    # Highest channel rank violates the budget; eligible later candidates must survive.
    index = MemoryProductIndex()
    await index.upsert(products)
    for position, product in enumerate(reversed(products)):
        await index.put_vector(product, "semantic", vector(1, position * 0.1))
    rep = ContextQueryRepresentation(vectors={"semantic": vector(1, 0)})
    retrieved = await retrieve_products(
        index,
        intent(criteria=[hard("price", 50000, "lte")]),
        rep,
        PipelineConfig(
            channel_top_k=3, candidate_budget=1, channel_weights={"semantic": 1}
        ),
    )
    assert len(retrieved.products) == 1
    assert retrieved.products[0].offers[0].price <= 50000
    assert retrieved.excluded_count == 1


@pytest.mark.asyncio
async def test_mid_request_model_failure_changes_whole_text_space() -> None:
    class FlakyModel:
        calls = 0

        async def embed(self, texts):
            self.calls += 1
            return (
                EmbeddingBatch(space=SPACE, embeddings=[[1, 0] for _ in texts])
                if self.calls == 1
                else None
            )

        async def rerank(self, query, documents):
            return None

    model = FlakyModel()
    response = await SearchPipeline(
        MemoryProductIndex(), seed_products=fixture_products(), model_client=model
    ).run(request(), "u", [Preference(attribute="가방", value="black")])
    assert response.status != "failed"
    encoding = next(span for span in response.trace if span.node == "encode_context")
    assert encoding.attributes["embedding_space"]["model_id"] == HASH_SPACE.model_id
    assert any("문맥 전체" in warning for warning in response.warnings)
