from __future__ import annotations

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from project.backend.app.db.base import Base


class IndexedProduct(Base):
    __tablename__ = "search_products"
    product_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    category: Mapped[str | None] = mapped_column(String(255), index=True)
    search_text: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict] = mapped_column(JSONB)


class ProductOffer(Base):
    __tablename__ = "product_offers"
    offer_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    product_id: Mapped[str] = mapped_column(
        ForeignKey("search_products.product_id"), index=True
    )
    payload: Mapped[dict] = mapped_column(JSONB)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProductVector(Base):
    __tablename__ = "product_vectors"
    product_id: Mapped[str] = mapped_column(
        ForeignKey("search_products.product_id"), primary_key=True
    )
    channel: Mapped[str] = mapped_column(String(20), primary_key=True)
    space_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    space: Mapped[dict] = mapped_column(JSONB)
    dimension: Mapped[int] = mapped_column(Integer)
    content_hash: Mapped[str] = mapped_column(String(64))
    embedding: Mapped[list[float]] = mapped_column(Vector())
    indexed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
