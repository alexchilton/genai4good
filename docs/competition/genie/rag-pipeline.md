
RAG Pipeline | GENIE.AI
 View page source
 Edit this page
 Create child page
 Create documentation issue
On this page
RAG Pipeline
Sovereign retrieval-augmented generation pipeline — embedding, hybrid retrieval, reranking, generation, and optional translation.
The RAG (Retrieval-Augmented Generation) pipeline turns a user question into a
grounded answer drawn from the indexed knowledge base. Every stage runs on
infrastructure you control: no third-party model API is required.
How a query flows
Query → Backend (BFF) → ChatQnA → Embedding → Retriever (ArangoDB) → Reranker → LLM → [Translation] → Response
Every stage emits OpenTelemetry spans, propagated across service boundaries
with the W3C 
traceparent
 header, so a single query can be traced end to end
in VictoriaTraces and Grafana. See the
Observability section
 for the full
debugging workflow.
Pages in this section
The list is ordered to follow the pipeline end-to-end, from ingest (step 0)
through query and back to the user.
Core flow
Ingestion and chunking
 — 
step 0
 of the
pipeline: chunking strategies, the contextual-retrieval knobs (
per_chunk
vs 
doc_level
), the labelling + embedding stage, what gets stored in
ArangoDB, and per-chunk observability. Pairs with the user-facing
Knowledge base → Ingestion
.
Pipeline architecture
 — the end-to-end flow,
service roles, request lifecycle, and configuration surface.
Retrieval
 — hybrid dense-vector + BM25 retrieval
over ArangoDB, score thresholds, reciprocal-rank fusion, and label filtering.
Reranking
 — reranker strategies, score
calibration, and how the user-facing confidence score is derived.
Generation
 — the LLM system prompt, abstention
behaviour, self-confidence scoring, and translation.
Data labelling strategy
 — how ingested
chunks are labelled against the taxonomy and filtered at retrieve time.
Contextual retrieval
 — the on-by-
default per-chunk context prefix that improves retrieval precision.
Streaming translation
 — translate
the answer in the target language WHILE the English stream is being
delivered (unit-by-unit, with markdown AST preservation), gated by
STREAMING_TRANSLATION_ENABLED
.
Streaming & metadata events
 — the SSE wire
format ChatQnA emits to the backend, including per-token 
data:
 events,
the terminal 
data: [DONE]
, and the metadata envelope (
source_documents
,
retrieval_confidence_score
, 
confidence_score
, 
is_grounded
,
self_confidence
).
Knowledge-base alignment
Multi-turn retrieval
 — opt-in
vector-space blending so follow-up questions retrieve the subject of the
previous turn.
Per-request overrides
 — how to
override 
retriever_parameters
 and 
reranker_parameters
 on a single chat
request without changing global env defaults.
Choosing models
 — model and GPU-profile
selection for embedding, reranking, generation, and translation.
Model capability cache
 —
TTL-cached auto-detection of the model served by a remote vLLM endpoint
so services pick up model swaps without a restart (
MODEL_DETECT_TTL
).
Related
Knowledge base
 — managing the
documents the pipeline retrieves from (ingestion, taxonomy, lifecycle).
Design principles
Grounded by default.
 The LLM is instructed to answer only from retrieved
context and to abstain when the knowledge base does not contain the answer.
CHATQNA_ENFORCE_ABSTENTION=true
 is the default and is the single most
important guardrail for a public-sector knowledge base — see
Generation → Abstention
.
Sovereign and self-hosted.
 Every model (embedding, reranker, LLM,
translation) runs on infrastructure you control via OPEA / vLLM / TEI.
Configurable, not hardcoded.
 Knobs such as retrieval depth, reranker
strategy, and the system prompt are environment variables with safe defaults,
so deployments can tune behaviour without code changes.
Observable.
 Each stage is an instrumented span (
chatqna.orchestrate
root, with chatqna-side children such as 
chatqna.reranker_selection
 emitted
during reranker alignment) plus per-request metrics
(
genie_ai_chat_request_total
, 
genie_ai_chat_rag_latency_seconds
), making latency and
retrieval-quality regressions visible in VictoriaMetrics.
Ingestion and chunking strategies
How GENIE.AI turns an uploaded document into searchable, contextualised, labelled chunks — chunk sizing, Contextual Retrieval strategies, and the decoupled-labelling mode.
Pipeline Architecture
End-to-end request lifecycle of the GENIE.AI RAG pipeline, from query to grounded, translated response.
Retrieval
Hybrid dense-vector + lexical (BM25) retrieval over ArangoDB, optional knowledge-graph traversal, reciprocal-rank fusion, and label filtering.
Reranking
Cross-encoder reranking strategies, score calibration, and how the user-facing confidence score is derived.
Generation
LLM system prompt, abstention behaviour, self-confidence scoring, streaming translation, and the SSE wire format.
Contextual Retrieval
On-by-default per-chunk context prefix that improves retrieval precision by embedding chunks with their source context.
Choosing and Configuring Models
Selecting and configuring models for GENIE.AI (LLM, embedding, reranker, translation) across GPU profiles.
Data Labelling Strategy
How GENIE.AI labels ingested chunks against the service-category taxonomy and uses those labels to filter retrieval.
Streaming & Metadata Events
The SSE wire format ChatQnA emits to the backend, the metadata envelope, and the marker-stripping pass that keeps internal conversation markers out of the stream.
Multi-Turn Retrieval
Feature-flagged vector-space blending lets follow-up questions retrieve the subject of the previous turn, fixing stateless retrieval for pronoun-heavy queries.
Streaming Translation
Translate the answer in the target language WHILE the English stream is being delivered — unit-by-unit with markdown AST preservation, controlled by STREAMING_TRANSLATION_ENABLED.
Per-Request Overrides
How to override retriever and reranker parameters on a single chat request without changing global env defaults.
Model Capability Cache
TTL-cached auto-detection of the model served by a remote vLLM endpoint — how the cache works, the MODEL_DETECT_TTL knob, and how services pick up model swaps without a restart.
Last modified October 29, 2026: 
feat(admin): the Query Inspector marks abstentions and names the scope (1e7949c0c4)
