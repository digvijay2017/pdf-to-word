FROM ghcr.io/astral-sh/uv:0.13-python3.12-trixie-slim AS build
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
# The models are part of the image, so the running service needs no internet.
ENV HF_HOME=/app/models
COPY scripts/get_models.py ./
RUN .venv/bin/python get_models.py
COPY src src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim-trixie
# Most PDFs do not carry the common fonts. Without them here, the words in a graph become empty boxes.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-liberation fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY --from=build /app/.venv /app/.venv
COPY --from=build /app/models /app/models
USER 10001:10001
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENV HF_HOME=/app/models HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 ORT_DISABLE_TELEMETRY=1 HOME=/tmp
# Gives memory back after a large document.
ENV MALLOC_ARENA_MAX=2 MALLOC_TRIM_THRESHOLD_=100000000
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=90s CMD ["python", "-c", "import json, urllib.request as u; assert json.load(u.urlopen('http://127.0.0.1:8000/health', timeout=2))['ready']"]
CMD ["uvicorn", "--factory", "editable_pdf.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
