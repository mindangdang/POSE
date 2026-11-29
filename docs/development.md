# Development and reproducibility

Use Python 3.10+ (3.12 recommended), Node 22, npm and `just`.

```bash
just setup
cp project/backend/.env.example project/backend/.env # only if no existing .env
cd project/frontend && npx playwright install chromium
```

Select `SEARCH_PROVIDER=fixture` explicitly for synthetic offline operation. Fixture
searches work without a database/LLM/GPU, but authenticated browser use still requires
the existing JWT/login configuration. `test-harness.html` is a frontend fixture test
entry, not a substitute for real authentication or models.

`just backend`, `just frontend`, `just model-server`, `just dev`, `just smoke`,
`just lint`, `just typecheck`, `just test`, `just test-integration`, `just test-e2e`,
`just eval`, `just check` are supported. DB tests skip without `POSE_TEST_DATABASE_URL`;
set it to a **disposable database named pose_test** to run them. Playwright tests mock
transport and verify UI behavior; API and PostgreSQL tests separately execute real core.

```bash
ALEMBIC_DATABASE_URL=postgresql://user@localhost/pose_test just migrate
POSE_TEST_DATABASE_URL=postgresql://user@localhost/pose_test just check
```

Migration 0005 is additive. Never reset a database or implicitly use NEON_DB_URL for
migrations. Review SQL with `alembic -c project/backend/alembic.ini upgrade head --sql`
using the explicit migration URL. Revisions 0001–0004 remain unchanged.

For actual product corpus operation use `SEARCH_PROVIDER=corpus`, the application's
configured PostgreSQL, and the existing model server. Explicit import commands:

```bash
POSE_PRODUCT_DATABASE_URL=postgresql://user@localhost/pose_test \
  .venv/bin/python -m project.backend.app.search.index_products --legacy
POSE_PRODUCT_DATABASE_URL=postgresql://user@localhost/pose_test \
  .venv/bin/python -m project.backend.app.search.index_products --feed /absolute/products.json
```

Use only data you are authorized to store. `--hashing` explicitly creates a diagnostic
hash index when no real encoder exists. A `--vectors /absolute/vectors.json` manifest
can attach trusted precomputed representations. Each entry requires `product_id`,
`channel`, matching `content_hash`, and `vector: {space: ..., values: [...]}`. Unknown
channels/stale content are rejected. Legacy image/title vectors are not copied without
provenance. Legacy prices remain observation-time unknown.

The model server needs the optional Torch/Transformers dependencies from the heavyweight
requirements. Set `GPU_SERVER_URL`; LLM interpretation needs `LLM_BASE_URL` and optional
`LLM_MODEL`/`LLM_API_KEY`. Model failures are visible; they never enable synthetic products.
SerpApi Organic is only in the offline document baseline; there is no enabled live
Shopping adapter. Credential or account permission is not assumed from an API document.

AutoRAG uses `uv` plus its own Python 3.12 environment, not the backend environment:

```bash
just setup-autorag
just eval
just eval-autorag
```

The upstream commit is pinned in `evaluation/requirements-autorag.txt`. To exercise
an evaluated diagnostic configuration, set for example:

```text
PRODUCT_PIPELINE_CONFIG=project/backend/search_engine/evaluation/configs/product_autorag_runtime.json
```

The config is loaded at runtime; absolute paths are also supported. It records dataset
version/development selection. The AutoRAG-derived file transfers shared candidate depth
only. See evaluation.md for exact limitations and the upstream torch atexit warning.
