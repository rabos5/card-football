# Build for the CPU the Fargate task will use, e.g.:
#   docker build --platform linux/arm64 -t family-cards .   (Graviton)
#   docker build --platform linux/amd64 -t family-cards .   (x86)
# The Tailwind binary is picked by scripts/build_css.sh from the build arch,
# so it always matches --platform.

# ---- Stage 1: build the CSS with the Tailwind standalone CLI ----
FROM debian:bookworm-slim AS css
ARG TAILWIND_VERSION=v4.3.5
ARG DAISYUI_VERSION=v5.8.3
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates bash \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /build
COPY scripts/build_css.sh scripts/build_css.sh
COPY static/ static/
RUN TAILWIND_VERSION=$TAILWIND_VERSION DAISYUI_VERSION=$DAISYUI_VERSION \
    ./scripts/build_css.sh

# ---- Stage 2: runtime ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /srv

# Poetry lives in a throwaway venv; the app's dependencies are installed
# system-wide (no virtualenv inside the container).
COPY pyproject.toml poetry.lock ./
RUN python -m venv /opt/poetry \
    && /opt/poetry/bin/pip install --no-cache-dir "poetry==2.1.1" \
    && /opt/poetry/bin/poetry config virtualenvs.create false \
    && /opt/poetry/bin/poetry install --only main --no-root --no-interaction \
    && rm -rf /opt/poetry /root/.cache

COPY app/ app/
COPY static/index.html static/
COPY static/js/ static/js/
COPY --from=css /build/static/css/app.css static/css/app.css

RUN useradd --system --uid 10001 --no-create-home cards
USER cards

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"

# One worker only: game state is in memory.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
