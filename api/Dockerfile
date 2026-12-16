FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
RUN useradd --create-home awaaz

# --- the live call agent (LiveKit worker): bigger, so it is its own image ---
FROM base AS agent
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --extra agent --no-install-project
COPY app ./app
RUN chown -R awaaz /app
USER awaaz
CMD ["python", "-m", "app.agent.call_agent", "start"]

# --- the API (default target) ---
FROM base AS api
# ffmpeg converts browser recordings (webm / mp4) to 16 kHz WAV for speech-to-text
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
COPY eval ./eval
RUN chown -R awaaz /app
USER awaaz
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --start-period=60s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)" || exit 1
# bootstrap is idempotent: creates tables, loads programme setup, imports the IMIS mock,
# and loads sample reports only into an empty database
CMD ["sh", "-c", "python -m app.scripts.bootstrap && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
