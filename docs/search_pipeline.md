# Product search pipeline and API

## Inputs

`POST /api/v3/search` requires `input_type`; OpenAPI advertises a discriminated union.
Both forms use the same authenticated lifecycle and product core. `/api/v2/search`
accepts the historical natural-language body as a compatibility alias.

```json
{"input_type":"natural_language","query":"5만원 이하의 미니멀 가방","personalization_enabled":true,"session_id":"browser-1","limit":5}
```

```json
{
  "input_type": "structured_intent",
  "intent": {
    "original_query": "집중이 잘 되는 방을 만들고 싶어",
    "objective": "시각적으로 정돈된 공부 환경",
    "need_hypotheses": [{"value":"시각적 복잡성 감소","source":"external_agent","confidence":0.8}],
    "functional_intents": [{"value":"책상 정리","source":"external_agent"}],
    "soft_preferences": [{"value":"미니멀 디자인"}],
    "negative_preferences": [{"value":"가죽"}],
    "criteria": [{"id":"budget","attribute":"price","operator":"lte","value":50000,"weight":1,"confidence":1,"source":"explicit","is_hard_constraint":true},
                 {"id":"currency","attribute":"currency","operator":"eq","value":"KRW","weight":1,"confidence":1,"source":"explicit","is_hard_constraint":true}],
    "target_categories": [],
    "reference_product_ids": []
  },
  "personalization_enabled": true,
  "context": {"session_id":"browser-1","task_context":"좁은 공부방"}
}
```

The reused canonical contract is `SearchIntent`: hard/soft criteria are distinguished
by `is_hard_constraint`; it does not duplicate them into another constraint schema.
`condition` composes criterion leaves with `and`, `or`, `not`. Leaves sharing IDs with
flat criteria are evaluated only in their expression, preserving OR semantics.
Conditions are bounded to eight levels and 64 nodes. An expression cannot mix hard and soft leaves, and duplicate criterion IDs must have identical definitions. Inferred hard criteria are rejected.
Explicit categories restrict every retrieval channel. `product_search_required=false`
returns an empty completed response. Direct structured intent never invokes the LLM.

With `LLM_BASE_URL`, the existing JSON client proposes typed needs and product intent.
Without it, a conservative literal parser extracts explicit KRW upper budgets and
explicit no-purchase statements. It **does not claim semantic need decomposition**;
it returns a warning and preserves the query. Agents can supply validated needs directly.

## Execution

1. Validate/parse intent and apply explicit edits.
2. Select related preferences; opt-out excludes stored memory. Encode query/context.
3. Reuse product vectors keyed by full space plus content hash. Fixture seeding is
   explicit; persisted corpora are indexed with the offline import command.
4. Independently retrieve lexical, semantic and requested functional/contextual/visual
   channels. Retrieve with the actual context vector in PostgreSQL, before LIMIT.
5. Fuse union candidates by ID; filter known hard violations before total budget.
6. Send only fused, eligible top candidates to the optional cross-encoder.
7. Apply independent negative preference penalties, hard checks and uncertainty.
8. Return insufficient/partial results when coverage is low. No filler products.

Default budgets: 30 candidates/channel, 60 fused candidates, 20 reranker inputs,
30 seconds plus at most 0.5 seconds for deterministic deadline finalization, one
external discovery call if an adapter is explicitly injected. Runtime concurrency is
four searches. Cancellation propagates; deadlines use the same hard-check function.
The workflow is deterministic; there is no autonomous ReAct tool loop or trained agent.
Coverage traces record FINISH and a reason code. The old LangGraph loop is offline only.

Model unavailability is visible. Initial text failure selects hashing for the entire
text representation. A later context failure recomputes all text vectors in hashing;
a product encoding failure disables text-vector channels. No real/hash space mixing.
The database may have no hashing vectors; lexical retrieval still works. There is no
provider-to-fixture failover. Missing visual vectors disable visual retrieval with a warning.

## Results and operations

Results retain the compatibility envelope `verified_results` / `unverified_results`;
each `document.product` contains the Product and compatible Offers. `document_id` equals
product ID and is retained for historical impression/feedback persistence. Price and
availability checks only trust offers observed within 24 hours, with matching currency.
Unknown required facts remain unverified; model-inferred attributes cannot verify them.
Scores are utility values, not calibrated relevance probabilities.

| Method | v3 path | Operation |
|---|---|---|
| POST / GET | `/search`, `/search/{search_id}` | Start / recover owned search |
| POST | `/search/{search_id}/clarify`, `/search/{search_id}/cancel` | New clarified run / cancel |
| POST | `/feedback` | Idempotent exposed-product feedback |
| GET / POST | `/preferences` | List / create owned long-term preferences |
| PATCH / DELETE | `/preferences/{id}` | Edit / delete |
| GET | `/products/{product_id}` | Indexed public product/offer detail |
| GET | `/health` | Service liveness (not model availability) |
| WS | `/ws/{search_id}?token=...` | Owner-checked lifecycle events |

Clarification accepts location/task context/criterion edits; more general clarification
UI is not implemented. Criteria edited in React are sent as structured intent, bypassing
a fresh LLM interpretation. Pairwise events can be stored with `document_id` (preferred)
and `compared_document_id`, both exposed. There is no pairwise UI or learned model.
