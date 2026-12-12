# ==============================================================================
# FLOOD ECONOMIC COMMANDER (FEC 2.1) - DOCKER CONTAINER IMAGE
# Zero-cost cloud & local deployment packaging (Python 3.12-slim)
# ==============================================================================

FROM python:3.12-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PORT=8000

WORKDIR /app

# Install system dependencies required for LightGBM (libgomp1), OR-Tools & healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency definition
COPY requirements.txt .

# Install Python packages
RUN pip install --no-cache-dir -r requirements.txt

# Copy source tree and assets
COPY app/ ./app/
COPY ml/ ./ml/
COPY ml_registry/ ./ml_registry/
COPY data/ ./data/
COPY sample_data/ ./sample_data/
COPY docs/ ./docs/

# Create persistent storage directories
RUN mkdir -p storage/uploads/sos storage/exports

# Expose HTTP port (Render injects PORT dynamically)
EXPOSE 8000

# Health check probe
HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
    CMD sh -c 'curl -f http://localhost:${PORT:-8000}/health || exit 1'

# Launch application with single Uvicorn worker (preserves In-Memory SSE Event Bus)
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
