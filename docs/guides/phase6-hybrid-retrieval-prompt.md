# Phase 6: Hybrid Retrieval Engine — Super Prompt

> **Copy this entire prompt and give it to an agent (or use it yourself) to implement the complete hybrid retrieval engine.**  
> This is a **self-contained specification** — no external context needed.

---

## 🎯 Objective

Build a **production-ready hybrid retrieval engine** for SEC 10-K filings that combines:
- **Vector similarity search** (pgvector HNSW, 1024-dim Qwen3 embeddings)
- **Keyword/lexical search** (PostgreSQL `tsvector` + `to_tsquery` + `ts_rank_cd`)
- **Reciprocal Rank Fusion (RRF)** with configurable `k`
- **Metadata filtering** (ticker, fiscal_year, filing_type)
- **Neighbor chunk expansion** (±N chunks for context continuity)

**Output:** A clean, typed, async Python module at `backend/app/retrieval/` with a single public `retrieve()` function, ready for the PydanticAI agent (Phase 7) and chat streaming endpoint (Phase 8).

---

## 📦 Deliverables (File Structure)

```
backend/app/retrieval/
├── __init__.py              # Public API: retrieve(), RetrievalResult, FilterParams
├── models.py                # Pydantic models for request/response
├── vector.py                # Vector search implementation
├── keyword.py               # Keyword search implementation
├── fusion.py                # RRF fusion logic
├── filters.py               # Metadata filter building
├── neighbors.py             # Neighbor chunk expansion
├── retriever.py             # Orchestrator: ties 1-5 together
└── test_retriever.py        # Unit tests (mocked DB)
```

**Also create:**
- `backend/tests/retrieval/test_fusion.py` — pure Python RRF tests (no DB)
- `backend/tests/retrieval/test_filters.py` — filter building tests
- `backend/app/api/v1/retrieval.py` — **test endpoint** `POST /api/v1/retrieval/search` (remove after Phase 7 integration)

---

## 🔧 Technical Specifications

### 1. Data Model (Already in DB — Do Not Change)

```sql
-- document_chunks table (from migration 0006)
id                    UUID PRIMARY KEY
document_id           UUID REFERENCES source_documents(id)
chunk_index           INT
section               VARCHAR(300)           -- e.g. "Item 1A. Risk Factors"
page_number           INT
source_start          INT                    -- char offset in source markdown
source_end            INT
chunk_text            TEXT                   -- the actual passage
token_count           INT
metadata              JSONB                  -- {"checksum": "sha256..."}
embedding             VECTOR(1024)           -- Qwen3 embedding, HNSW index exists
search_vector         TSVECTOR               -- GENERATED: to_tsvector('english', chunk_text)
```

**SourceDocument** (for filters):
- `accession_number` (unique, e.g. "0000320193-23-000106")
- `ticker` (e.g. "AAPL")
- `fiscal_year` (e.g. 2023)
- `filing_type` (e.g. "10-K", "10-Q")
- `company_name` (e.g. "Apple Inc.")
- `content_markdown` (full text)

---

### 2. Public API (What the Agent Will Call)

```python
# backend/app/retrieval/__init__.py
from .models import FilterParams, RetrievalResult, RetrievalPassage
from .retriever import retrieve

__all__ = ["retrieve", "FilterParams", "RetrievalResult", "RetrievalPassage"]
```

