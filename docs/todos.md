# Document Copilot — Project Roadmap & Implementation Tasks

This file is the single source of truth for all project deliverables, mirrors Dave Ebbelaar's official execution phases, and tracks completed tasks live.

---

## 🎯 Definition of Done (MVP Complete)

- [x] Authorized analysts can sign in and sign up via Supabase Auth.
- [x] Pilot SEC 10-K corpus (Apple, Amazon, Alphabet, Microsoft, NVIDIA) is ingested without duplicates.
- [x] Users can create, view, chat within, and delete conversation threads.
- [x] SSE delivers a completed, verified answer with citations and source metadata.
- [ ] Stream verified answer tokens incrementally without exposing unverified claims.
- [x] Every factual claim includes clickable citations linking to source document passages.
- [x] Unsupported/out-of-domain questions return a controlled insufficient-evidence refusal.
- [ ] Strict row-level security (RLS) ensures users cannot access other users' threads or messages.
- [x] Hybrid retrieval (pgvector semantic search + PostgreSQL full-text search + RRF fusion) operational.
- [x] Grounding validator rejects fabricated citations; verifier cross-checks claims against cited passages.
- [ ] End-to-end deployment configured for Railway (frontend + backend).

---

## 📋 Execution Phases

### Phase 1: Environment & Configuration
- [x] Configure backend `.env` and `backend/.env.example` with Supabase and OpenAI/LM Studio credentials.
- [x] Create typed settings in `backend/app/config.py` using `pydantic-settings` (fail-fast on startup).
- [x] Configure frontend environment in `frontend/.env` with `VITE_API_BASE_URL` and Supabase public keys.
- [x] Create typed frontend settings in `frontend/src/lib/env.ts`.

---

### Phase 2: Project Scaffolding & Tooling
- [x] Initialize backend with Python 3.12, `uv`, `pyproject.toml`, and virtual environment.
- [x] Install core backend dependencies: FastAPI, Uvicorn, Pydantic v2, SQLAlchemy, Alembic, Supabase, pgvector.
- [x] Initialize frontend React SPA with Vite, TypeScript, and `pnpm`.
- [x] Configure Tailwind CSS v4 and initialize `shadcn/ui` with base theme and button primitive.
- [x] Configure code quality tooling: Ruff linter/formatter for backend; ESLint and TypeScript checking for frontend.
- [x] Create `backend/app/api/` modular router structure.
- [x] Add CORS middleware with both local Vite origins in development and an explicit production allowlist.
- [x] Add structured JSON logging, liveness (`GET /api/v1/health`), and database readiness (`GET /api/v1/health/ready`).

---

### Phase 3: Database Foundation & Migrations (PostgreSQL + pgvector)
- [x] Create SQLAlchemy 2.0 async models in `backend/app/database/models.py`:
  - `User` (`users` linked to Supabase Auth)
  - `ChatThread` (`chat_threads`)
  - `ChatMessage` (`chat_messages`)
  - `SourceDocument` (`source_documents`)
  - `DocumentChunk` (`document_chunks` with `Vector(1024)` and `TSVECTOR`)
  - `MessageCitation` (`message_citations`)
- [x] Initialize Alembic async migration environment in `backend/alembic/`.
- [x] Create and review initial migration (`0001_initial_schema.py`) with `pgvector` extension and GIN indexes.
- [x] Apply schema to Supabase: `uv run alembic upgrade head`.

---

### Phase 4: Authentication & Authorization (Frontend + Backend)
- [x] Set up browser Supabase client in `frontend/src/lib/supabase.ts`.
- [x] Create native `fetch` API bridge in `frontend/src/lib/http.ts` and `frontend/src/lib/api.ts` with auto-attached JWT bearer tokens.
- [x] Build Sign-In and Sign-Up pages in `frontend/src/pages/` using `shadcn/ui`.
- [x] Implement `<ProtectedRoute>` in `frontend/src/components/ProtectedRoute.tsx` with unauthenticated redirects to `/login`.
- [x] Build FastAPI bearer-token extraction and Supabase JWT verification in `backend/app/auth/dependencies.py`.
- [x] Expose typed `CurrentUser` dependency for FastAPI route handlers.
- [x] Add test endpoint `GET /api/v1/auth/me` to verify end-to-end token validation from the frontend.

