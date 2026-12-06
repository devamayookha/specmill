FROM python:3.12.10-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

RUN python -m pip install --no-cache-dir pytest==8.4.1

RUN mkdir -p /app/src /logs/verifier

WORKDIR /

COPY . /tests/