```python
# backend/app/retrieval/models.py
from pydantic import BaseModel, Field
from typing import Optional, List
import uuid

class FilterParams(BaseModel):
    """Metadata filters for retrieval. All optional."""
    ticker: Optional[str] = Field(None, description="Stock ticker, e.g. 'AAPL'")
    fiscal_year: Optional[int] = Field(None, ge=2000, le=2100, description="Fiscal year, e.g. 2023")
    filing_type: Optional[str] = Field(None, description="Filing type: '10-K', '10-Q', etc.")
    # Future: section_contains, date_range, etc.

    def is_empty(self) -> bool:
        return all(v is None for v in self.model_dump().values())

class RetrievalPassage(BaseModel):
    """A single retrieved passage with all metadata needed for citations."""
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    accession_number: str
    ticker: str
    fiscal_year: int
    filing_type: str
    company_name: str
    section: Optional[str]
    page_number: Optional[int]
    source_start: Optional[int]
    source_end: Optional[int]
    chunk_text: str
    token_count: int
    # Scores for debugging/ranking
    vector_score: Optional[float] = None      # cosine similarity (0-1)
    keyword_score: Optional[float] = None     # ts_rank_cd score
    rrf_score: Optional[float] = None         # fused RRF score
    neighbor_expanded: bool = False           # True if this chunk came from neighbor expansion

class RetrievalResult(BaseModel):
    """Full retrieval response."""
    query: str
    filters: FilterParams
    passages: List[RetrievalPassage]
    total_vector_candidates: int
    total_keyword_candidates: int
    fused_count: int
    expanded_count: int
```

---

### 3. Component Specifications

#### 3.1 Vector Search (`vector.py`)

```python
# backend/app/retrieval/vector.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pgvector.sqlalchemy import Vector
from typing import List
import uuid

from app.database.document_chunk import DocumentChunk
from app.database.source_document import SourceDocument
from .models import FilterParams, RetrievalPassage

async def vector_search(
    session: AsyncSession,
    query_embedding: List[float],
    filters: FilterParams,
    k: int = 50,
) -> List[RetrievalPassage]:
    """
    Perform HNSW cosine similarity search over document_chunks.embedding.
    Returns top-k passages with vector_score (1 - cosine_distance).
    """
    # Build base query with join to source_documents for metadata
    # Apply filters via WHERE clauses on source_documents
    # Order by embedding.cosine_distance(query_embedding)
    # Limit k
    # Map to RetrievalPassage with vector_score = 1 - distance
    pass
```

**Requirements:**
- Use `embedding.cosine_distance(query_embedding)` — pgvector operator
- Join `SourceDocument` to get `ticker`, `fiscal_year`, `filing_type`, `company_name`, `accession_number`
- Apply filters **in SQL** (not in Python) for performance
- Return `vector_score` as `1 - cosine_distance` (so higher = better, range ~0-1)
- Handle empty filter case (no WHERE clause)

---

#### 3.2 Keyword Search (`keyword.py`)

```python
# backend/app/retrieval/keyword.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from typing import List

from app.database.document_chunk import DocumentChunk
from app.database.source_document import SourceDocument
from .models import FilterParams, RetrievalPassage

async def keyword_search(
    session: AsyncSession,
    query_text: str,
    filters: FilterParams,
    k: int = 50,
) -> List[RetrievalPassage]:
    """
    Perform full-text search using Postgres tsvector/tsquery.
    Returns top-k passages with keyword_score (ts_rank_cd).
    """
    # Build to_tsquery from query_text:
    #   - Split on whitespace, join with ' & ' for AND semantics
    #   - Or use ' | ' for OR (configurable, default AND)
    #   - Escape special chars: : | & ! ( ) '
    # Use search_vector @@ to_tsquery
    # Rank with ts_rank_cd(search_vector, to_tsquery) — covers density + proximity
    # Join SourceDocument for metadata, apply filters in SQL
    # Order by keyword_score DESC, limit k
    pass
```

**Requirements:**
- Convert query to `to_tsquery` safely: `"apple revenue 2023"` → `'apple' & 'revenue' & '2023'`
- Use `ts_rank_cd` (cover density + proximity normalization)
- Same join + filter pattern as vector search
- Return `keyword_score` = `ts_rank_cd` value (float, higher = better)

---

#### 3.3 RRF Fusion (`fusion.py`)

```python
# backend/app/retrieval/fusion.py
from typing import List, Dict
from .models import RetrievalPassage

def rrf_fuse(
    vector_results: List[RetrievalPassage],
    keyword_results: List[RetrievalPassage],
    k: int = 60,           # RRF constant (default 60 per literature)
    top_k: int = 20,       # Final fused results to return
) -> List[RetrievalPassage]:
    """
    Reciprocal Rank Fusion: score = sum(1 / (k + rank)) for each list.
    Deduplicates by chunk_id, keeps highest RRF score.
    Returns top_k passages sorted by rrf_score DESC.
    """
    # Build dict: chunk_id -> {passage, vector_rank?, keyword_rank?}
    # Rank is 1-indexed position in each list
    # RRF score = (1/(k+vector_rank) if present else 0) + (1/(k+keyword_rank) if present else 0)
    # Sort by rrf_score DESC, take top_k
    # Set passage.rrf_score on each
    pass
```

