# Implementation status

Starting audit and unchanged baseline are in [audit_baseline.md](audit_baseline.md).
This file distinguishes implemented correctness from real-model/product quality.

| Capability | Status | Evidence / remaining work |
|---|---|---|
| Product/Offer schema, identity and source facts | IMPLEMENTED_AND_VERIFIED | Variant IDs preserved; freshest observations merge; price/stock never treated as permanent product vectors |
| Exact product memory/pgvector index | IMPLEMENTED_AND_VERIFIED | Disposable PostgreSQL migration 0001→0005, real vector query, multiple dimensions, content/space invalidation and cache reuse tests |
| Agent-independent structured input and literal input | IMPLEMENTED_AND_VERIFIED | Discriminated v3 OpenAPI, direct-intent parser bypass, shared v2/v3 product core |
| LLM need decomposition | IMPLEMENTED_NOT_VERIFIED | Existing JSON client extended with product needs; no configured LLM; literal fallback is explicitly limited |
| Query-only, concatenation, anchored fusion | IMPLEMENTED_AND_VERIFIED | Same query/different profiles change actual PostgreSQL candidate IDs; scope, weak-signal, conflict and opt-out tests |
| Lexical/semantic/functional/contextual channels | IMPLEMENTED_AND_VERIFIED | Exact fixture execution, per-channel report and ablations; actual BGE semantic quality remains unverified |
| Visual channel and latent product taste | PARTIAL | Versioned vector ingestion/reference products, visual-only union and negative scoring correctness; no actual image encoder run or upload UI |
| Canonical hard constraints/Offer checking | IMPLEMENTED_AND_VERIFIED | AND/OR/NOT, unknown facts, budgets, price/currency/size, inferred facts, deadline fallback |
| RRF/weighted score fusion/cross-encoder selection | IMPLEMENTED_AND_VERIFIED | Fused order and hard eligibility determine bounded reranker input; actual reranker unavailable |
| Owned feedback/preferences and persistence | IMPLEMENTED_AND_VERIFIED | Idempotent DB transaction, actual product likes/dislikes/saves used in retrieval, session and user isolation; pairwise recorded only |
| Product UI and lifecycle | IMPLEMENTED_AND_VERIFIED | Cards/offers/timestamps, structured edits, opt-out, feedback deduplication, preference edits, cancellation, terminal polling, Vitest/Chromium |
| AutoRAG execution and shared config depth | IMPLEMENTED_AND_VERIFIED | Official Legacy Evaluator trials at K=3/5/10, real result files and runtime config conversion |
| Full personalized AutoRAG architecture optimization | PARTIAL | Context sidecar is not consumed by stock BM25; custom comparisons use POSE harness; only shared candidate depth transfers |
| Existing real corpus import | IMPLEMENTED_NOT_VERIFIED | Explicit legacy/feed importer; import of the user's actual production fashion DB intentionally not run |
| Live Shopping provider | BLOCKED | Credentials, feed/API permission/storage contract and real provider response unavailable; Organic adapter is not represented as product support |
| BGE/image/reranker inference | BLOCKED | Actual model route smoke returns 503 (missing optional dependencies); no verified weights |
| Learned tower/implicit training/adaptive ReAct | NOT_IMPLEMENTED | No labeled user training data or experiments justifying these modules; no fake neural scaffold |

## Changes and verification

The sole online workflow is product retrieval. Generic document orchestration moved
into evaluation for historical regression; all prior assertions remain. Existing
fashion/feed/product data paths are retained because they are still called. No old
migration, user data or production DB was changed. PostgreSQL testing used a newly
created local `pose_test` database. Existing test isolation was repaired with explicit
SQLAlchemy schema translation after repeated runs exposed a public-schema collision.

The initial baseline had 55 backend tests passing and one DB skip. New regressions
cover direct structured input, intent-vector DB retrieval, fused reranker order,
visual-only candidates, negative-only penalties, offers, scope/opt-out, cache reuse,
full embedding-space compatibility, deadline/cancellation and actual product API flow.
Final local verification:

| Command / check | Observed result |
|---|---|
| `POSE_TEST_DATABASE_URL=postgresql://pose_test@127.0.0.1:55438/pose_test just check` | Ruff, mypy (69 files), TypeScript; 76 unit/API tests + 8 integration tests; 5 Vitest tests; 4 Chromium E2E tests passed, zero skips |
| `just eval` | 30 synthetic cases; B8 candidate recall 1.000, personalized NDCG@5 .93958, violation rate 0; held-out literal-input recall .55556 |
| `just smoke` | Fixture search completed with two verified products; backend/model health endpoints reachable in process |
| `cd project/frontend && npm run build` | Production Vite build passed |
| `just eval-autorag` | Official BM25 K=3/5/10 trial exited 0; K=3 selected; candidate-depth runtime config generated and its consumption tested |
| Alembic offline SQL review and upgrade 0001→0005 | Applied to a new disposable PostgreSQL 18 + pgvector database; `alembic current` confirms 0005 head |
| Actual in-process model `/embed`, `/rerank` requests | Both returned 503 / ModuleNotFoundError; recorded as unavailable, not successful inference |
| `git diff --check` | Passed |

Backend checks ran in the existing Python 3.15 environment; AutoRAG used an isolated
Python 3.12 environment. CI was updated for Python 3.12/PostgreSQL 16, but remote CI
has not been executed. The browser tests use intercepted API fixtures; actual FastAPI
ownership/persistence and PostgreSQL retrieval are covered separately, not by a live
browser-to-database scenario. Model health is not evidence of successful inference.
Final checks have no failures. Non-fatal upstream deprecation warnings remain, and
AutoRAG emitted its documented torch-missing atexit warning after successful trials.

Final regressions also verify that stale product/offer imports and delayed stale
vector writes cannot replace newer data. Preference scope filtering occurs before
the bounded selection, and missing vectors are encoded in batches of at most 32.

## Deliberate remaining limits

- Twelve synthetic products and synthetic labels cannot validate production relevance,
  personalization, multilingual encoding, image transfer or latency/cost.
- Real corpus coverage/freshness and licensed external discovery are outstanding.
- No schema-authenticated remote image fetch or image inference has been added.
- LLM product extraction/semantic evidence judgments are not verified; inferred product
  facts cannot satisfy hard constraints. Actual abstract-query quality is limited.
- Generic document helpers remain for offline regression; active legacy fashion code is
  not deleted merely because it is old. Runtime event replay after restart remains absent.
- Exact vector search needs scale/latency measurement before adding HNSW. Runtime
  product/offer reads are batched; vectors loaded during retrieval are reused in ranking.
- A configuration selected on synthetic development data is diagnostic, not a default
  production quality recommendation. Full AutoRAG/runtime equivalence is not claimed.
