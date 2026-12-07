"""Step 5 of the investigation: the evidence package given to the language model.

For one question it runs steps 2-4 in order:
  2. graph:     services the selected one calls (where the cause may be) and its callers (who is affected);
  3. logs:      timeline of those services in the time window, candidate root cause; then the logs of the
                services upstream of the cause, as evidence of the impact only (never as a cause);
  4. retriever: similar past incidents and accepted ADRs (app.knowledge).
Then it adds what the language model should not have to work out by itself:
  - the semantic similarity of each log group to the question (evidence and ranking only);
  - the affected services: observed (with log evidence) and possible (graph only, not confirmed);
  - the uncertainty level with its reasons, computed by the code.
The package is plain data, not prompt text: it can be tested and measured without a language model.
`allowed_ids` lists every evidence id the model may cite; any other id in an answer is rejected (step 6).

Run from the project root (SSH tunnel open):
  python -m app.evidence --scenario SCN-01
  python -m app.evidence --question "Checkout is failing" --service gateway
      --start 2026-11-09T10:30:00Z --end 2026-11-09T11:30:00Z
Without --start/--end the window is the hour ending with the latest log of the services searched
(the engineer usually asks about a problem in progress); the window used is always reported.
"""
import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.embeddings import MODELS
from app.index_embeddings import to_pgvector
from app.knowledge import (DEFAULT_MODEL, INSUFFICIENT, LIKELY, POSSIBLE, ZONES, KnowledgeResult,
                           PostgresKnowledge, retrieve_knowledge)
from app.logs import log_documents
from app.timeline import build_timeline, candidate_cause, consistent_symptoms

SCENARIOS_FILE = Path(__file__).parent.parent / "evaluation" / "scenarios.json"
DEFAULT_WINDOW = timedelta(hours=1)

# Uncertainty levels, most confident first. "unknown" = no known explanation (insufficient evidence);
# "missing_context" = no own error in the logs of the window, so there is no candidate cause at all.
UNKNOWN, MISSING_CONTEXT = "unknown", "missing_context"
LEVEL_FROM_SUPPORT = {LIKELY: LIKELY, POSSIBLE: POSSIBLE, INSUFFICIENT: UNKNOWN}


def _prefix(model_key):
    return MODELS[model_key]["query_prefix"] if model_key in MODELS else ""


class MemoryLogs:
    """Log groups built from the fixture file (app.logs.log_documents), for tests and the benchmark."""

    def __init__(self, groups=None, encode=None, model_key=DEFAULT_MODEL):
        self.all_groups = log_documents() if groups is None else groups
        self.encode, self.prefix = encode, _prefix(model_key)

    def groups(self, services, start, end):
        return [g for g in self.all_groups
                if g["services"][0] in services and g["first_seen"] <= end and g["last_seen"] >= start]

    def latest(self, services):
        """Time of the most recent log of these services, or None if they have no logs."""
        return max((g["last_seen"] for g in self.all_groups if g["services"][0] in services), default=None)

    def similarity(self, question, groups):
        """Cosine similarity of the question to each group's text: {doc_id: score}."""
        if not groups or self.encode is None:
            return {}
        vectors = self.encode([g["text"] for g in groups])
        query = self.encode([self.prefix + question])[0]
        return {g["doc_id"]: float(vector @ query) for g, vector in zip(groups, vectors)}


