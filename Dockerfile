FROM python:3.12.8-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash appuser

WORKDIR /app

COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir click jsonschema pytest

COPY src/ ./src/
COPY schema/ ./schema/
RUN pip install --no-cache-dir --no-deps .

COPY examples/ ./examples/
COPY tests/ ./tests/

USER appuser

ENTRYPOINT ["patchproof"]
CMD ["--help"]
