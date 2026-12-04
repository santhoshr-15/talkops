FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libportaudio2 \
    libsndfile1 \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Install Python 3.12 via uv (matches requires-python >= 3.12) and sync dependencies
COPY pyproject.toml uv.lock ./
RUN uv python install 3.12 && uv sync --frozen --extra local --no-install-project

COPY src ./src
COPY knowledge ./knowledge
COPY web ./web
COPY scripts ./scripts
COPY data/.gitkeep ./data/.gitkeep

RUN uv sync --frozen --extra local

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://localhost:7860/healthz || exit 1

CMD ["uv", "run", "python", "-m", "voice_agent.bot", "--host", "0.0.0.0", "--port", "7860"]