def _iso(moment):
    """Same text format as the fixture timestamps (UTC, milliseconds, 'Z'), so both sources compare alike."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class PostgresLogs:
    """Log groups from the log_groups table (loaded by app.load_postgres), same shape as MemoryLogs.
    Similarity uses the group vectors already stored by app.index_embeddings (event_embeddings)."""

    def __init__(self, connection, model_key=DEFAULT_MODEL, encode=None):
        self.connection, self.model_key, self.encode, self.prefix = connection, model_key, encode, _prefix(model_key)

    def groups(self, services, start, end):
        rows = self.connection.execute(
            "SELECT e.log_id, s.name, e.body, g.event_count, g.first_seen, g.last_seen, g.fingerprint "
            "FROM log_groups g "
            "JOIN services s ON s.id = g.service_id "
            "JOIN telemetry_events e ON e.id = g.representative_event_id "
            "WHERE s.name = ANY(%(services)s::text[]) "
            "  AND g.first_seen <= %(end)s::timestamptz AND g.last_seen >= %(start)s::timestamptz "
            "ORDER BY g.first_seen",
            {"services": list(services), "start": start, "end": end}).fetchall()
        return [{"doc_id": log_id, "evidence_id": log_id, "kind": "log", "services": [service],
                 "text": f"{service}: {body}", "count": count, "first_seen": _iso(first), "last_seen": _iso(last),
                 "fingerprint": fp}
                for log_id, service, body, count, first, last, fp in rows]

    def latest(self, services):
        """Time of the most recent log of these services, or None if they have no logs."""
        (last,) = self.connection.execute(
            "SELECT max(g.last_seen) FROM log_groups g JOIN services s ON s.id = g.service_id "
            "WHERE s.name = ANY(%(services)s::text[])", {"services": list(services)}).fetchone()
        return _iso(last) if last else None

    def similarity(self, question, groups):
        """Cosine similarity of the question to each group's stored vector: {doc_id: score}."""
        if not groups or self.encode is None:
            return {}
        vector = to_pgvector(self.encode([self.prefix + question])[0])
        rows = self.connection.execute(
            "SELECT e.log_id, 1 - (ee.embedding <=> %(vector)s::vector) "
            "FROM telemetry_events e JOIN event_embeddings ee ON ee.event_id = e.id AND ee.model = %(model)s "
            "WHERE e.log_id = ANY(%(ids)s::text[])",
            {"vector": vector, "model": self.model_key, "ids": [g["doc_id"] for g in groups]}).fetchall()
        return {log_id: float(score) for log_id, score in rows}


def default_window(logs, services, length=DEFAULT_WINDOW):
    """The `length` of time ending with the latest log of `services`; (None, None) if there are no logs."""
    end = logs.latest(services)
    if end is None:
        return None, None
    start = datetime.fromisoformat(end.replace("Z", "+00:00")) - length
    return _iso(start), end


def assess_uncertainty(support, cause, unexplained, window_is_default, hint=None, reference=None):
    """Uncertainty level computed by the code, with the reasons the language model will put into words.

    Base: the support of the best past incident (likely / possible / unknown, from the uncertainty zone).
    An isolated cause or symptoms the cause does not explain lower "likely" to "possible"; they never lower
    to "unknown", which is kept for "no known explanation". No candidate cause at all: missing context.
    """
    reasons = []
    if window_is_default:
        reasons.append("no time window was given: the last hour of logs was used")
    if cause is None:
        return {"level": MISSING_CONTEXT, "reasons": ["no own error in the logs of the window"] + reasons}

    level = LEVEL_FROM_SUPPORT[support]
    precedent = (f" ({reference['evidence_id']}, {reference.get('failure_type')} on {cause['service']})"
                 if reference else "")
    reasons.insert(0, {LIKELY: f"a similar past incident was found on the same service{precedent}",
                       POSSIBLE: f"the most similar past incident is only partly similar{precedent}",
                       UNKNOWN: "no similar past incident: the cause is not explained by known precedents"}[level])
    if hint:
        doc, _ = hint
        reasons.append(f"a similar failure happened on another service ({doc['evidence_id']} on {doc['root_service']}): "
                       "a hint where to look, not a known explanation")
    if cause["count"] < 2:
        reasons.append("the candidate cause occurred only once, so it may be noise")
    if unexplained:
        reasons.append(f"{len(unexplained)} symptom(s) are not explained by the candidate cause "
                       "(the cause may be wrong, or there may be a second problem)")
    if level == LIKELY and (cause["count"] < 2 or unexplained):
        level = POSSIBLE
    return {"level": level, "reasons": reasons}


