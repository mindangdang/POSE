from __future__ import annotations

from project.backend.app.manage.settings import get_settings
from project.backend.search_engine.models import ModelServerClient
from project.backend.search_engine.pipeline import EventCallback, SearchPipeline
from project.backend.search_engine.products.config import PipelineConfig
from project.backend.search_engine.products.index import (
    MemoryProductIndex,
    ProductIndex,
)
from project.backend.search_engine.sources.product_fixture import fixture_products
from project.backend.search_engine.understanding.llm import OpenAICompatibleIntentClient
from project.backend.search_engine.understanding.product_intent import (
    LLMProductIntentParser,
)


def product_pipeline(
    index: ProductIndex, event_callback: EventCallback | None = None
) -> SearchPipeline:
    settings = get_settings()
    fixture = settings.search_provider == "fixture"
    if settings.search_provider not in {"fixture", "corpus"}:
        raise ValueError(
            "Product search requires SEARCH_PROVIDER=corpus or explicitly selected fixture; organic web providers are not product providers"
        )
    return SearchPipeline(
        index,
        config=PipelineConfig.load(settings.product_pipeline_config),
        model_client=None if fixture else ModelServerClient(),
        parser=LLMProductIntentParser(OpenAICompatibleIntentClient())
        if settings.llm_base_url and not fixture
        else None,
        seed_products=fixture_products() if fixture else [],
        event_callback=event_callback,
    )


def product_index(session_factory, memory_index: MemoryProductIndex) -> ProductIndex:
    if get_settings().search_provider == "fixture":
        return memory_index
    if session_factory is None:
        raise RuntimeError(
            "Product corpus mode requires a configured PostgreSQL database"
        )
    from project.backend.app.repositories.product_index import PostgresProductIndex

    return PostgresProductIndex(session_factory)