**Requirements:**
- Pure Python, no DB, no async — **easily unit-testable**
- `k=60` is the standard constant (from "Reciprocal Rank Fusion Outperforms Condorcet..." paper)
- Deduplicate by `chunk_id` — if a chunk appears in both lists, use best rank from each
- Return passages with `rrf_score` populated, sorted descending

---

#### 3.4 Metadata Filters (`filters.py`)

```python
# backend/app/retrieval/filters.py
from sqlalchemy import Select
from sqlalchemy.orm import InstrumentedAttribute
from typing import List, Tuple
from .models import FilterParams

def apply_filters(
    stmt: Select,
    filters: FilterParams,
    source_doc_table,  # SourceDocument.__table__
) -> Select:
    """
    Apply metadata filters to a SQLAlchemy Select statement.
    Returns modified statement with WHERE clauses added.
    """
    # if filters.ticker: stmt = stmt.where(source_doc_table.c.ticker == filters.ticker)
    # if filters.fiscal_year: stmt = stmt.where(source_doc_table.c.fiscal_year == filters.fiscal_year)
    # if filters.filing_type: stmt = stmt.where(source_doc_table.c.filing_type == filters.filing_type)
    return stmt
```

**Requirements:**
- Pure SQLAlchemy clause building — no execution
- Reusable by both vector and keyword search
- Extensible for future filters (section, date range, etc.)

---

#### 3.5 Neighbor Expansion (`neighbors.py`)

```python
# backend/app/retrieval/neighbors.py
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from typing import List, Set
import uuid

from app.database.document_chunk import DocumentChunk
from .models import RetrievalPassage

async def expand_neighbors(
    session: AsyncSession,
    seed_passages: List[RetrievalPassage],
    window: int = 1,
) -> List[RetrievalPassage]:
    """
    For each seed passage, fetch chunk_index ± window from the SAME document.
    Deduplicate against seeds and each other.
    Return combined list: seeds first (in original order), then neighbors (by document_id, chunk_index).
    Mark neighbor_expanded=True on expanded passages.
    """
    # Collect unique (document_id, chunk_index) pairs to fetch
    # Query DocumentChunk WHERE (document_id, chunk_index) IN pairs
    # Join SourceDocument for metadata
    # Map to RetrievalPassage, set neighbor_expanded=True
    # Merge: seeds (preserving rrf_score order) + neighbors (sorted by document_id, chunk_index)
    pass
```

**Requirements:**
- Window default = 1 (previous + next chunk)
- Only same `document_id` — don't cross document boundaries
- Deduplicate: don't re-fetch seeds, don't double-fetch overlapping neighbors
- Preserve seed order (RRF ranking), append neighbors in document order
- Mark `neighbor_expanded=True` so the agent knows these are context chunks

---

#### 3.6 Orchestrator (`retriever.py`)

