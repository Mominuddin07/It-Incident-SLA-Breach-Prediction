FROM python:3.12-slim

# libgomp: OpenMP runtime required by XGBoost
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml .
COPY src/ src/
COPY sql/ sql/
RUN pip install --no-cache-dir --no-deps .

ENV INCIDENTIQ_ROOT=/app \
    PYTHONUNBUFFERED=1
RUN useradd --create-home app && mkdir -p data reports artifacts dashboard/data && chown -R app /app
USER app

# Build the data and models into the image, so a single container (e.g. on Render) works on
# its own. With Docker Compose the pipeline service rebuilds them into Postgres anyway.
ENV MPLBACKEND=Agg
RUN python -m incidentiq.pipeline && rm -rf data/raw

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD curl -fs localhost:${PORT}/health || exit 1
# hosting platforms pass the port in $PORT
ENV PORT=8000
CMD ["sh", "-c", "uvicorn incidentiq.api.main:app --host 0.0.0.0 --port ${PORT}"]
