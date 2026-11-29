from __future__ import annotations

import asyncio
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from project.backend.app.api.dependencies import get_current_user
from project.backend.app.search.routes import router, v3_router


@pytest.mark.integration
async def test_v3_structured_search_feedback_preferences_ownership_and_config(
    monkeypatch,
) -> None:
    import project.backend.app.search.composition as composition

    monkeypatch.setattr(
        composition,
        "get_settings",
        lambda: SimpleNamespace(
            search_provider="fixture", llm_base_url=None, product_pipeline_config=None
        ),
    )
    app = FastAPI()
    app.include_router(router, prefix="/api/v2")
    app.include_router(v3_router, prefix="/api/v3")
    owner = {"sub": "7"}
    app.dependency_overrides[get_current_user] = lambda: owner
    schema = app.openapi()["paths"]["/api/v3/search"]["post"]["requestBody"]["content"][
        "application/json"
    ]["schema"]
    assert schema["discriminator"]["propertyName"] == "input_type"
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        payload = {
            "input_type": "structured_intent",
            "intent": {
                "original_query": "가방",
                "objective": "가방",
                "target_categories": ["가방"],
            },
            "session_id": "browser-test",
            "limit": 3,
        }

        async def search(body):
            created = await client.post("/api/v3/search", json=body)
            assert created.status_code == 202, created.text
            sid = created.json()["search_id"]
            task = app.state.pose_search_registry.sessions[sid].task
            await asyncio.wait_for(task, timeout=5)
            result = await client.get("/api/v3/search/" + sid)
            assert result.status_code == 200
            return result.json()

        result = await search(payload)
        assert result["verified_results"]
        first = result["verified_results"][0]
        assert first["document"]["product"]["offers"]
        pid = first["document"]["product"]["product_id"]
        assert (await client.get("/api/v3/products/" + pid)).status_code == 200
        feedback = {
            "search_id": result["search_id"],
            "document_id": pid,
            "feedback_type": "RESULT_DISLIKE",
            "feedback_scope": "related_searches",
            "idempotency_key": "product-dislike-once",
            "original_rank": 999,
        }
        saved = await client.post("/api/v3/feedback", json=feedback)
        assert saved.json()["updated_preferences"] == 1
        duplicate = await client.post("/api/v3/feedback", json=feedback)
        assert duplicate.json()["status"] == "duplicate"
        prefs = (await client.get("/api/v3/preferences")).json()
        assert (
            len(prefs) == 1
            and prefs[0]["product_id"] == pid
            and prefs[0]["polarity"] == "negative"
        )
        after = await search(payload)
        assert prefs[0]["id"] in after["preferences_used"]
        optout = await search({**payload, "personalization_enabled": False})
        assert optout["preferences_used"] == []
        unknown = await client.post(
            "/api/v3/feedback",
            json={**feedback, "idempotency_key": "bad", "document_id": "unexposed"},
        )
        assert unknown.status_code == 400
        owner["sub"] = "8"
        assert (
            await client.get("/api/v3/search/" + result["search_id"])
        ).status_code == 404
        assert (await client.get("/api/v3/preferences")).json() == []
        assert (
            await client.delete("/api/v3/preferences/" + prefs[0]["id"])
        ).status_code == 404
        owner["sub"] = "7"
        assert (
            await client.delete("/api/v3/preferences/" + prefs[0]["id"])
        ).status_code == 204
        assert (
            await client.post(
                "/api/v3/search", json={"input_type": "structured_intent"}
            )
        ).status_code == 422


@pytest.mark.parametrize("config_name", ["product_selected.json", "product_autorag_runtime.json"])
async def test_runtime_loads_evaluated_configuration(monkeypatch, config_name) -> None:
    from pathlib import Path
    import project.backend.app.search.composition as composition
    from project.backend.search_engine.products.index import MemoryProductIndex

    config_path = Path("project/backend/search_engine/evaluation/configs") / config_name
    monkeypatch.setattr(
        composition,
        "get_settings",
        lambda: SimpleNamespace(
            search_provider="fixture",
            llm_base_url=None,
            product_pipeline_config=str(config_path),
        ),
    )
    class RecordingIndex(MemoryProductIndex):
        limits = []
        async def search(self, channel, query, limit, categories):
            self.limits.append(limit)
            return await super().search(channel, query, limit, categories)
    index = RecordingIndex()
    pipeline = composition.product_pipeline(index)
    assert pipeline.config.evaluation_dataset == "pose-products-synthetic-v1"
    assert pipeline.config.selection_split == "development"
    assert (
        pipeline.config.context_strategy
        == __import__("json").loads(config_path.read_text())["context_strategy"]
    )

    from project.backend.search_engine.schemas import SearchRequest
    await pipeline.run(SearchRequest(query="가방"), "test")
    assert index.limits and set(index.limits) == {pipeline.config.channel_top_k}
