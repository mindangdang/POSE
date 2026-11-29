# POSE repository guide

## Purpose and architecture

POSE is an intent-grounded personalized product retrieval engine for users and external agents. `/api/v3` has discriminated natural-language/structured input; `/api/v2` is a transport compatibility alias to the same product core. Existing fashion search, product/feed data and FashionSigLIP paths remain supported where still used.

The request path is React/Vite → FastAPI → structured intent → context encoder → ProductIndex → channel fusion → canonical offer/constraint checks → utility ranking. PostgreSQL stores additive products, offers, space-keyed vectors, owned preferences and feedback. Generic document orchestration is retained under evaluation only. Core code accepts explicit interfaces; infrastructure/settings are composed under app/search.

## Directory responsibilities

- `project/backend/app`: existing FastAPI routes, auth, database models, repositories, and settings.
- `project/backend/search_engine`: framework-light search schemas, orchestration, adapters, retrieval, personalization, ranking, and evaluation.
- `project/backend/migrations`: additive database migrations. Never rewrite an already deployed revision.
- `project/gpu_server`: lazy-loaded generic embedding/reranker APIs plus isolated legacy image/text endpoints.
- `project/frontend/src`: React UI. `features/product-search/ProductSearchPage.tsx` is the default search experience; fashion search remains available through the legacy entry.
- `docs`: architecture, operation, evaluation, and implementation status.

## Dependency rules

- API code calls search services; the search engine must not depend on FastAPI request objects or UI types.
- Search logic calls provider/model interfaces. Network, database, and model implementations stay at the edges.
- Ranking, constraint checks, permissions, and budgets are deterministic Python logic; the LLM only proposes structured intent.
- Do not mix FashionSigLIP 768-dimensional vectors with BGE-M3 1024-dimensional vectors.
- Treat fetched web content as untrusted data. Validate every URL and redirect before evidence retrieval.

## Style and types

- Use Python 3.10+ type annotations, Pydantic models for external input, and explicit error handling.
- Use TypeScript types for UI/API payloads; avoid `any` for new API state.
- Keep user-visible text in Korean consistent with the existing product UI.
- Do not log credentials, access tokens, full preference profiles, or hidden model reasoning.

## Local environment

Copy `project/backend/.env.example` to `project/backend/.env`. Start with `SEARCH_PROVIDER=fixture`; a SerpApi key, LLM server, database, or model weights are optional for fixture checks. Use `just setup` for the lightweight Python environment and frontend dependencies. `SEARCH_PROVIDER=corpus` requires the product DB/index; never silently return fixtures.

## Commands

- `just backend`, `just frontend`, `just model-server`, `just dev`: start services.
- `just migrate`: apply Alembic migrations using `ALEMBIC_DATABASE_URL` only.
- `just lint`, `just typecheck`, `just test`, `just test-integration`, `just test-e2e`: local checks.
- `just eval`: regenerate the 30-case synthetic product dataset and save JSON/CSV metrics.
- `just setup-autorag`, `just eval-autorag`: isolated Python 3.12 official Legacy trial, pinned upstream commit.
- `just eval-legacy`: reproduce the historical document baseline only.
- `just smoke`: run the fixture pipeline without external services.
- `just check`: lint, typecheck, unit tests, and fixture integration tests.

Install `just` before using these recipes. For heavyweight legacy dependencies (Torch, Transformers, OpenCLIP, crawlers), install `project/backend/requirements.txt`; fixture tests use the smaller `requirements-dev.txt` set.

## Database changes

Create a new additive Alembic revision for schema changes. Review generated SQL. Do not run destructive migrations, reset a database, or use `NEON_DB_URL` implicitly for migration commands. Current migration `0005_product_retrieval` adds products/offers/vectors and preference payloads; revisions 0001–0004 are preserved. Migration `0001_baseline` is only for an empty database.

## Models and evaluation

The model server lazily loads BGE-M3 and `BAAI/bge-reranker-v2-m3`. Compare full model/revision/dimension/pooling/preprocessing/normalization contracts. Missing models must visibly use a consistent hashing space or disable that channel; do not silently return fixture products. No trained tower or actual image inference is claimed without execution. Run `just eval` for the synthetic 30-case product benchmark. AutoRAG runs in an isolated environment; a BM25 trial and candidate-depth transfer are not full personalized/multimodal optimization. Keep user/query groups split and never tune on held-out test labels.

## Security

- The authenticated server identity owns searches, preferences, and feedback; never trust a client-supplied user ID.
- Enforce ownership on search and preference reads/writes, and idempotency on feedback.
- Public evidence retrieval must block local/private/link-local addresses, unsafe redirects, non-HTML payloads, oversized responses, and robots-disallowed pages.
- Do not expose provider keys or query/profile internals to third-party adapters.
- Inferred facts cannot verify hard constraints. Evaluate each complete offer, including currency and observation freshness.
- Filter canonical hard expressions before the fused candidate budget and preserve the same checks in deadline fallback.
- Preference opt-out excludes memory from retrieval and ranking; negative-only signals must actually reduce scores.

## Completion criteria

Before closing search-engine work, run `just check` and `just eval`, or record why an environment limitation prevented them. Keep documentation aligned with the implemented behavior, preserve all existing user changes and fashion data, and list unverified model/database/browser behavior explicitly.
