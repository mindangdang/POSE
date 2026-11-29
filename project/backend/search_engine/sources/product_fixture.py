from __future__ import annotations

from datetime import datetime, timezone

from project.backend.search_engine.products.entities import Offer, Product, ProductFact


def fixture_products() -> list[Product]:
    """Frozen synthetic product descriptions. Not live merchant inventory or human judgments."""
    rows = [
        (
            "bag-black",
            "미니멀 블랙 출퇴근 가방",
            "가방",
            "monotone minimal black commute bag 모노톤 미니멀 검정 출퇴근 노트북 수납",
            49000,
            "노트북 수납",
            "출퇴근 office commute",
        ),
        (
            "bag-color",
            "컬러풀 여행 가방",
            "가방",
            "colorful travel bag colorful sculptural design 컬러풀 독특한 형태 여행 가방",
            45000,
            "여행 소지품 수납",
            "여행 travel",
        ),
        (
            "bag-leather",
            "브라운 가죽 가방",
            "가방",
            "brown leather bag 가죽 브라운 가방 출퇴근",
            120000,
            "소지품 수납",
            "출퇴근",
        ),
        (
            "lamp-warm",
            "밝기 조절 웜 조명",
            "조명",
            "warm dimmable desk lamp 따뜻한 조명 밝기 조절 책상 차분한 방",
            35000,
            "조명 환경 개선 밝기 조절",
            "차분한 방 공부 집중 환경",
        ),
        (
            "lamp-party",
            "컬러 파티 조명",
            "조명",
            "colorful flashing party lamp 컬러풀 점멸 파티 조명",
            29000,
            "컬러 조명",
            "파티",
        ),
        (
            "stand-small",
            "컴팩트 모니터 받침대",
            "정리용품",
            "compact monitor stand 책상 모니터 받침대 정리 수납",
            25000,
            "키보드 수납 공간 확보 책상 정리 시각적 복잡성 감소",
            "좁은 방 공부 집중 환경",
        ),
        (
            "organizer",
            "책상 수납 정리함",
            "정리용품",
            "desk organizer 책상 수납 정리함 단정한 공간",
            18000,
            "물건 정리 시각적 복잡성 감소 책상 공간 확보",
            "좁은 방 공부 집중 환경",
        ),
        (
            "headphones",
            "노이즈 캔슬링 헤드폰",
            "헤드폰",
            "noise cancelling headphones 헤드폰 소음 감소",
            159000,
            "소음 감소",
            "집중 공부 이동",
        ),
        (
            "chair",
            "높이 조절 책상 의자",
            "의자",
            "adjustable desk chair 책상 의자 높이 조절",
            99000,
            "높이 조절",
            "공부 사무실",
        ),
        (
            "kettle",
            "스테인리스 전기 주전자",
            "주전자",
            "electric kettle 전기 주전자 물 끓이기",
            39000,
            "물 끓이기",
            "주방",
        ),
        (
            "bag-black-large",
            "미니멀 블랙 대형 가방",
            "가방",
            "monotone minimal black large bag 모노톤 미니멀 검정 대형 가방",
            79000,
            "큰 소지품 수납",
            "여행",
        ),
        (
            "stand-large",
            "대형 모니터 받침대",
            "정리용품",
            "large monitor stand 대형 모니터 받침대",
            55000,
            "책상 수납",
            "넓은 사무실",
        ),
    ]
    now = datetime.now(timezone.utc)
    result = []
    for pid, title, category, description, price, function, context in rows:
        url = f"https://products.example/{pid}"

        def fact(value: str | float) -> ProductFact:
            return ProductFact(value=value, source="fixture", evidence_url=url)

        attributes = (
            {"width_cm": fact(40 if pid == "stand-small" else 80)}
            if pid.startswith("stand-")
            else {}
        )
        result.append(
            Product(
                product_id=pid,
                title=title,
                category=category,
                description=description,
                attributes=attributes,
                functional_attributes=[]
                if category == "정리용품"
                else [fact(function)],
                affordances=[fact(function)] if category == "정리용품" else [],
                contextual_attributes=[fact(context)],
                source_evidence=[url],
                updated_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
                offers=[
                    Offer(
                        offer_id=f"offer-{pid}",
                        product_id=pid,
                        merchant="합성 테스트 판매처",
                        product_url=url,
                        price=price,
                        availability="in_stock",
                        observed_at=now,
                        source="synthetic_fixture",
                    )
                ],
            )
        )
    return result