@dataclass
class EvidencePackage:
    question: str
    service: str
    start: str | None           # window actually searched (None only if the services have no logs at all)
    end: str | None
    default_window: bool        # True when the engineer gave no window
    upstream: dict              # callers of the selected service: who may be affected {service: hops}
    downstream: dict            # services it calls: where the cause may be {service: hops}
    timeline: list              # log groups, oldest first: label own / waiting, scope, similarity to the question
    cause: dict | None          # candidate root cause (a timeline entry), None if no own error
    symptoms: list              # waiting entries the candidate cause explains
    unexplained_symptoms: list  # waiting entries it does not explain
    affected_services: dict     # {"observed": [...] with log evidence, "possible": [...] from the graph only}
    knowledge: KnowledgeResult  # incidents and ADRs from the retriever, with their support level
    uncertainty: dict           # {"level": likely / possible / unknown / missing_context, "reasons": [...]}

    @property
    def insufficient_evidence(self):
        """True when no past incident reaches the uncertainty zone (ADRs do not count)."""
        return not self.knowledge.sufficient

    @property
    def missing_context(self):
        return self.cause is None

    @property
    def allowed_ids(self):
        """Every evidence id the language model may cite."""
        return ({entry["doc_id"] for entry in self.timeline}
                | {doc["evidence_id"] for doc, _ in self.knowledge.incidents + self.knowledge.adrs})


def build_evidence(question, service, graph, logs, search, start=None, end=None, query_mode="both",
                   zone=ZONES[DEFAULT_MODEL], k_incidents=3, k_adrs=2, exclude_ids=()):
    """Run steps 2-4 for one question and return the evidence package.

    graph:  Neo4jGraph (services, upstream, downstream, accepted_adrs).
    logs:   PostgresLogs or MemoryLogs.
    search: PostgresKnowledge or MemoryKnowledge.
    service: the service the engineer selected (required, must exist in the graph).
    start, end: the time window (ISO strings), both or neither; without them, see default_window.
    exclude_ids: incident/ADR ids left out of the evidence (evaluation only, leave-one-out).
    """
    all_services = graph.services()
    if not service:
        raise ValueError("A service must be selected")
    if service not in all_services:
        raise ValueError(f"Unknown service: {service!r}")

    # Step 2: where to look for the cause: the selected service and everything it calls.
    upstream = graph.upstream(service)
    downstream = graph.downstream(service)
    candidates = [service, *downstream]

    if (start is None) != (end is None):
        raise ValueError("Give both start and end of the window, or neither")
    is_default = start is None
    if is_default:
        start, end = default_window(logs, candidates)

    # Step 3: timeline of the candidate services and the candidate cause (chosen among them only).
    groups = logs.groups(candidates, start, end) if start else []
    cause = candidate_cause(build_timeline(groups, candidates, start, end, all_services))

    # Impact: the services upstream of the cause are affected by it; their logs are evidence of the impact.
    upstream_of_cause = graph.upstream(cause["service"]) if cause else {}
    impact_only = [s for s in upstream_of_cause if s not in candidates]
    if impact_only and start:
        groups += logs.groups(impact_only, start, end)
    timeline = build_timeline(groups, candidates + impact_only, start, end, all_services) if start else []
    for entry in timeline:
        entry["scope"] = "cause search" if entry["service"] in candidates else "impact only"
    if cause:
        cause = next(entry for entry in timeline if entry["doc_id"] == cause["doc_id"])

    symptoms = consistent_symptoms(timeline, cause, upstream_of_cause) if cause else []
    unexplained = [entry for entry in timeline
                   if cause and entry["kind"] == "waiting" and entry not in symptoms]
    observed = sorted({cause["service"], *(entry["service"] for entry in symptoms)}) if cause else []
    affected = {"observed": observed, "possible": sorted(set(upstream_of_cause) - set(observed))}

    # Semantic similarity of each log group to the question: evidence and ranking, not the cause.
    scores = logs.similarity(question, timeline)
    for entry in timeline:
        entry["similarity"] = scores.get(entry["doc_id"])

    # Step 4: similar incidents and accepted ADRs.
    knowledge = retrieve_knowledge(search, graph, question, service=service, cause=cause, query_mode=query_mode,
                                   zone=zone, k_incidents=k_incidents, k_adrs=k_adrs, exclude_ids=exclude_ids)
    uncertainty = assess_uncertainty(knowledge.support, cause, unexplained, is_default, knowledge.hint,
                                     knowledge.reference)

    return EvidencePackage(question, service, start, end, is_default, upstream, downstream, timeline, cause,
                           symptoms, unexplained, affected, knowledge, uncertainty)


