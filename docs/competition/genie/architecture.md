
Architecture | GENIE.AI
 View page source
 Edit this page
 Create child page
 Create documentation issue
On this page
Architecture
System-wide architecture: C4 container view, authentication flows, the service-to-service auth matrix, and the OPEA microservices contract surface.
Documents in this section
Architecture Overview
 — C4 context/container
view, RAG pipeline flow, gateway/auth flows, observability, and API structure.
OPEA Microservices
 — Architecture of the
genie-ai-overlay/
 layer: chatqna, retriever, reranker, dataprep, embedding,
textgen — and the inter-service contract surface.
Trust Boundaries & Security Architecture
 —
Authentication, JWT validation, JWKS caching, gateway header chain, and the
security threat model.
Multilingual Architecture: the English Single Source of Truth
 —
Why every pipeline stage operates in English, where translation happens
(corpus preprocessing, query normalization, response rendering), and why
the BM25 analyzer must stay English.
Related
For metrics, logs, traces, dashboards, and alerting, see the dedicated
Observability
 section.
For the RAG pipeline, see 
RAG Pipeline
.
For HTTP request/response shapes, see
API Contracts
.
Architecture
System architecture: C4 context and container views, the RAG pipeline flow, database schema, and API structure.
OPEA Microservices
Architecture of the OPEA overlay layer — chatqna, retriever, reranker, dataprep, embedding, textgen — and the inter-service contract surface between them.
Trust Boundaries & Security Architecture
Authentication, JWT validation, JWKS caching, gateway header chain, and the failure modes every deployer needs to know.
Multilingual Architecture: the English Single Source of Truth
Why every stage of the RAG pipeline operates in English, where translation actually happens (corpus preprocessing, query normalization, response rendering), and why the BM25 analyzer must stay English.
Last modified October 31, 2026: 
docs(architecture): document the English SSoT + on-the-fly translation pipeline (4fd85187a8)
