from __future__ import annotations

import re
from typing import Protocol

from project.backend.search_engine.schemas import (
    Criterion,
    CriterionOperator,
    CriterionSource,
    CriterionValueType,
    SearchIntent,
    SearchRequest,
)
from project.backend.search_engine.understanding.intent_parser import (
    StructuredIntentClient,
)


class ProductIntentParser(Protocol):
    async def parse(self, request: SearchRequest) -> tuple[SearchIntent, list[str]]: ...


class LiteralProductIntentParser:
    """Conservative offline parsing; needs stay literal without an available LLM."""

    async def parse(self, request: SearchRequest) -> tuple[SearchIntent, list[str]]:
        criteria = []
        budget = re.search(
            r"([\d,]+(?:\.\d+)?)\s*(만)?\s*원\s*(?:이하|미만|이내)", request.query
        )
        if budget:
            amount = float(budget[1].replace(",", "")) * (10000 if budget[2] else 1)
            criteria.append(
                Criterion(
                    attribute="price",
                    operator=CriterionOperator.LT
                    if "미만" in budget[0]
                    else CriterionOperator.LTE,
                    value=amount,
                    value_type=CriterionValueType.NUMERIC,
                    weight=1,
                    confidence=1,
                    is_hard_constraint=True,
                    source=CriterionSource.EXPLICIT,
                )
            )
            criteria.append(
                Criterion(
                    attribute="currency",
                    operator=CriterionOperator.EQ,
                    value="KRW",
                    weight=1,
                    confidence=1,
                    is_hard_constraint=True,
                    source=CriterionSource.EXPLICIT,
                )
            )
        intent = SearchIntent(
            original_query=request.query,
            objective=request.query,
            target_entity="product",
            criteria=criteria,
            product_search_required=not bool(
                re.search(
                    r"구매\s*없이|사지\s*않|안\s*살|돈을\s*쓰지\s*않|without buying|not shopping",
                    request.query,
                    re.I,
                )
            ),
        )
        return intent, [
            "의도 해석 모델을 사용하지 않아 입력 문장을 그대로 검색합니다. 복합 조건은 구조화된 입력으로 지정할 수 있습니다."
        ]


class LLMProductIntentParser:
    def __init__(self, client: StructuredIntentClient) -> None:
        self.client = client

    async def parse(self, request: SearchRequest) -> tuple[SearchIntent, list[str]]:
        try:
            intent = await self.client.parse_intent(request.query, request.context, [])
            return intent, []
        except Exception as exc:
            intent, warnings = await LiteralProductIntentParser().parse(request)
            return intent, [*warnings, f"의도 해석 실패: {type(exc).__name__}"]
