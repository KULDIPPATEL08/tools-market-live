# Scoutboard X — Phase 1: Semantic Opportunity Discovery

This is an **experimental, read-only API**, not a market-validation service.
The legacy `/api/v1/gaps/detect` detector is intentionally unchanged so it can
serve as a research baseline. No migration or paid API key is needed.

## Quick start (CPU, no pretrained model download)

From the repository root, with the project's Python environment activated:

```sh
python -m pip install -r backend/requirements.txt
python -m backend.app.init_db
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Collect genuine records with the existing source connectors or import a CSV/JSON
dataset before running a discovery scan. Demo/seed records alone are not market
evidence. The endpoint is exposed in Swagger at
`http://localhost:8000/api/v1/docs`.

Example JSON request to `POST /api/v1/opportunities/discover`:

```json
{
  "max_records": 500,
  "method": "lsa",
  "similarity_threshold": 0.36,
  "min_cluster_size": 2,
  "top_k": 20
}
```

PowerShell:

```powershell
$body = @{max_records=500; method="lsa"; similarity_threshold=0.36; min_cluster_size=2; top_k=20} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/v1/opportunities/discover -ContentType application/json -Body $body
```

The scan reads the most recently collected records (maximum 1,000), with bounded
text excerpts. It returns an empty opportunity list if there is not enough
support; it does not invent topics or seed sample opportunities.

## Method and score interpretation

1. An explicit English-language heuristic finds possible problem statements in
   titles and description excerpts (content excerpt is the fallback if no
   description is available). This is not a trained problem-intent classifier.
2. Remove duplicate IDs, normalized texts, canonical URLs, and near-identical
   word-shingle reposts. The approximation can still miss rewritten/copied
   posts. Keep the first representative in stable record-ID order.
3. Default backend computes word/bigram TF-IDF and (for at least eight unique
   candidates) deterministic truncated SVD (latent semantic analysis). The
   cosine matrix blends 65% lexical and 35% latent similarity. Small corpora
   use TF-IDF-only similarity; the response names the actual backend.
4. Complete-linkage agglomerative clustering groups records by similarity
   without predefined topics. Small clusters and outliers are not labeled as
   opportunities. Use the cluster medoid's real title as the representative.
5. Rank clusters using a transparent corpus evidence score:
   `100 * (0.45 * support + 0.30 * host_diversity + 0.25 * coherence)`.
   Support is logarithmically saturated at 20 records; host diversity saturates
   at five observed URL hosts; coherence is mean pairwise cosine similarity
   (floored at zero). All three components are returned.
6. Return actual database IDs, source URLs, excerpt text, published and
   collected timestamps, and up to 10 representative excerpts. All supporting
   IDs are returned even if excerpts are truncated. Cluster IDs depend on the
   current membership and are not persistent topic identifiers.

The score is **not a probability**, demand estimate, source trust metric,
independent-user count, or prediction of startup success. Multiple hosts can
syndicate the same original source. All opportunities are unvalidated
hypotheses and require human verification, competitor research, and genuine
customer interviews. Thresholds and score weights are starting heuristics,
not calibrated claims. Because the default TF-IDF/LSA vocabulary is fitted
per scan, similarities and scores are not directly comparable across scans.

## Optional pretrained sentence-transformer backend

This is useful for paraphrases with little lexical overlap. Obtain a
sentence-transformers-compatible model (e.g. all-MiniLM-L6-v2) separately, verify
its model card/license, and install the optional package in a CPU environment:

```powershell
python -m pip install -r backend/requirements-semantic.txt
$env:SCOUTBOARD_EMBEDDING_MODEL_PATH = "C:\\models\\all-MiniLM-L6-v2"
```

Restart the API process and submit `"method": "sentence-transformer"`.
Use only a trusted local model directory; model loading disables remote code
and automatic model downloads. A missing or unusable model returns HTTP 503
when inference is needed, rather than silently switching backends. Real-model
quality and memory should be benchmarked on the target laptop; optional
integration tests use synthetic embeddings and do not claim real-model accuracy.
Use a separately tuned threshold for this backend.

The default path uses a bounded 1,000 × 1,000 similarity matrix, limited
vocabulary and no GPU/LLM. One scan per API process is allowed concurrently
(HTTP 429 otherwise); for expensive runs on a public deployment, add
authentication, global rate limits and a worker queue. This follows Scoutboard's
local/shared research-data model and is not a new multi-tenant security boundary.

## Tests and research next steps

```sh
python -m pytest backend/tests/test_semantic_opportunities.py -v
```

Tests use invented signals and an isolated in-memory DB. They exercise the
CPU vectorizer and LSA, duplicate suppression, source provenance, reproducible
ranking, API validation, empty data and optional model error behavior. The
existing rule-based detector and original tests are preserved.

For the final-year research: build a manually annotated evaluation corpus with
dated problem statements, non-problems and duplicates. Compare the legacy
keyword detector, TF-IDF, LSA and a local pretrained model; report precision,
recall, F1, cluster relevance, ranking precision@K, runtime and peak memory.
Split by time/source to control leakage, tune thresholds on validation data,
and report uncertainty. Later phases can add temporal cluster matching,
competitive coverage, feedback calibration, and a dashboard; they are not
implemented in this phase.
