# syntax=docker/dockerfile:1
FROM python:3.11-slim AS base

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./

# Install project in editable mode for the MCP server / CLI / agent
RUN pip install --no-cache-dir -e ".[dev]"

COPY . .

# ---------------------------------------------------------------------- #
# MCP Server stage
# ---------------------------------------------------------------------- #
FROM base AS mcp
CMD ["python", "-m", "mcp_server.server"]

# ---------------------------------------------------------------------- #
# Developer Agent API stage (FastAPI)
# ---------------------------------------------------------------------- #
FROM base AS api
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]

# ---------------------------------------------------------------------- #
# Django demo shop stage
# ---------------------------------------------------------------------- #
FROM python:3.11-slim AS demo

WORKDIR /demo

COPY demo/django_shop/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY demo/django_shop/ .

EXPOSE 8080
CMD ["python", "manage.py", "runserver", "0.0.0.0:8080"]
