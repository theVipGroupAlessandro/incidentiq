"""Ingestion endpoint: receives OTLP/JSON logs from the OpenTelemetry Collector and stores them in PostgreSQL.

Runs in its own container next to the Collector and PostgreSQL (infra/docker-compose.yml, service "ingest"):
    uvicorn app.ingest_api:app --host 0.0.0.0 --port 8000
The Collector's otlphttp exporter posts to <endpoint>/v1/logs, with JSON encoding and no compression.
It needs only FastAPI and the PostgreSQL driver: no embedding model (run app.index_embeddings afterwards).
"""
from fastapi import FastAPI, HTTPException

from app.db import postgres_connection
from app.ingest import parse_otlp_logs, save_logs

app = FastAPI(title="IncidentIQ ingestion")


@app.get("/health")
def health():
    try:
        with postgres_connection() as connection:
            connection.execute("SELECT 1")
    except Exception as error:  # the database is the only dependency of this service
        raise HTTPException(status_code=503, detail=f"PostgreSQL not reachable: {error}")
    return {"status": "ok"}


@app.post("/v1/logs")
def receive_logs(payload: dict):
    records = parse_otlp_logs(payload)
    with postgres_connection() as connection:
        result = save_logs(connection, records)
    return result
