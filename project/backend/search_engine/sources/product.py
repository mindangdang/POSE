from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from project.backend.search_engine.products.entities import Product


class ProductDiscoveryRequest(BaseModel):
    """Public search terms only. Never send private preferences or user identity."""

    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=30, ge=1, le=100)


class ProductDiscoveryResult(BaseModel):
    products: list[Product] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ProductProvider(Protocol):
    name: str

    async def search(
        self, request: ProductDiscoveryRequest
    ) -> ProductDiscoveryResult: ...
