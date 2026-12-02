# Railway deployment

Deploy `backend/` and `frontend/` as separate Railway services from the same
repository. Set each service's root directory to its folder so Railway uses
that folder's `Dockerfile` and `railway.toml`.

## Backend service variables

Set these in the backend service's Railway Variables. Keep secret values in
Railway, not in the repository:

| Variable | Production value |
| --- | --- |
| `APP_ENV` | `production` |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_ANON_KEY` | Supabase anon/public key |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service-role key |
| `DATABASE_URL` | Supabase Postgres connection URL |
| `OPENAI_BASE_URL` | Reachable OpenAI-compatible chat API URL |
| `OPENAI_API_KEY` | Chat provider credential |
| `OPENAI_CHAT_MODEL` | Model available from that provider |
| `OPENAI_EMBEDDING_BASE_URL` | Reachable OpenAI-compatible embedding API URL |
| `OPENAI_EMBEDDING_API_KEY` | Embedding provider credential |
| `OPENAI_EMBEDDING_MODEL` | Same embedding model used to create the indexed vectors |
| `OPENAI_EMBEDDING_DIMENSIONS` | `1024` for the current database schema |
| `ALLOWED_ORIGINS` | Exact deployed frontend origin, e.g. `https://app.example.com` |

The local LM Studio embedding URL in `.env.example` is not reachable from
Railway. Configure a hosted endpoint that serves the same embedding model
used by the existing corpus; changing models requires re-embedding the corpus.
Use the direct/session Supabase connection string for the database.

## Frontend service variables

Set these in the frontend service before its image is built. Vite embeds them
in the static bundle:

| Variable | Production value |
| --- | --- |
| `VITE_API_BASE_URL` | Deployed backend origin |
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase anon/public key |

Only the Supabase anon key belongs in frontend configuration. Never add the
service-role key or other backend credentials to `VITE_*` variables.

## Database schema

Before deploying, review pending Alembic revisions and confirm the production
Supabase schema is at the current head. Apply approved revisions with
`uv run alembic upgrade head` using the production backend environment and
direct/session database URL. Do not run migrations automatically at app
startup.

## Deploy and verify

1. Create the backend service with root directory `/backend`; set its
   variables, then deploy. Railway supplies `PORT`; the service binds to it.
2. Confirm `https://<backend-domain>/api/v1/health` returns `{"status":"ok"}`.
3. Create the frontend service with root directory `/frontend`; set its three
   build variables and deploy.
4. Set backend `ALLOWED_ORIGINS` to the frontend's exact HTTPS origin and
   redeploy the backend. Add that origin to Supabase Auth's allowed site and
   redirect URLs.
5. From a signed-in browser, verify thread listing/creation, streamed chat,
   citation and source events, message persistence, and thread deletion. Also
   verify an authenticated request to `/api/v1/auth/me`.
6. Run every analyst benchmark question in [the client brief](../client-brief.md).
   Review each factual claim against its cited passage, verify links open the
   correct filing, and confirm question 10 does not infer a margin effect that
   the filings do not establish. Record failures before pilot use.

The health endpoint is a liveness check, not a database-readiness check.
Before pilot use, verify the deployed backend can read and write the intended
Supabase project using an authenticated smoke test; do not infer database
health from `/health` alone.
