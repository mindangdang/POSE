# Context and preference memory

POSE uses pretrained or explicit hashing representations and deterministic fusion.
There is no randomly initialized or supposedly trained neural tower.

Query-only is an unpersonalized baseline. Concatenation uses bounded current intent,
context and positive related preferences. Fusion starts from a normalized 0.65 original
query + 0.35 structured-intent anchor. Preference mass is at most 0.3 by default and
uses absolute relevance × importance × confidence × recency. Weak signals are not
softmax-renormalized to full strength. Negative vectors are not subtracted as a proxy
for logical negation; ranking carries an independent negative penalty even for
negative-only profiles and when optional positive utility is disabled.

Session IDs must match, domain preferences require a matching requested category/task,
and explicit conflicting criteria override memory. The selection limit is eight
related text preferences. Image taste is used only in related categories or the
current session, or through explicit reference-product IDs. Cross-category image taste
transfer is unvalidated. Missing/changed model spaces cannot be compared.

Compatible stored preference/product embeddings are consumed before new inference.
Preference edits invalidate embeddings, product content changes invalidate product
vectors, and model/preprocessing changes require a new space key. JSON payload storage
allows 256d hashing, 768d images and 1024d text **without comparing them**.

Likes, dislikes and saves create explicit scoped product taste (with the stored image
vector when available, otherwise product text vector). The same owner/product/scope ID
is updated instead of accumulating duplicate preferences. Session signals persist to
PostgreSQL when configured and remain isolated by owner/browser session. Related-search
signals use the product category as their domain. Clicks/dismissals/pairwise choices are
recorded but are not automatically used as training labels. No-click is never negative.
Users can edit values, polarity and weight or delete long-term preferences.

Personalization opt-out ignores stored signals at both retrieval and ranking. Explicit
preferences in the current structured request remain part of the request. Raw user
profiles are not sent to external discovery. Durable event replay and implicit model
training remain outside the implemented path.
