"""Log ingestion through OpenTelemetry: OTLP/JSON log records -> normalized events and log groups in PostgreSQL.

Path:  app.replay (reads logs.jsonl) -> OpenTelemetry Collector -> app.ingest_api (/v1/logs) -> this module.
Each record keeps its timestamp, service (resource attribute service.name), severity, trace and span ids.
The message is redacted and fingerprinted with the same functions used everywhere else (app.logs).

Idempotent: every record has a stable id (the log.id attribute sent by the replay, or a hash of the record
when a live service sends none), and inserts use ON CONFLICT DO NOTHING, so replaying the same logs never
duplicates events. After inserting, the log groups of each (service, fingerprint) touched are rebuilt from
all its events, so a group is the same whether its logs arrived in one batch or in many.
Embeddings are not computed here: run `python -m app.index_embeddings` after an ingestion.
"""
import hashlib
from datetime import datetime, timedelta, timezone

from app.logs import GROUP_GAP, KEPT_SEVERITIES, fingerprint, redact


def _attributes(items):
    """OTLP key/value list -> plain dict of their string or number values."""
    values = {}
    for item in items or []:
        value = item.get("value", {})
        values[item["key"]] = next(iter(value.values()), None) if value else None
    return values


def _iso_from_nanos(nanos):
    """Integer arithmetic only: a float would lose microseconds on today's timestamps."""
    nanos = int(nanos)
    moment = datetime.fromtimestamp(nanos // 10**9, tz=timezone.utc) + timedelta(microseconds=nanos % 10**9 // 1000)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def stable_log_id(service, timestamp, message, trace_id, span_id):
    """Id for a record that carries none: the same record always gets the same id (replay-safe)."""
    digest = hashlib.sha1(f"{service}|{timestamp}|{message}|{trace_id}|{span_id}".encode("utf-8")).hexdigest()
    return f"LOG-H{digest[:12]}"


def parse_otlp_logs(payload):
    """OTLP/JSON logs request (as sent by the Collector) -> list of log dicts in the shape of logs.jsonl."""
    records = []
    for resource_logs in payload.get("resourceLogs", []):
        resource = _attributes(resource_logs.get("resource", {}).get("attributes"))
        service = resource.get("service.name")
        for scope_logs in resource_logs.get("scopeLogs", []):
            for record in scope_logs.get("logRecords", []):
                attributes = _attributes(record.get("attributes"))
                message = next(iter(record.get("body", {}).values()), "")
                timestamp = _iso_from_nanos(record.get("timeUnixNano") or record.get("observedTimeUnixNano"))
                trace_id, span_id = record.get("traceId", ""), record.get("spanId", "")
                records.append({
                    "log_id": attributes.get("log.id")
                    or stable_log_id(service, timestamp, message, trace_id, span_id),
                    "timestamp": timestamp,
                    "service": service,
                    "severity": (record.get("severityText") or "").upper(),
                    "message": message,
                    "trace_id": trace_id,
                    "span_id": span_id,
                })
    return records


def _service_ids(cursor):
    cursor.execute("SELECT name, id FROM services")
    return dict(cursor.fetchall())


def save_logs(connection, records):
    """Insert new events (duplicates ignored), then rebuild the groups they belong to.

    Returns {"received", "inserted", "groups_rebuilt", "unknown_service"}. Records of services that are not in
    the services table are skipped and counted: the service name is the key shared with Neo4j.
    """
    with connection.transaction(), connection.cursor() as cursor:
        service_ids = _service_ids(cursor)
        known = [r for r in records if r["service"] in service_ids]
        inserted, touched = 0, set()
        for r in known:
            cursor.execute(
                "INSERT INTO telemetry_events (log_id, ts, service_id, trace_id, span_id, severity, body, fingerprint) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (log_id) DO NOTHING",
                (r["log_id"], r["timestamp"], service_ids[r["service"]], r["trace_id"], r["span_id"],
                 r["severity"], redact(r["message"]), fingerprint(r["message"])))
            inserted += cursor.rowcount
            if r["severity"] in KEPT_SEVERITIES:
                touched.add((service_ids[r["service"]], fingerprint(r["message"])))
        for service_id, print_ in touched:
            rebuild_groups(cursor, service_id, print_)
    return {"received": len(records), "inserted": inserted, "groups_rebuilt": len(touched),
            "unknown_service": len(records) - len(known)}


def rebuild_groups(cursor, service_id, print_):
    """Recompute the groups of one (service, fingerprint): bursts of ERROR/CRITICAL events with gaps of at most
    GROUP_GAP, the first event of each burst being its representative (same rule as app.logs.group_logs)."""
    cursor.execute(
        "SELECT id, ts FROM telemetry_events WHERE service_id = %s AND fingerprint = %s "
        "AND severity = ANY(%s) ORDER BY ts, log_id", (service_id, print_, list(KEPT_SEVERITIES)))
    events = cursor.fetchall()
    bursts = []
    for event_id, ts in events:
        if bursts and ts - bursts[-1][-1][1] <= GROUP_GAP:
            bursts[-1].append((event_id, ts))
        else:
            bursts.append([(event_id, ts)])
    cursor.execute("DELETE FROM log_groups WHERE service_id = %s AND fingerprint = %s", (service_id, print_))
    cursor.executemany(
        "INSERT INTO log_groups (representative_event_id, service_id, fingerprint, event_count, first_seen, last_seen) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        [(burst[0][0], service_id, print_, len(burst), burst[0][1], burst[-1][1]) for burst in bursts])
