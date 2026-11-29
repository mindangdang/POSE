"""Add variant-specific products, observed offers and space-keyed exact vectors.

Revision ID: 0005_product_retrieval
Revises: 0004_session_preferences
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from pgvector.sqlalchemy import Vector

revision = "0005_product_retrieval"
down_revision = "0004_session_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "search_products",
        sa.Column("product_id", sa.String(64), primary_key=True),
        sa.Column("category", sa.String(255)),
        sa.Column("search_text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("payload", JSONB(), nullable=False),
    )
    op.create_index("ix_search_products_category", "search_products", ["category"])
    op.create_table(
        "product_offers",
        sa.Column("offer_id", sa.String(64), primary_key=True),
        sa.Column(
            "product_id",
            sa.String(64),
            sa.ForeignKey("search_products.product_id"),
            nullable=False,
        ),
        sa.Column("payload", JSONB(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_product_offers_product_id", "product_offers", ["product_id"])
    op.create_table(
        "product_vectors",
        sa.Column(
            "product_id",
            sa.String(64),
            sa.ForeignKey("search_products.product_id"),
            primary_key=True,
        ),
        sa.Column("channel", sa.String(20), primary_key=True),
        sa.Column("space_key", sa.String(64), primary_key=True),
        sa.Column("space", JSONB(), nullable=False),
        sa.Column("dimension", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column(
            "indexed_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "vector_dims(embedding) = dimension", name="ck_product_vector_dimension"
        ),
    )
    op.add_column("user_preferences", sa.Column("embedding_payload", JSONB()))
    op.add_column("user_preferences", sa.Column("product_id", sa.String(64)))
    op.add_column(
        "user_preferences",
        sa.Column("modality", sa.String(16), nullable=False, server_default="text"),
    )


def downgrade() -> None:
    op.drop_column("user_preferences", "modality")
    op.drop_column("user_preferences", "product_id")
    op.drop_column("user_preferences", "embedding_payload")
    op.drop_table("product_vectors")
    op.drop_table("product_offers")
    op.drop_table("search_products")
