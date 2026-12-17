FROM python:3.12.8-slim-bookworm

RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash verifier

WORKDIR /workspace
RUN pip install --no-cache-dir pytest==8.3.4

COPY repo/ /workspace/
RUN git init -q     && git config user.name verifier     && git config user.email verifier@patchproof.local     && git add .     && git commit -q -m "base"     && chown -R verifier:verifier /workspace

USER verifier
