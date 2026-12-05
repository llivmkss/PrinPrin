FROM python:3.13-slim

# База часовых поясов, чтобы работала переменная TZ из docker-compose.yml
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1

COPY . .

EXPOSE 8000

CMD ["uvicorn", "marusya.api.main:app", "--host", "0.0.0.0", "--port", "8000"]