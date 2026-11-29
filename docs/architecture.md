# POSE product retrieval architecture

POSE retrieves variant-specific **Product entities and observed Offers** for people
and external agents. It is a modular monolith, not a conversational shopping agent.
The only online search core is `search_engine/pipeline.py`. `/api/v3` exposes a
discriminated intent contract; `/api/v2` remains a transport alias for existing clients.
Old generic document orchestration moved to `evaluation/legacy_pipeline.py` for
unchanged regression tests and historical benchmark reproduction. It is not mounted.

```mermaid
flowchart LR
  UI[React product search] --> API[Authenticated v2 / v3]
  Agent[External agent structured intent] --> API
  API --> Core[Bounded product workflow]
  Core --> Context[Anchored context encoder]
  Context --> Index[ProductIndex: exact memory / PostgreSQL]
  Index --> Fuse[Per-channel retrieval and fusion]
  Fuse --> Conditions[Canonical conditions and compatible offers]
  Conditions --> Rank[Bounded cross-encoder and utility]
  Rank --> Results[Verified / unverified product cards]
  Results --> Feedback[Owned idempotent feedback]
  Feedback --> Preferences[Scoped preferences and cached taste vectors]
  Preferences --> Context
```

## Responsibilities and current behavior

- `app/search/composition.py` constructs providers/models/index/configuration. Core
  code accepts protocols, not HTTP requests or ORM sessions. Runtime settings stay here.
- `products/entities.py`: Product, Offer, observed/inferred facts and conservative
  identity merging. Only identical provider IDs merge; titles never merge variants.
- `products/encoding.py`, `representation.py`, `index.py`: user-independent product
  text/functional/contextual vectors, cache invalidation, exact reference index.
- `personalization/context_encoder.py`: query-only, bounded concatenation, anchored
  vector fusion; scoped memory selection; compatible reference-product visual vectors.
- `retrieval/products.py`: independent channel top-K, union, RRF/weighted RRF or explicit
  per-channel normalized scores. Known hard violations are removed before the total
  candidate budget. Selected order actually reaches the cross-encoder.
- `ranking/product_constraints.py`: evaluate each complete offer against the same
  canonical conditions. Never combine one merchant's price with another's stock.
- `ranking/products.py`: acceptance independent of RRF magnitude, explicit negative
  penalty, optional positive utility, verified/unknown separation, abstention.
- `app/runtime/sessions.py`: owner-scoped searches, cancellation, monotonic events,
  terminal transitions, retention, four concurrent pipelines. PostgreSQL restores
  stored results; durable WebSocket replay remains unavailable.
- React `features/product-search`: page composition, product cards, lifecycle hook,
  feedback hook and preference editor. Existing auth/feed/fashion entry remain.

## Persistence and compatibility

Revision **0005_product_retrieval** adds `search_products`, `product_offers`,
`product_vectors` and preference vector payload/product/modality fields. Revisions
0001–0004, legacy `product_db`, shops, saved posts and fashion vectors are retained.
Offer timestamps may be unknown, particularly for imported legacy records. They are
not rewritten as newly observed facts. Offers do not participate in product vector hashes.

Vectors use model ID, version/resolved checkpoint revision, dimension, pooling,
preprocessing version and normalization. PostgreSQL materializes the exact-space,
current-content subset before cosine distance; different dimensions never share ANN
indexes. There is currently no ANN index. The real BGE endpoint includes the resolved
checkpoint commit and tokenizer/truncation policy in its returned space contract.
Legacy 768d vectors without this provenance are not imported.

`SEARCH_PROVIDER=fixture` explicitly selects twelve synthetic entities and hashing.
`SEARCH_PROVIDER=corpus` selects the persisted product index. Organic SerpApi is no
longer a product-runtime source. A live Shopping provider is **not enabled**: credentials,
contract/storage permissions and merchant normalization have not been verified.
The discovery protocol is exercised by the bounded core but is not a claim of live support.

## Security and limits

Identity comes from JWT claims. Searches/preferences/feedback remain owner scoped.
Feedback requires an exposed product; rank is derived from the server result. A
transaction enforces owner/idempotency uniqueness and preference updates. Current
product sources are explicit local imports and the index; new product search does not
fetch arbitrary remote images or HTML. Existing public evidence retrieval still has
SSRF/redirect/DNS/robots/size tests and is confined to the offline document baseline.
Imported images render in the browser with no-referrer; there is no backend image URL fetch.

Fixture checks establish correctness, not a trained two-tower model or real search
quality. Real text/image models, LLM need decomposition, live providers and production
DB data remain unverified. The visual channel consumes **already versioned vectors**;
no image upload control is exposed without a verified inference path.
