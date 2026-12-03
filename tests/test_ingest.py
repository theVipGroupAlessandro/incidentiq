"""Ingestion tested without the Collector: the replay builds the OTLP request the Collector forwards, and the
ingestion code reads it back. The database part runs only with INCIDENTIQ_DB_TESTS=1."""
import os
from datetime import datetime, timezone

import pytest

from app.ingest import parse_otlp_logs, stable_log_id
from app.logs import load_logs
from app.replay import as_fresh, to_otlp

KEYS = ("log_id", "timestamp", "service", "severity", "message", "trace_id", "span_id")


def test_replay_and_ingestion_round_trip_keeps_every_field_and_drops_the_label():
    logs = load_logs()[:50]
    records = parse_otlp_logs(to_otlp(logs))
    by_id = {r["log_id"]: r for r in records}
    assert len(records) == len(logs)
    for log in logs:
        assert {k: by_id[log["log_id"]][k] for k in KEYS} == {k: log[k] for k in KEYS}
    assert all("incident_id" not in r for r in records)  # the evaluation label never travels


def test_each_service_is_a_separate_otlp_resource():
    payload = to_otlp(load_logs()[:100])
    services = [r["resource"]["attributes"][0]["value"]["stringValue"] for r in payload["resourceLogs"]]
    assert len(services) == len(set(services))


def test_records_without_an_id_get_the_same_stable_id_every_time():
    payload = to_otlp(load_logs()[:3])
    for resource in payload["resourceLogs"]:
        for record in resource["scopeLogs"][0]["logRecords"]:
            record["attributes"] = []
    first, second = parse_otlp_logs(payload), parse_otlp_logs(payload)
    assert [r["log_id"] for r in first] == [r["log_id"] for r in second]
    assert all(r["log_id"].startswith("LOG-H") for r in first)
    assert stable_log_id("a", "t", "m", "x", "y") != stable_log_id("a", "t", "m2", "x", "y")


def test_fresh_replay_has_new_ids_and_ends_now():
    now = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    fresh = as_fresh(load_logs()[:20], now=now, run="r1")
    assert max(log["timestamp"] for log in fresh) == "2026-12-02T12:00:00.000Z"
    assert not {log["log_id"] for log in fresh} & {log["log_id"] for log in load_logs()[:20]}
    assert [log["log_id"] for log in as_fresh(load_logs()[:20], now=now, run="r1")] == [l["log_id"] for l in fresh]


@pytest.mark.skipif(not os.environ.get("INCIDENTIQ_DB_TESTS"),
                    reason="needs PostgreSQL loaded with app.load_postgres (set INCIDENTIQ_DB_TESTS=1)")
def test_ingestion_is_idempotent_and_builds_groups():
    from app.db import postgres_connection
    from app.ingest import save_logs
    message = "Ingestion test: synthetic failure xyz-unique"   # a fingerprint no real log has
    logs = [{"log_id": f"LOG-TEST-{i}", "timestamp": f"2027-01-01T10:0{i}:00.000Z", "service": "payment",
             "severity": "ERROR", "message": message, "trace_id": "t", "span_id": "s"} for i in range(3)]
    logs.append({**logs[0], "log_id": "LOG-TEST-X", "service": "billing"})  # unknown service: skipped
    records = parse_otlp_logs(to_otlp(logs))
    with postgres_connection() as connection:
        try:
            first = save_logs(connection, records)
            second = save_logs(connection, records)
            (groups,) = connection.execute(
                "SELECT count(*) FROM log_groups g JOIN telemetry_events e ON e.id = g.representative_event_id "
                "WHERE e.log_id LIKE 'LOG-TEST-%'").fetchone()
        finally:
            connection.execute("DELETE FROM log_groups WHERE representative_event_id IN "
                               "(SELECT id FROM telemetry_events WHERE log_id LIKE 'LOG-TEST-%')")
            connection.execute("DELETE FROM telemetry_events WHERE log_id LIKE 'LOG-TEST-%'")
            connection.commit()
    assert first["inserted"] == 3 and first["unknown_service"] == 1
    assert second["inserted"] == 0                                    # replay: no duplicates
    assert groups == 1                                                 # three logs within minutes: one group