```python
# backend/app/retrieval/retriever.py
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
import asyncio

from app.config import settings
from app.services.embeddings import get_embedding  # You'll create this helper
from .models import FilterParams, RetrievalResult, RetrievalPassage
from .vector import vector_search
from .keyword import keyword_search
from .fusion import rrf_fuse
from .neighbors import expand_neighbors

async def retrieve(
    session: AsyncSession,
    query: str,
    filters: FilterParams = None,
    vector_k: int = 50,
    keyword_k: int = 50,
    rrf_k: int = 60,
    rrf_top_k: int = 20,
    neighbor_window: int = 1,
) -> RetrievalResult:
    """
    Main retrieval pipeline:
    1. Embed query (Qwen3, 1024-dim)
    2. Run vector_search + keyword_search IN PARALLEL
    3. Fuse with RRF
    4. Expand neighbors
    5. Return RetrievalResult with all passages and stats
    """
    if filters is None:
        filters = FilterParams()

    # 1. Get query embedding
    query_embedding = await get_embedding(query)

    # 2. Parallel search
    vector_task = vector_search(session, query_embedding, filters, vector_k)
    keyword_task = keyword_search(session, query, filters, keyword_k)
    vector_results, keyword_results = await asyncio.gather(vector_task, keyword_task)

    # 3. RRF fusion
    fused = rrf_fuse(vector_results, keyword_results, rrf_k, rrf_top_k)

    # 4. Neighbor expansion
    expanded = await expand_neighbors(session, fused, neighbor_window)

    # 5. Build result
    return RetrievalResult(
        query=query,
        filters=filters,
        passages=expanded,
        total_vector_candidates=len(vector_results),
        total_keyword_candidates=len(keyword_results),
        fused_count=len(fused),
        expanded_count=len(expanded),
    )
```

**Requirements:**
- Use `asyncio.gather` for parallel vector + keyword search
- All parameters configurable with sensible defaults
- `get_embedding()` — create in `backend/app/services/embeddings.py` (thin wrapper around AsyncOpenAI)
- Return full `RetrievalResult` with stats for debugging

---

#### 3.7 Embedding Helper (`backend/app/services/embeddings.py`)

```python
# backend/app/services/embeddings.py
from openai import AsyncOpenAI
from app.config import settings

_client: AsyncOpenAI | None = None

def get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            base_url=settings.openai_embedding_base_url,
            api_key=settings.openai_embedding_api_key.get_secret_value(),
            timeout=30,
            max_retries=2,
        )
    return _client

async def get_embedding(text: str) -> List[float]:
    """Get single query embedding from LM Studio (Qwen3)."""
    client = get_client()
    response = await client.embeddings.create(
        model=settings.openai_embedding_model,
        input=[text],
        dimensions=settings.openai_embedding_dimensions,
    )
    return response.data[0].embedding
```

---

### 4. Test Endpoint (`backend/app/api/v1/retrieval.py`)

```python
# backend/app/api/v1/retrieval.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel
from typing import Optional

from app.database.session import get_db
from app.retrieval import retrieve, FilterParams
from app.auth.dependencies import CurrentUser

router = APIRouter(prefix="/retrieval", tags=["retrieval"])

class SearchRequest(BaseModel):
    query: str
    ticker: Optional[str] = None
    fiscal_year: Optional[int] = None
    filing_type: Optional[str] = None
    vector_k: int = 50
    keyword_k: int = 50
    rrf_top_k: int = 20
    neighbor_window: int = 1

@router.post("/search")
async def search_filings(
    request: SearchRequest,
    current_user: CurrentUser,
    session: AsyncSession = Depends(get_db),
):
    """Test endpoint for hybrid retrieval. Remove after Phase 7 integration."""
    filters = FilterParams(
        ticker=request.ticker,
        fiscal_year=request.fiscal_year,
        filing_type=request.filing_type,
    )
    result = await retrieve(
        session,
        request.query,
        filters,
        vector_k=request.vector_k,
        keyword_k=request.keyword_k,
        rrf_top_k=request.rrf_top_k,
        neighbor_window=request.neighbor_window,
    )
    return result.model_dump()
```

**Register in `backend/app/api/v1/router.py`:**
```python
from app.api.v1 import retrieval
router.include_router(retrieval.router)
```

---

### 5. Unit Tests

#### 5.1 RRF Fusion Tests (`backend/tests/retrieval/test_fusion.py`)

