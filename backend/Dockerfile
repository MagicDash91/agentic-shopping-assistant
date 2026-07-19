FROM python:3.12-slim

WORKDIR /app

# System deps for psycopg2 (build from source wheel fallback) and spaCy's
# compiled extensions (presidio's PII detector, backend/guardrails/pii.py).
#
# apt's default sources use plain HTTP, which has no integrity protection
# of its own -- something on this machine's network path (not the VPN;
# confirmed absent during a real build that still hit this) silently
# corrupts a fraction of the larger .deb downloads in transit, caught only
# by apt's own post-download hash check ("Hash Sum mismatch": the expected
# hash stayed identical across repeated attempts, but the received
# (corrupted) hash was different every time -- live in-transit corruption,
# not one bad cached mirror). `Acquire::Retries` doesn't help: apt doesn't
# retry on a hash-mismatch, only on connection-level failures. Switching
# every apt source to HTTPS fixes the actual mechanism: TLS's own record
# integrity check catches corrupted packets and triggers a retransmit at
# the network layer, before the corrupted bytes ever reach apt.
RUN find /etc/apt -name "*.list" -o -name "*.sources" | xargs -r sed -i 's|http://|https://|g' \
    && apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# CPU-only torch wheel first: sentence-transformers (for the RAG embedding
# fallback, backend/knowledge/embeddings.py) pulls in torch, and pip's
# default PyPI wheel bundles full CUDA support -- 700MB-2GB+ -- even though
# nothing in this deployment ever runs on a GPU. Installing the CPU wheel
# up front satisfies that dependency before requirements.txt gets to it, so
# pip doesn't download the much larger default one afterward.
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m spacy download en_core_web_sm

COPY backend/ ./backend/
COPY data/ ./data/

EXPOSE 8000

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