---
### Phase 5: Document Ingestion, Chunking & Embeddings
- [x] Run `uv run data/download.py` to acquire SEC 10-K filings for the 5 target companies (2021–2025).
- [x] Build parsing and normalization pipeline in `data/convert_to_markdown.py` with Docling (HTML/EDGAR to clean Markdown).
- [x] Load exported Markdown filings into `source_documents` with idempotent accession-number upserts.
- [x] Implement section-aware chunking strategy (token bounds, heading preservation, source offsets) in `data/ingest_chunks.py`.
- [x] Generate 1024-dim vector embeddings in bounded batches via LM Studio Qwen3-Embedding-0.6B (40,090 chunks across 25 documents).
- [x] Implement idempotent chunk writes with deterministic checksums in `data/ingest_chunks.py`.
- [x] Verify zero duplicate source documents after the accession-number upsert (25 records loaded; rerun remains idempotent).

---

### Phase 6: Hybrid Retrieval Engine
- [x] Implement vector similarity search over `document_chunks.embedding` using `pgvector` in `backend/retrieval_engine/`.
- [x] Implement keyword lexical search over `document_chunks.search_vector` using Postgres `to_tsquery`.
- [x] Implement Reciprocal Rank Fusion (RRF) in Python to merge vector and keyword results.
- [x] Add metadata filters (company ticker, fiscal year, filing type).
- [x] Add context-window neighbor retrieval (surrounding chunks) for expanded context.
- [x] Add authenticated test endpoint `POST /api/v1/retrieval/search`.
- [x] Add unit tests for RRF and filter construction; 6 retrieval tests pass.

---

### Phase 7: PydanticAI Grounded Research Agent
- [x] Define structured agent models (`Citation`, `SourcePassage`, `GroundedAnswer`).
- [x] Configure PydanticAI agent with system prompts enforcing strict evidence-based answers.
- [x] Implement agent retrieval tools (`search_filings`, `read_chunk_context`).
- [x] Implement post-answer grounding validator (`backend/app/grounding/validator.py`) to verify citation markers and exact quotes against retrieved chunks.
- [x] Implement deterministic fallback: emit explicit refusal when evidence is insufficient or contradictory.
- [x] Add a second LLM verification pass for answer claims against cited passages, with a refusal on non-valid verdicts or verifier failures.

---

### Phase 8: Chat API & Streaming Server (FastAPI)
- [x] Build thread management endpoints (`GET /api/v1/threads`, `POST /api/v1/threads`, `DELETE /api/v1/threads/{id}`).
- [x] Build the grounded chat endpoint (`POST /api/v1/chat/stream`) yielding Server-Sent Events (SSE).
- [x] Send one completed, verified answer event, then citation markers, source metadata, and a completion event. The current structured-output and second-pass verification checks require the full answer before it can be shown.
- [x] Persist conversation history and assistant responses inside an atomic
  database transaction, including grounded citations and source metadata.

---

### Phase 9: Full-Stack Frontend Product Experience
- [x] Build chat dashboard layout with collapsible thread sidebar.
- [x] Implement message thread history loading and real-time streaming message render.
- [x] Render interactive citations with hover popovers displaying excerpt, section, and filing link.
- [x] Render expandable source viewer showing the full retrieved passage.
- [x] Add comprehensive UI states: loading skeletons, empty state, network failure, session expiration.

---

### Phase 10: Production Deployment & Verification
- [ ] Configure Railway services for backend (FastAPI) and frontend (Vite React).
- [x] Prepare per-service Railway configs and production container builds.
- [ ] Apply production environment variables and configure production CORS allowlist.
- [ ] Execute smoke tests against live Supabase database and deployed services.
- [ ] Run evaluation test suite with client benchmark questions.
