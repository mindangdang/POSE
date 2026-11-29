from __future__ import annotations

import json
from pathlib import Path

from project.backend.search_engine.schemas import Criterion, SearchIntent

DATASET_VERSION = "pose-products-synthetic-v1"
DATASET_PATH = Path(__file__).parent / "datasets" / "pose_products_fixture.jsonl"


def criterion(attribute: str, value: float | str, operator: str = "eq") -> Criterion:
    return Criterion.model_validate(
        dict(
            id=f"{attribute}-{value}-{operator}",
            attribute=attribute,
            value=value,
            operator=operator,
            weight=1,
            confidence=1,
            is_hard_constraint=True,
            source="explicit",
        )
    )


def cases() -> list[dict]:
    scenarios: list[
        tuple[str, str, str, list[str], dict, dict[str, int], list[dict]]
    ] = [
        (
            "bag-taste-a",
            "bag-taste",
            "development",
            ["내 스타일에 맞는 가방", "가방 추천", "bag"],
            {"target_categories": ["가방"]},
            {"bag-black": 3, "bag-color": 0, "bag-leather": 1, "bag-black-large": 2},
            [
                {
                    "attribute": "가방",
                    "value": "monotone minimal black commute 모노톤 미니멀 출퇴근",
                    "domain": "가방",
                    "scope": "domain",
                    "weight": 1,
                }
            ],
        ),
        (
            "bag-taste-b",
            "bag-taste",
            "development",
            ["내 스타일에 맞는 가방", "가방 추천", "bag"],
            {"target_categories": ["가방"]},
            {"bag-black": 0, "bag-color": 3, "bag-leather": 0, "bag-black-large": 1},
            [
                {
                    "attribute": "가방",
                    "value": "colorful travel 컬러풀 독특한 여행",
                    "domain": "가방",
                    "scope": "domain",
                    "weight": 1,
                }
            ],
        ),
        (
            "bag-budget",
            "bag-budget",
            "train",
            ["5만원 이하 가방", "가방 예산 50000원", "bag under budget"],
            {
                "target_categories": ["가방"],
                "criteria": [
                    criterion("price", 50000, "lte"),
                    criterion("currency", "KRW"),
                ],
            },
            {"bag-black": 3, "bag-color": 3},
            [],
        ),
        (
            "room",
            "room",
            "test",
            [
                "방을 차분하게 만들고 싶어",
                "집중이 잘 되는 환경",
                "시각적으로 정돈된 방",
            ],
            {
                "need_hypotheses": [{"value": "시각적 복잡성 감소"}],
                "functional_intents": [{"value": "책상 정리 조명 환경 개선"}],
                "contextual_intents": [{"value": "차분한 방 공부 집중 환경"}],
            },
            {"organizer": 3, "stand-small": 3, "lamp-warm": 2},
            [],
        ),
        (
            "monitor",
            "monitor",
            "development",
            ["작은 모니터 받침대", "monitor stand", "책상 받침대"],
            {
                "target_categories": ["정리용품"],
                "criteria": [criterion("width_cm", 50, "lte")],
                "functional_intents": [{"value": "키보드 수납 공간 확보"}],
            },
            {"stand-small": 3},
            [],
        ),
        (
            "absent",
            "absent",
            "test",
            ["반물질 우주선", "양자 중력 엔진", "unobtainium teleportation device"],
            {},
            {},
            [],
        ),
        (
            "kettle",
            "kettle",
            "train",
            ["물 끓이는 주전자", "electric kettle", "전기 주전자"],
            {"target_categories": ["주전자"]},
            {"kettle": 3},
            [],
        ),
        (
            "no-shopping",
            "no-shopping",
            "test",
            [
                "돈을 쓰지 않고 쉬고 싶어",
                "구매 없이 기분 전환",
                "오늘은 그냥 산책하고 싶어",
            ],
            {"product_search_required": False},
            {},
            [],
        ),
        (
            "negative",
            "negative",
            "train",
            ["가방", "출퇴근 가방", "commute bag"],
            {"target_categories": ["가방"]},
            {"bag-black": 3, "bag-color": 1, "bag-leather": 0},
            [
                {
                    "attribute": "가방",
                    "value": "leather 가죽",
                    "polarity": "negative",
                    "domain": "가방",
                    "scope": "domain",
                    "weight": 1,
                }
            ],
        ),
        (
            "chair",
            "chair",
            "test",
            ["책상 의자", "높이 조절 의자", "adjustable chair"],
            {"target_categories": ["의자"]},
            {"chair": 3},
            [],
        ),
    ]
    result = []
    for name, group, split, queries, fields, labels, preferences in scenarios:
        for i, query in enumerate(queries):
            intent = SearchIntent(original_query=query, objective=query, **fields)
            result.append(
                {
                    "query_id": f"{name}-{i}",
                    "query_group": group,
                    "split": split,
                    "query": query,
                    "intent": intent.model_dump(mode="json"),
                    "preferences": preferences,
                    "relevance_labels": labels,
                    "label_source": "synthetic_fixture_not_human_reviewed",
                    "dataset_version": DATASET_VERSION,
                }
            )
    return result


def main() -> None:
    DATASET_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATASET_PATH.write_text(
        "".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases())
    )
    print(f"{len(cases())} synthetic product cases: {DATASET_PATH}")


if __name__ == "__main__":
    main()