```python
# backend/tests/retrieval/test_fusion.py
import pytest
from backend.app.retrieval.fusion import rrf_fuse
from backend.app.retrieval.models import RetrievalPassage
import uuid

def make_passage(chunk_id: str, **kwargs) -> RetrievalPassage:
    return RetrievalPassage(
        chunk_id=uuid.UUID(chunk_id),
        document_id=uuid.uuid4(),
        accession_number="test",
        ticker="AAPL",
        fiscal_year=2023,
        filing_type="10-K",
        company_name="Apple",
        chunk_text="test",
        token_count=10,
        **kwargs
    )

def test_rrf_basic():
    """Item in both lists gets highest score."""
    v = [make_passage("11111111-1111-1111-1111-111111111111"), make_passage("22222222-2222-2222-2222-222222222222")]
    k = [make_passage("11111111-1111-1111-1111-111111111111"), make_passage("33333333-3333-3333-3333-333333333333")]
    fused = rrf_fuse(v, k, top_k=3)
    assert len(fused) == 3
    assert fused[0].chunk_id == uuid.UUID("11111111-1111-1111-1111-111111111111")
    assert fused[0].rrf_score > fused[1].rrf_score

def test_rrf_deduplication():
    """Duplicate chunk_id in same list uses best rank."""
    v = [make_passage("11111111-1111-1111-1111-111111111111"), make_passage("11111111-1111-1111-1111-111111111111")]
    k = []
    fused = rrf_fuse(v, k, top_k=2)
    assert len(fused) == 1

def test_rrf_empty_lists():
    assert rrf_fuse([], [], top_k=5) == []

def test_rrf_k_parameter():
    """Higher k = more rank-flattening."""
    v = [make_passage(str(i)) for i in range(5)]
    k = [make_passage(str(i)) for i in range(5)]
    fused_low_k = rrf_fuse(v, k, k=1, top_k=5)
    fused_high_k = rrf_fuse(v, k, k=100, top_k=5)
    # With k=1, rank 1 gets 1/2=0.5, rank 5 gets 1/6≈0.167 (ratio ~3x)
    # With k=100, rank 1 gets 1/101≈0.0099, rank 5 gets 1/105≈0.0095 (ratio ~1.04x)
    # So score spread should be smaller with higher k
    spread_low = fused_low_k[0].rrf_score - fused_low_k[-1].rrf_score
    spread_high = fused_high_k[0].rrf_score - fused_high_k[-1].rrf_score
    assert spread_low > spread_high
```

#### 5.2 Filter Tests (`backend/tests/retrieval/test_filters.py`)

```python
# backend/tests/retrieval/test_filters.py
from sqlalchemy import select, table, column
from backend.app.retrieval.filters import apply_filters
from backend.app.retrieval.models import FilterParams

def test_apply_filters_all():
    source_doc = table("source_documents",
        column("ticker"), column("fiscal_year"), column("filing_type"))
    stmt = select(source_doc)
    filters = FilterParams(ticker="AAPL", fiscal_year=2023, filing_type="10-K")
    stmt = apply_filters(stmt, filters, source_doc)
    compiled = stmt.compile(compile_kwargs={"literal_binds": True})
    assert "ticker = 'AAPL'" in str(compiled)
    assert "fiscal_year = 2023" in str(compiled)
    assert "filing_type = '10-K'" in str(compiled)

def test_apply_filters_empty():
    source_doc = table("source_documents", column("ticker"))
    stmt = select(source_doc)
    filters = FilterParams()
    stmt = apply_filters(stmt, filters, source_doc)
    # Should not add WHERE clause
    compiled = stmt.compile(compile_kwargs={"literal_binds": True})
    assert "WHERE" not in str(compiled).upper()
```

#### 5.3 Retriever Integration Test (`backend/app/retrieval/test_retriever.py`)

```python
# backend/app/retrieval/test_retriever.py
"""Integration test — requires live Supabase. Run manually: uv run pytest backend/app/retrieval/test_retriever.py -v -k integration"""
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.session import SessionLocal
from app.retrieval import retrieve, FilterParams

@pytest.mark.integration
async def test_retrieve_basic():
    async with SessionLocal() as session:
        result = await retrieve(session, "Apple revenue 2023", FilterParams(ticker="AAPL", fiscal_year=2023))
        assert len(result.passages) > 0
        assert all(p.ticker == "AAPL" for p in result.passages)
        assert all(p.fiscal_year == 2023 for p in result.passages)
        # Check neighbor expansion happened
        expanded = [p for p in result.passages if p.neighbor_expanded]
        assert len(expanded) > 0
        print(f"Query: {result.query}")
        print(f"Passages: {len(result.passages)} (expanded: {len(expanded)})")
        for p in result.passages[:3]:
            print(f"  [{p.rrf_score:.4f}] {p.section} | {p.chunk_text[:80]}...")
```

