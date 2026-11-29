# POSE — Intent-Grounded Product Retrieval

POSE turns user or agent intent into personalized **product candidates**, with observed
merchant Offers, explicit constraints and evidence. It is retrieval infrastructure,
not a new conversational shopping agent.

The online path is React → authenticated FastAPI `/api/v3` (v2 compatibility alias) →
context encoder → exact product index → channel fusion → offer-aware verification and
ranking. Structured intent bypasses LLM parsing. Query-only, concatenation and anchored
fusion are measurable strategies; none is presented as a trained two-tower model.

Product/Offer persistence, full embedding-space compatibility, actual context-vector
pgvector retrieval, negative preference penalties, feedback and product cards are
implemented and tested. Actual BGE/image/LLM/provider execution remains unavailable in
the verified environment. Twelve synthetic products are clearly labeled fixtures.
An actual AutoRAG Legacy BM25 trial ran; full personalized AutoRAG optimization remains
partial. See [implementation status](docs/implementation_plan.md).

## Run

```bash
just setup
cp project/backend/.env.example project/backend/.env # preserve an existing .env
just dev
just smoke
just check
just eval
```

Use `SEARCH_PROVIDER=fixture` explicitly for offline synthetic operation. Use `corpus`
with a configured database and imported permitted product data for actual corpus search.
There is no silent provider-to-fixture failover. Authentication remains required.

```bash
ALEMBIC_DATABASE_URL=postgresql://user@localhost/pose_test just migrate
POSE_TEST_DATABASE_URL=postgresql://user@localhost/pose_test just check
just setup-autorag
just eval-autorag
```

Migrations use **only ALEMBIC_DATABASE_URL**. Revision 0005 is additive and preserves
legacy products, offers' historical uncertainty, users, feeds and migration history.
Fashion search/feed and their 768d model remain accessible through the existing legacy
entry; their vectors are not mixed with generic BGE or hashing vectors.

## Documentation

- [Architecture](docs/architecture.md) and [audit baseline](docs/audit_baseline.md)
- [API examples and pipeline](docs/search_pipeline.md)
- [Preference memory and feedback](docs/personalization.md)
- [Evaluation and real AutoRAG results](docs/evaluation.md)
- [Development, import and migrations](docs/development.md)
- [Implemented and remaining work](docs/implementation_plan.md)
- [Repository instructions](AGENTS.md)
