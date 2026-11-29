# Product evaluation and AutoRAG

## Reproducible runs

- `just eval`: 30 grouped synthetic intent/profile cases, 12 frozen synthetic product
  descriptions, exact memory index, deterministic hashing, no external model/API.
- `just eval-legacy`: the original document fixture benchmark, retained only as a baseline.
- `just setup-autorag` then `just eval-autorag`: separate Python 3.12 environment,
  official Legacy Evaluator, corpus/QA Parquet and a qid-keyed context sidecar.
- `POSE_TEST_DATABASE_URL=... just check`: unit, PostgreSQL, API, Vitest and Chromium tests.

Product JSON/CSV reports are in `project/backend/search_engine/evaluation/results/products`.
Fixture, oracle structured input, end-to-end literal parsing and AutoRAG runs are separate.
Real model smoke is in `model_smoke.json`: actual in-process `/embed` and `/rerank`
requests returned **503 / ModuleNotFoundError**. No actual model inference succeeded;
LLM and external product API credentials were not configured.

## Dataset and metrics

`pose-products-synthetic-v1` has separate query-group train/development/test splits.
Paired bag profiles stay in the same development group. Development chooses the
configuration; held-out test is evaluated after selection. There is no user feedback
history or human judgment dataset. **These are functional fixture metrics, not product
quality evidence.** Unjudged products are treated as irrelevant, which biases ranking
metrics; recall denominators are only the judged relevant products in this corpus.

The all-case B8 regression run measured candidate recall **1.000**, NDCG@5 **0.97409**,
personalized NDCG@5 **0.93958**, zero hard violations, and unknown-constraint rate **0.16667**.
Unknown results are separated from verified results. Recent local p50/p95 is approximately
1.22/2.03 ms for the in-process synthetic workload; the checked-in JSON has exact measured
values. This is not HTTP latency, PostgreSQL production latency or real model latency.

Development selected B4 concatenation for this fixture. Its held-out oracle candidate
recall was **0.94444**; literal-parser end-to-end candidate recall was **0.55556**, exposing
the limits of missing semantic intent parsing. No claim of improved real-user quality
is made, and the older generic-document corpus cannot be compared directly to this corpus.

Executed comparisons: B0 raw lexical, B3 structured dense, B4 concatenation, B5 anchored
fusion, B7 multi-vector, B8 utility. Separate ablations disable stored preferences,
remove affordances, or compare a top-2 channel union with an exhaustive exact corpus
reference. PostgreSQL uses exact vectors plus FTS lexical ranking; fixture lexical is
Unicode BM25. They are not represented as identical lexical engines.

B1/B2 LLM rewrites, B6 actual image-model retrieval, real cross-encoder comparisons,
B10 learned tower, cost and ANN recall are marked unavailable. There is no ANN index.
Synthetic vector tests demonstrate visual candidate inclusion and space compatibility,
not FashionSigLIP suitability for general products. Training remains deferred for lack
of user-specific positive/negative judgments.

## Actual AutoRAG trial

Official source inspected and installed at commit
[`c652f59c8ba3c7cbb677fc16538e84c13a63ff86`](https://github.com/Marker-Inc-Korea/AutoRAG/tree/c652f59c8ba3c7cbb677fc16538e84c13a63ff86/legacy).
The Legacy package at that commit reports version **0.0.1** and Python >=3.10,<3.13.
We used `Evaluator(...).start_trial(...)` and official
`autorag.deploy.base.extract_best_config(...)`; no framework fork or monkeypatch.

The actual nine-case development trial evaluated official Porter-stemmed BM25:

| top_k | retrieval F1 | recall | precision |
|---:|---:|---:|---:|
| 3 (selected) | 0.65556 | 0.88889 | 0.55556 |
| 5 | 0.55159 | 1.00000 | 0.40000 |
| 10 | 0.32556 | 1.00000 | 0.20000 |

`corpus.parquet`, `qa.parquet`, `context.jsonl`, module results, summaries and `best.yaml`
are generated under ignored `evaluation/autorag_runs/`. Portable measured summaries
are checked into `results/products/autorag_report.json`. Retrieval labels are singleton
AND groups so all judged relevant products contribute; they are not one OR bucket.
The context sidecar is **not** consumed by stock BM25. This upstream Legacy module
registry has no verified public qid-aware custom registration path; POSE-specific
context/multimodal comparisons run in the separate harness, as permitted by the design.

`product_autorag_runtime.json` transfers only the selected candidate depth into the
POSE harness-selected configuration. It does not pretend the runtime FTS/BM25,
personalization or fusion is the AutoRAG module. Runtime loading and retrieval limits
are tested. Set `PRODUCT_PIPELINE_CONFIG` explicitly to consume an evaluated config;
the default runtime remains the balanced product configuration. Full AutoRAG-selected
personalized/multimodal architecture optimization remains **PARTIAL**.

The trial exited successfully and wrote real module results. Upstream's API-only
installation emitted an atexit `VllmEmbedding.close` warning because torch is absent;
no local model was used. This warning is not hidden or classified as model success.

Official references: [Evaluator source](https://github.com/Marker-Inc-Korea/AutoRAG/blob/c652f59c8ba3c7cbb677fc16538e84c13a63ff86/legacy/autorag/evaluator.py),
[data format](https://github.com/Marker-Inc-Korea/AutoRAG/blob/c652f59c8ba3c7cbb677fc16538e84c13a63ff86/legacy/docs/source/data_creation/data_format.md).
