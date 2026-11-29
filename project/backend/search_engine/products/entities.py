from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from project.backend.search_engine.sources.urls import canonicalize_url


class ProductFact(BaseModel):
    """Only observed attributes can serve as evidence for a hard constraint."""

    model_config = ConfigDict(extra="forbid")
    value: str | float | bool | list[str]
    source: Literal[
        "product_description",
        "merchant_feed",
        "legacy_database",
        "model_inference",
        "fixture",
    ]
    confidence: float = Field(default=1, ge=0, le=1)
    evidence_url: str | None = None


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    offer_id: str = Field(min_length=1, max_length=64)
    product_id: str = Field(min_length=1, max_length=64)
    merchant: str = Field(min_length=1)
    product_url: str
    price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    currency: str = Field(default="KRW", pattern="^[A-Z]{3}$")
    availability: Literal["in_stock", "out_of_stock", "unknown"] = "unknown"
    observed_at: datetime | None = None
    source: str

    @field_validator("product_url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        return canonicalize_url(value)

    @field_validator("observed_at")
    @classmethod
    def aware_time(cls, value: datetime | None) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("Offer observation must include timezone")
        return value


class Product(BaseModel):
    """A variant-specific entity. Prices and stock belong to observed offers."""

    model_config = ConfigDict(extra="forbid")
    product_id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=1000)
    brand: str | None = None
    category: str | None = None
    description: str = Field(default="", max_length=30000)
    image_urls: list[str] = Field(default_factory=list, max_length=8)
    attributes: dict[str, ProductFact] = Field(default_factory=dict)
    functional_attributes: list[ProductFact] = Field(default_factory=list)
    aesthetic_attributes: list[ProductFact] = Field(default_factory=list)
    contextual_attributes: list[ProductFact] = Field(default_factory=list)
    affordances: list[ProductFact] = Field(default_factory=list)
    source_evidence: list[str] = Field(default_factory=list)
    offers: list[Offer] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("updated_at")
    @classmethod
    def aware_updated_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Product update time must include timezone")
        return value

    @field_validator("image_urls", "source_evidence")
    @classmethod
    def validate_urls(cls, values: list[str]) -> list[str]:
        return [canonicalize_url(value) for value in values]

    @model_validator(mode="after")
    def owned_offers(self) -> Product:
        if any(offer.product_id != self.product_id for offer in self.offers):
            raise ValueError("Offer must belong to its product")
        return self

    @property
    def content_hash(self) -> str:
        # Offer price/stock refreshes do not invalidate permanent product vectors.
        data = self.model_dump(mode="json", exclude={"offers", "updated_at"})
        return hashlib.sha256(
            json.dumps(data, sort_keys=True, ensure_ascii=False).encode()
        ).hexdigest()


def merge_products(products: list[Product]) -> list[Product]:
    """Merge only provider-identified identical variants, never title similarity."""
    merged: dict[str, Product] = {}
    for item in products:
        previous = merged.get(item.product_id)
        if previous is None:
            merged[item.product_id] = item.model_copy(deep=True)
            continue
        offers = {offer.offer_id: offer for offer in previous.offers}
        for offer in item.offers:
            old = offers.get(offer.offer_id)
            if old is None or (
                offer.observed_at
                and (old.observed_at is None or offer.observed_at >= old.observed_at)
            ):
                offers[offer.offer_id] = offer
        newest = item if item.updated_at >= previous.updated_at else previous
        merged[item.product_id] = newest.model_copy(
            update={"offers": list(offers.values())}
        )
    return list(merged.values())
