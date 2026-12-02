# Grounded Research Agent

```mermaid
flowchart TD
    U[Analyst question] --> S[answer_question]
    S --> D[Create request-scoped agent dependencies]
    D --> A[PydanticAI research agent]

    A -->|search_filings| R[Hybrid retrieval pipeline]
    R --> P[Retrieved passages]
    P --> M[Store passages by chunk ID in request-scoped dependencies]
    M --> A

    A -->|optional: read_chunk_context| C[Load selected chunk and adjacent chunks]
    C --> M

    A --> O[Structured GroundedAnswer]
    O --> G{Deterministic citation validator}
    M --> G
    G -->|Citation IDs, markers, and exact quotes pass| VERIFY[Verifier LLM call]
    G -->|Insufficient evidence or citation check fails| REFUSE[Return deterministic refusal without citations]
    VERIFY -->|Question + draft + cited passages only| CHECK[Check claims, especially numbers, units, dates, and years]
    CHECK --> VERDICT{Structured verification verdict}
    VERDICT -->|Valid and no reported issues| OK[Return answer with validated cited passages]
    VERDICT -->|Unsupported, uncertain, or verifier error| REFUSE
    VERDICT -->|Contradicted| CONFLICT[Return deterministic conflict refusal]

    subgraph Request-scoped evidence
        P
        M
    end
    subgraph Answer verification
        O
        G
        VERIFY
        CHECK
    end
```

## Flow notes

- The agent can only cite chunks returned by `search_filings` or `read_chunk_context` during the current request.
- Deterministic citation validation runs after generation. It checks each citation marker, retrieved chunk ID, and verbatim quote, then attaches citation metadata from the retrieved passage.
- A second LLM call checks the answer against only the cited passages. It focuses on numbers, units, dates, years, and whether the source supports each claim.
- Insufficient or conflicting evidence, invalid citations, a non-valid verifier verdict, or verifier failure produce a fixed refusal rather than an unverified answer.
- `POST /api/v1/chat/stream` is still the stubbed Phase 8 endpoint; it does not call `answer_question` yet.

## Hybrid Retrieval Pipeline

```mermaid
flowchart TD
    Q[Question + optional ticker, fiscal year, filing type] --> EMB[Create Qwen3 1024-dim query embedding]
    Q --> TSQ[Convert query words into English AND tsquery]
    Q --> FILTERS[Apply metadata filters in SQL]

    EMB --> VSEARCH[Vector search<br/>cosine distance, top 50]
    VDB[(Postgres document_chunks<br/>pgvector HNSW index)] --> VSEARCH
    TSQ --> KSEARCH[Keyword search<br/>ts_rank_cd, top 50]
    FTS[(Postgres search_vector<br/>GIN full-text index)] --> KSEARCH
    FILTERS -.-> VSEARCH
    FILTERS -.-> KSEARCH

    VSEARCH --> VC[Ranked vector candidates<br/>vector_score = 1 - cosine distance]
    KSEARCH --> KC[Ranked keyword candidates<br/>keyword_score = ts_rank_cd]

    subgraph PARALLEL[Run concurrently using separate database sessions]
        VSEARCH
        KSEARCH
    end

    VC --> RRF[Reciprocal Rank Fusion<br/>sum of 1 / (60 + rank)]
    KC --> RRF
    RRF --> TOP[Deduplicate and select top 20 seeds]
    TOP --> NEIGHBORS[Fetch adjacent chunk indexes ±1<br/>within each seed's document]
    NEIGHBORS --> RESULT[Return ranked seeds + unique neighbor chunks<br/>with filing metadata and scores]
```

### Retrieval behavior

- Vector and keyword searches each return up to 50 candidates by default and run concurrently in separate database sessions.
- Ticker, fiscal year, and filing type filters are applied in SQL to both searches.
- RRF combines ranks (default constant `k=60`), deduplicates by chunk ID, and returns up to 20 seeds.
- Neighbor expansion preserves seed rank, adds unique adjacent chunks from the same document, and marks added chunks as expanded context.
- The result includes vector, keyword, and RRF scores, citation metadata, and candidate counts.

## Implementation

- Agent and retrieval tools: [`backend/app/assistant/agent.py`](../../backend/app/assistant/agent.py)
- Agent service: [`backend/app/assistant/service.py`](../../backend/app/assistant/service.py)
- Answer verifier: [`backend/app/assistant/verifier.py`](../../backend/app/assistant/verifier.py)
- Typed outputs: [`backend/app/assistant/outputs.py`](../../backend/app/assistant/outputs.py)
- Grounding validator: [`backend/app/grounding/validator.py`](../../backend/app/grounding/validator.py)
- Hybrid retrieval: [`backend/retrieval_engine/`](../../backend/retrieval_engine/)
