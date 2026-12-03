"""Replay the synthetic logs through the OpenTelemetry Collector (OTLP over HTTP, JSON).

Run from the project root (SSH tunnel open, Collector reachable at OTEL_URL, default http://localhost:4318):
    python -m app.replay                       # all logs in data/fixtures/logs.jsonl
    python -m app.replay --limit 50            # only the first 50
    python -m app.replay --fresh               # as NEW logs: new ids, timestamps moved so the last one is now
Each log becomes an OTLP log record: service.name as resource attribute, timestamp, severity, body, trace and
span ids, and its stable id as the attribute log.id (so a replay never creates duplicates). The evaluation
label incident_id is NOT sent: the system must never see it.
Replaying the fixture logs again sends logs that are already stored: they are ignored (that shows the replay
is idempotent). --fresh shows new data arriving: each log gets a new id and is shifted in time.
"""
import argparse
import hashlib
import json
import os
import urllib.request
from collections import defaultdict
from datetime import datetime, timezone

from app.config import load_env_file
from app.logs import load_logs

SEVERITY_NUMBER = {"DEBUG": 5, "INFO": 9, "WARN": 13, "ERROR": 17, "CRITICAL": 21}  # OTLP severity numbers


def otel_url():
    load_env_file()
    return os.environ.get("OTEL_URL", "http://localhost:4318")


EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def _parse(timestamp):
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00"))


def _nanos(timestamp):
    """ISO timestamp -> nanoseconds since 1970 as a string (integer arithmetic, no float rounding)."""
    delta = _parse(timestamp) - EPOCH
    return str((delta.days * 86_400 + delta.seconds) * 10**9 + delta.microseconds * 1000)


def as_fresh(logs, now=None, run=None):
    """The same logs as new ones: new stable ids for this run, timestamps shifted so the last log is `now`."""
    now = now or datetime.now(timezone.utc)
    run = run or now.strftime("%Y%m%dT%H%M%S")
    shift = now - max(_parse(log["timestamp"]) for log in logs)
    fresh = []
    for log in logs:
        moved = (_parse(log["timestamp"]) + shift).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        new_id = "LOG-R" + hashlib.sha1(f"{run}|{log['log_id']}".encode("utf-8")).hexdigest()[:12]
        fresh.append({**log, "log_id": new_id, "timestamp": moved})
    return fresh


def to_otlp(logs):
    """logs.jsonl records -> one OTLP/JSON logs request, one resource per service."""
    by_service = defaultdict(list)
    for log in logs:
        by_service[log["service"]].append({
            "timeUnixNano": _nanos(log["timestamp"]),
            "severityText": log["severity"],
            "severityNumber": SEVERITY_NUMBER.get(log["severity"], 0),
            "body": {"stringValue": log["message"]},
            "traceId": log["trace_id"],
            "spanId": log["span_id"],
            "attributes": [{"key": "log.id", "value": {"stringValue": log["log_id"]}}],
        })
    return {"resourceLogs": [
        {"resource": {"attributes": [{"key": "service.name", "value": {"stringValue": service}}]},
         "scopeLogs": [{"scope": {"name": "incidentiq.replay"}, "logRecords": records}]}
        for service, records in by_service.items()]}


def send(payload, url):
    request = urllib.request.Request(f"{url}/v1/logs", data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.status


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="replay only the first N logs")
    parser.add_argument("--batch-size", type=int, default=100)
    parser.add_argument("--fresh", action="store_true", help="send the logs as new ones (new ids, shifted to now)")
    args = parser.parse_args()
    logs = load_logs()[: args.limit] if args.limit else load_logs()
    if args.fresh:
        logs = as_fresh(logs)
    url = otel_url()
    for start in range(0, len(logs), args.batch_size):
        batch = logs[start:start + args.batch_size]
        status = send(to_otlp(batch), url)
        print(f"sent {start + len(batch)}/{len(logs)} logs to the Collector (HTTP {status})")
    print("Done. The Collector forwards them to the ingestion endpoint in batches (a few seconds); "
          "then run python -m app.index_embeddings for the new log groups.")


if __name__ == "__main__":
    main()