def print_package(package):
    print(f"Question: {package.question}")
    window = f"{package.start} -> {package.end}" if package.start else "no logs for these services"
    print(f"Service:  {package.service}   window {window}{'  (default: last hour of logs)' if package.default_window else ''}")
    print(f"Graph:    upstream {package.upstream}   downstream {package.downstream}\n")
    print(f"Timeline ({len(package.timeline)} log groups; * = candidate cause, sim = similarity to the question):")
    for entry in package.timeline:
        mark = "*" if entry is package.cause else " "
        sim = f"{entry['similarity']:.2f}" if entry.get("similarity") is not None else "  - "
        print(f" {mark} {entry['first_seen'][11:19]}  {entry['kind']:<7} {entry['scope']:<12} x{entry['count']:<3} "
              f"sim {sim}  {entry['doc_id']:<9} {entry['text'][:55]}")
    print(f"\nCandidate cause: {package.cause['doc_id'] + '  ' + package.cause['text'] if package.cause else 'none'}")
    print(f"Explained symptoms: {[e['doc_id'] for e in package.symptoms]}   "
          f"not explained: {[e['doc_id'] for e in package.unexplained_symptoms]}")
    print(f"Affected services: observed {package.affected_services['observed']}   "
          f"possible (graph only) {package.affected_services['possible']}")
    k = package.knowledge
    print(f"\nIncidents (started on {k.incident_services}{', widened' if k.widened else ''}):")
    for doc, score in k.incidents:
        print(f"  {score:.3f}  {doc['evidence_id']:<8} {doc['text'][:70]}")
    print("ADRs (accepted, linked by the graph):")
    for doc, score in k.adrs:
        print(f"  {score:.3f}  {doc['doc_id']:<20} {doc['text'][:60]}")
    print(f"\nUncertainty: {package.uncertainty['level']}")
    for reason in package.uncertainty["reasons"]:
        print(f"  - {reason}")
    print(f"insufficient_evidence: {package.insufficient_evidence}   missing_context: {package.missing_context}")
    print(f"Allowed ids: {sorted(package.allowed_ids)}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", help="take question, service and window from evaluation/scenarios.json")
    parser.add_argument("--question")
    parser.add_argument("--service", help="required with --question")
    parser.add_argument("--start", help="window start, e.g. 2026-11-09T10:30:00Z (optional, with --end)")
    parser.add_argument("--end", help="window end (optional, with --start)")
    parser.add_argument("--query-mode", choices=["question", "message", "both"], default="both")
    parser.add_argument("--exclude", nargs="*", default=[],
                        help="evaluation only: incident/ADR ids to leave out, e.g. the episode's own incident")
    args = parser.parse_args()

    if args.scenario:
        scenarios = {s["id"]: s for s in json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))}
        scenario = scenarios[args.scenario]
        question, service = scenario["question"], scenario["service"]
        start, end = scenario["window"]["start"], scenario["window"]["end"]
    elif args.question and args.service:
        question, service, start, end = args.question, args.service, args.start, args.end
    else:
        parser.error("give --scenario, or --question with --service")

    from app.db import neo4j_driver, postgres_connection
    from app.embeddings import load_encoder
    from app.graph_neo4j import Neo4jGraph

    encode = load_encoder(DEFAULT_MODEL)  # loaded once, shared by the log and the knowledge search
    with postgres_connection() as connection, neo4j_driver() as driver:
        package = build_evidence(question, service, graph=Neo4jGraph(driver),
                                 logs=PostgresLogs(connection, encode=encode),
                                 search=PostgresKnowledge(connection, encode=encode), start=start, end=end,
                                 query_mode=args.query_mode, exclude_ids=set(args.exclude))
        print_package(package)


if __name__ == "__main__":
    main()
