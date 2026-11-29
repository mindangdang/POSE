from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Awaitable, Callable
from uuid import uuid4

from project.backend.search_engine.models import SearchModelClient
from project.backend.search_engine.personalization.context_encoder import (
    ContextQueryRepresentation,
    encode_context,
    intent_text,
)
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.encoding import TextEncoder, index_products
from project.backend.search_engine.products.entities import Product
from project.backend.search_engine.products.index import ProductIndex
from project.backend.search_engine.products.representation import product_text
from project.backend.search_engine.ranking.products import rank_products, select_offer
from project.backend.search_engine.retrieval.products import (
    RetrievalResult,
    retrieve_products,
)
from project.backend.search_engine.schemas import (
    Preference,
    SearchIntent,
    SearchRequest,
    SearchResponse,
    SearchTraceSpan,
)
from project.backend.search_engine.sources.product import (
    ProductDiscoveryRequest,
    ProductProvider,
)
from project.backend.search_engine.understanding.product_intent import (
    LiteralProductIntentParser,
    ProductIntentParser,
)

EventCallback = Callable[[dict[str, object]], Awaitable[None]]


class SearchPipeline:
    """One bounded product workflow for natural language and agent-provided intent.

    HTTP, ORM sessions, runtime settings and provider construction belong to the
    application composition root. The same core runs against exact memory/SQL indexes.
    """

    def __init__(
        self,
        index: ProductIndex,
        *,
        config: PipelineConfig | None = None,
        model_client: SearchModelClient | None = None,
        parser: ProductIntentParser | None = None,
        provider: ProductProvider | None = None,
        seed_products: list[Product] | None = None,
        event_callback: EventCallback | None = None,
    ) -> None:
        self.index = index
        self.config = config or PipelineConfig()
        self.models = model_client
        self.parser = parser or LiteralProductIntentParser()
        self.provider = provider
        self.seed_products = seed_products or []
        self.event_callback = event_callback

    async def run(
        self,
        request: SearchRequest,
        user_id: str | int,
        preferences: list[Preference] | None = None,
        search_id: str | None = None,
    ) -> SearchResponse:
        response = SearchResponse(
            search_id=search_id or str(uuid4()),
            status="running",
            pipeline_version=self.config.version,
        )
        encoder = TextEncoder(self.models)
        prior_model_calls = 0
        representation: ContextQueryRepresentation | None = None
        retrieval: RetrievalResult | None = None
        started = time.perf_counter()

        def span(
            stage: str, since: float, status: str = "ok", **attributes: object
        ) -> None:
            response.trace.append(
                SearchTraceSpan(
                    node=stage,
                    status=status,
                    latency_ms=(time.perf_counter() - since) * 1000,
                    attributes=attributes,
                )
            )

        async def emit(event: str, **payload: object) -> None:
            if self.event_callback:
                await self.event_callback(
                    {"search_id": response.search_id, "type": event, **payload}
                )

        async def execute() -> None:
            nonlocal representation, retrieval, encoder, prior_model_calls
            stage = time.perf_counter()
            if request.input_type == "structured_intent":
                assert request.intent is not None
                intent = SearchIntent.model_validate(request.intent.model_dump())
            else:
                intent, warnings = await self.parser.parse(request)
                response.warnings.extend(warnings)
            updates: dict[str, object] = {}
            if request.context.criteria_overrides is not None:
                updates["criteria"] = request.context.criteria_overrides
                updates["condition"] = (
                    None  # Explicit edit replaces the old expression.
                )
            if request.context.exclusion_overrides is not None:
                updates["exclusions"] = request.context.exclusion_overrides
            intent = intent.model_copy(update=updates)
            response.intent = intent
            span("validate_or_parse_intent", stage, input_type=request.input_type)
            await emit("INTENT_PARSED", intent=intent.model_dump(mode="json"))
            if intent.clarification_required:
                response.status = "clarification_required"
                return
            if not intent.product_search_required:
                response.status = "completed"
                response.warnings.append(
                    "이 요청은 상품 구매가 필요한 요청으로 판단되지 않았습니다."
                )
                return
            stage = time.perf_counter()
            scoped = (
                [p for p in (preferences or []) if p.user_id in {None, str(user_id)}]
                if request.personalization_enabled
                else []
            )
            try:
                representation = await encode_context(
                    request, intent, scoped, encoder, self.index, self.config
                )
            except (RuntimeError, ValueError):
                prior_model_calls += encoder.calls
                encoder = TextEncoder(None)
                representation = await encode_context(
                    request, intent, scoped, encoder, self.index, self.config
                )
                response.warnings.append(
                    "임베딩 채널 오류로 문맥 전체를 동일한 해싱 공간에서 다시 계산했습니다."
                )
            response.preferences_used = [
                p.id for p in representation.selected_preferences
            ]
            response.warnings.extend(representation.warnings)
            if encoder.fallback:
                response.warnings.append(
                    "텍스트 임베딩 모델을 사용하지 못해 결정적 해싱 검색을 사용합니다."
                )
            span(
                "encode_context",
                stage,
                "fallback" if encoder.fallback else "ok",
                embedding_space=encoder.space.model_dump() if encoder.space else None,
                strategy=self.config.context_strategy,
                preference_count=len(response.preferences_used),
            )
            stage = time.perf_counter()
            if self.seed_products:
                try:
                    count = await index_products(
                        self.index, encoder, self.seed_products
                    )
                except (RuntimeError, ValueError):
                    count = 0
                    representation.vectors = {
                        key: value
                        for key, value in representation.vectors.items()
                        if key == "visual"
                    }
                    response.warnings.append(
                        "상품 임베딩을 생성하지 못해 텍스트 벡터 채널을 비활성화했습니다."
                    )
                response.warnings.append(
                    "합성 상품 fixture입니다. 실제 판매 상품·가격·재고가 아닙니다."
                )
                span("index_products", stage, generated_vectors=count)
            stage = time.perf_counter()
            retrieval = await retrieve_products(
                self.index, intent, representation, self.config
            )
            # Discovery uses the public original query only, never a serialized profile.
            if (
                self.provider
                and len(retrieval.products) < request.limit
                and self.config.max_external_calls
            ):
                response.tool_calls += 1
                try:
                    discovered = await self.provider.search(
                        ProductDiscoveryRequest(
                            query=request.query,
                            limit=min(100, self.config.channel_top_k),
                        )
                    )
                    response.warnings.extend(discovered.warnings)
                    await index_products(self.index, encoder, discovered.products)
                    retrieval = await retrieve_products(
                        self.index,
                        intent,
                        representation,
                        self.config,
                        discovered.products,
                    )
                except Exception as exc:
                    response.errors.append(
                        f"상품 공급원 검색 실패: {type(exc).__name__}"
                    )
            response.candidate_ids = [p.product_id for p in retrieval.products]
            response.channel_candidates = {
                key: [hit.product.product_id for hit in hits]
                for key, hits in retrieval.channel_hits.items()
            }
            span(
                "retrieve_products",
                stage,
                candidate_count=len(retrieval.products),
                channel_counts={
                    key: len(hits) for key, hits in retrieval.channel_hits.items()
                },
            )
            await emit("CANDIDATES_FOUND", count=len(retrieval.products))
            # Filter hard violations before spending the bounded cross-encoder budget.
            eligible = [
                p
                for p in retrieval.products
                if not select_offer(p, intent, self.config)[1]
            ]
            selected = eligible[: self.config.reranker_top_k]
            scores: dict[str, float] | None = None
            stage = time.perf_counter()
            if self.models and selected:
                try:
                    reranked = await self.models.rerank(
                        intent_text(intent)[:4000],
                        [
                            {"id": p.product_id, "text": product_text(p)[:12000]}
                            for p in selected
                        ],
                    )
                except (RuntimeError, ValueError):
                    reranked = None
                if reranked:
                    scores, model_id = reranked
                    span(
                        "cross_encoder",
                        stage,
                        model_id=model_id,
                        candidate_count=len(selected),
                    )
            if scores is None and selected:
                response.warnings.append(
                    "재정렬 모델을 사용하지 못해 채널 융합과 결정적 효용 점수로 정렬합니다."
                )
                span("cross_encoder", stage, "fallback", candidate_count=len(selected))
            stage = time.perf_counter()
            verified, unverified, excluded = await rank_products(
                retrieval,
                intent,
                representation,
                self.index,
                self.config,
                request.limit,
                scores,
            )
            response.verified_results, response.unverified_results = (
                verified,
                unverified,
            )
            response.excluded_result_count = excluded
            span(
                "rerank_and_verify",
                stage,
                verified_count=len(verified),
                unverified_count=len(unverified),
                excluded_count=excluded,
            )
            response.status = (
                "partial"
                if response.errors or len(verified) < request.limit
                else "completed"
            )
            if not verified:
                response.warnings.append(
                    "조건을 확인한 적합한 상품이 부족합니다. 확인되지 않은 결과는 별도로 표시합니다."
                )
            span(
                "evaluate_coverage",
                time.perf_counter(),
                selected_action="FINISH",
                reason_code="ADEQUATE"
                if len(verified) >= request.limit
                else "INSUFFICIENT_VERIFIED_PRODUCTS",
                remaining_external_calls=max(
                    0, self.config.max_external_calls - response.tool_calls
                ),
            )

        try:
            await asyncio.wait_for(execute(), timeout=self.config.deadline_seconds)
        except TimeoutError:
            response.status = "partial"
            response.errors.append("검색 제한 시간을 초과했습니다.")
            # The exact same hard-condition evaluator runs in deadline fallback.
            if retrieval and representation and response.intent:
                try:
                    verified, unverified, excluded = await asyncio.wait_for(
                        rank_products(
                            retrieval,
                            response.intent,
                            representation,
                            self.index,
                            self.config,
                            request.limit,
                        ),
                        timeout=0.5,
                    )
                    response.verified_results, response.unverified_results = (
                        verified,
                        unverified,
                    )
                    response.excluded_result_count = excluded
                except TimeoutError:
                    pass
            span("deadline", started, "timeout")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            response.status = "failed"
            response.errors.append(f"상품 검색 실패: {type(exc).__name__}")
            span("execution", started, "error", error_code=type(exc).__name__)
        response.completed_at = datetime.now(timezone.utc)
        span(
            "total",
            started,
            response.status,
            model_inference_count=prior_model_calls + encoder.calls,
            pipeline_version=self.config.version,
        )
        return response
