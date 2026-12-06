FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

ARG REPOSITORY_URL=https://github.com/pallets/click
ARG BASE_COMMIT=cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

RUN git init . \
    && git remote add origin "${REPOSITORY_URL}" \
    && git fetch --depth 1 origin "${BASE_COMMIT}" \
    && git checkout --detach FETCH_HEAD \
    && test "$(git rev-parse HEAD)" = "${BASE_COMMIT}"

RUN python -m pip install --no-cache-dir pytest==8.4.1