---

## ✅ Acceptance Criteria

| Criterion | How to Verify |
|-----------|---------------|
| **Vector search works** | `POST /api/v1/retrieval/search` with query "risk factors" returns passages with `vector_score` |
| **Keyword search works** | Same endpoint returns `keyword_score` for exact-term queries like "AAPL 2023" |
| **RRF fusion works** | Results show `rrf_score`; items in both lists rank higher |
| **Filters work** | `ticker=AAPL` returns only Apple; `fiscal_year=2023` returns only 2023 |
| **Neighbor expansion works** | `neighbor_expanded=True` passages appear; same document, adjacent chunk_index |
| **Parallel execution** | Log timestamps show vector + keyword start ~same time, total < sum of individual |
| **Unit tests pass** | `uv run pytest backend/tests/retrieval/ -v` all green |
| **Integration test passes** | `uv run pytest backend/app/retrieval/test_retriever.py -v -k integration` returns real results |
| **Latency < 200ms p95** | Local test with 40k chunks: vector~50ms, keyword~30ms, fusion~1ms, neighbors~20ms |
| **No N+1 queries** | SQL logging shows 2-3 queries total per retrieve call |

---

## 🔗 Integration Points (For Next Phases)

| Consumer | How They Use It |
|----------|-----------------|
| **Phase 7: PydanticAI Agent** | `from app.retrieval import retrieve, FilterParams` → tool `search_filings(query, filters)` |
| **Phase 8: Chat Streaming** | Replace stub in `chat.py` with agent that calls retrieval tool |
| **Phase 9: Citations UI** | `RetrievalPassage` fields map directly to citation metadata (chunk_id, section, page, text) |

---

## 🚫 Out of Scope (Do Not Build)

- Cross-encoder re-ranking (Phase 2 optimization)
- Query rewriting / decomposition (Phase 7 agent responsibility)
- Caching layer (add later if needed)
- Hybrid search weights (RRF is parameter-free by design)
- Streaming retrieval results (retrieval is fast enough to be synchronous from agent perspective)

---

## 📝 Implementation Order (Suggested)

1. **`models.py`** — Define all Pydantic models first (contract)
2. **`filters.py`** — Pure SQLAlchemy, testable in isolation
3. **`fusion.py`** — Pure Python, write tests first (TDD)
4. **`vector.py`** + **`keyword.py`** — Mirror patterns, test with integration test
5. **`neighbors.py`** — Depends on vector/keyword working
6. **`retriever.py`** — Wire everything together
7. **`embeddings.py`** — Thin service wrapper
8. **Test endpoint** — Manual verification
9. **Unit tests** — Run in CI

---

## 🛠️ Commands to Run

```bash
# From backend/
uv run pytest backend/tests/retrieval/ -v          # Unit tests
uv run pytest backend/app/retrieval/test_retriever.py -v -k integration  # Live test
uv run pytest backend/ -v                          # Full suite

# Manual API test (after server running)
curl -X POST http://localhost:8000/api/v1/retrieval/search \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "Apple revenue 2023", "ticker": "AAPL", "fiscal_year": 2023}'
```

---

## 📚 Reference Implementations (For Inspiration Only)

- **RRF**: `1 / (k + rank)` with `k=60` — standard in Elasticsearch, Vespa, Weaviate
- **pgvector cosine**: `embedding.cosine_distance(query)` → score = `1 - distance`
- **ts_rank_cd**: `ts_rank_cd(search_vector, query, 32)` — normalization flag 32 = rank/(rank+1)
- **Neighbor fetch**: Single `WHERE (document_id, chunk_index) IN ((?, ?), ...)` query

---

**That's it. This prompt contains everything needed to build Phase 6 end-to-end.**  
**No ambiguity, no missing pieces, no "figure it out" — just implement to spec.**