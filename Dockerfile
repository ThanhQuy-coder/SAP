# Multi-stage Dockerfile for SAP (Local-First Multi-App Work Platform)
# Supports:
#   - target `ci`  (default): headless ruff, mypy, pytest (>=95% crypto/db cov), and --smoke
#   - target `gui` (optional): X11/WSLg desktop execution on Linux hosts

FROM python:3.12-slim AS base

COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /uvx /usr/local/bin/

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUTF8=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    QT_QPA_PLATFORM=offscreen \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libdbus-1-3 \
    libfontconfig1 \
    libegl1 \
    libgl1 \
    libxkbcommon0 \
    libx11-6 \
    libxcb1 \
    libxcb-cursor0 \
    libxcb-icccm4 \
    libxcb-image0 \
    libxcb-keysyms1 \
    libxcb-randr0 \
    libxcb-render-util0 \
    libxcb-shape0 \
    libxcb-xfixes0 \
    libxcb-xinerama0 \
    libxcb-xkb1 \
    libxkbcommon-x11-0 \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN useradd -m -s /bin/bash sap

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --frozen --no-install-project

COPY tests ./tests
COPY packaging ./packaging
COPY docs ./docs
RUN uv sync --frozen && chown -R sap:sap /app

FROM base AS ci
USER sap
CMD ["sh", "-c", "uv run ruff check . && uv run ruff format --check . && uv run mypy src tests packaging/build.py && uv run pytest tests/unit tests/security tests/integration/test_sqlite_vault_repository.py -v --cov=src/sap/apps/vault/core/crypto --cov=src/sap/apps/vault/infrastructure/database --cov-fail-under=95 --cov-report=term-missing && uv run pytest tests/integration -v && uv run sap --smoke"]

FROM base AS gui
USER sap
ENV QT_QPA_PLATFORM=xcb
CMD ["uv", "run", "sap"]
