# Product retrieval audit — 2026-11-28

Starting commit: `f667c55`; worktree was clean. Existing migrations: 0001–0004.
Baseline: `.venv/bin/python -m pytest project/backend/tests -q`: 55 passed,
1 PostgreSQL test skipped (no `POSE_TEST_DATABASE_URL`). Old 30-case synthetic
document benchmark: oracle Recall@5 .62963, NDCG@5 .69145; end-to-end
Recall@5 .74074, NDCG@5 .80257; hard violation rate 0. No real encoder or
cross-encoder executed. These are **document fixture** metrics, not product quality.

| Area | Decision | Evidence / action |
|---|---|---|
| JWT, owner checks, session registry, feedback transaction | KEEP | Existing ownership/idempotency tests pass; reuse lifecycle |
| Generic document workflow | REPLACE | Product corpus and offer-aware ranking become the sole online v2/v3 workflow; retain old workflow only as offline regression baseline |
| Intent/criteria contracts | REFACTOR | Add direct structured input and typed product needs; reuse canonical condition evaluator |
| Query encoder | REPLACE | Softmax expands weak memories; new anchored fusion uses absolute relevance mass |
| RRF/ranking | REFACTOR | Existing ranking service truncates insertion order, negative-only penalty clips to zero, OR leaves evaluated twice |
| Document cache | REPLACE online | Product/channel/complete-space/content-hash keyed vector cache and exact pgvector retrieval |
| Product DB, shops, saved posts | KEEP | `product_db` has useful titles/images/768d vectors but lacks vector provenance and offer observation times; import facts conservatively, do not copy unversioned vectors |
| FashionSigLIP server | KEEP | Existing image/text model; generic product suitability unmeasured; activate only versioned compatible channels |
| Crawlers, image generation | Audit references before removal | Legacy fashion endpoints still call them; no blanket deletion of live functionality |
| BGE model server | REFACTOR | Add full space metadata, retain lazy loading and truthful fallback |
| Preference embeddings | REFACTOR | Existing persistence exists but prepare re-embeds every preference; consume compatible cached vectors |
| React generic search | REFACTOR | Reuse transport/lifecycle; product cards and separate preference/feedback responsibilities |
| AutoRAG export | REPLACE | Old YAML/adapter has no verified trial; inspect official Legacy interfaces and use separate environment |
| CI/migrations | KEEP + extend | Additive revision only; disposable DB verification, product regression/evaluation |

Implementation order: product contracts/index/fusion → context retrieval → multimodal
contracts and active channels → offline trials → product UI/feedback → reliability and docs.
Unavailable models, credentials, real labels, or DB services are reported explicitly.
