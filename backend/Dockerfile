FROM ghcr.io/astral-sh/uv:0.13.10 AS uv

FROM python:3.12.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY --from=uv /uv /uvx /bin/
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY retrieval_engine ./retrieval_engine
RUN uv sync --frozen --no-dev

RUN groupadd --system app && useradd --system --gid app --home /app app \
    && chown -R app:app /app
USER app

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8000}\""]
