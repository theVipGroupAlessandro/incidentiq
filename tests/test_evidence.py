"""Step 5 tested on the real fixture logs and corpus, with a fake embedding model and a fake graph,
so it runs without models, Neo4j or PostgreSQL. The fake graph answers from data/topology.py (tests only)."""
import hashlib
import os

import numpy as np
import pytest

from app.corpus import load_corpus
from app.evidence import MemoryLogs, PostgresLogs, build_evidence
from app.graph_local import downstream_callees, upstream_callers
from app.knowledge import MemoryKnowledge
from data.topology import CALLS, SERVICES

SCN_01 = ("2026-11-09T10:30:00Z", "2026-11-09T11:30:00Z")  # payment: database connection pool exhausted
QUESTION = "Checkout is failing and payment shows many errors. What is the likely cause?"


def fake_encode(texts):
    """Same fake model as tests/test_knowledge.py: hashed bag of words, 384 dimensions, normalized."""
    vectors = np.zeros((len(texts), 384))
    for row, text in enumerate(texts):
        for word in text.lower().replace(":", " ").replace(".", " ").split():
            vectors[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 384] += 1
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


class FakeGraph:
    def services(self):
        return list(SERVICES)

    def upstream(self, service):
        return upstream_callers(service, SERVICES, CALLS)

    def downstream(self, service):
        return downstream_callees(service, SERVICES, CALLS)

    def accepted_adrs(self, services=None):
        adrs = {d["evidence_id"]: d for d in load_corpus() if d["kind"] == "adr" and d["status"] == "accepted"}
        return sorted(e for e, d in adrs.items() if services is None or set(d["services"]) & set(services))


@pytest.fixture(scope="module")
def sources():
    return MemoryLogs(encode=fake_encode), MemoryKnowledge(load_corpus(), model_key="fake", encode=fake_encode)


def build(sources, service="payment", window=SCN_01, **kwargs):
    logs, search = sources
    start, end = window if window else (None, None)
    return build_evidence(QUESTION, service, graph=FakeGraph(), logs=logs, search=search, start=start, end=end,
                          **kwargs)


def test_scenario_cause_is_found_and_feeds_the_retriever(sources):
    package = build(sources)
    assert package.cause["service"] == "payment"
    assert "pool exhausted" in package.cause["text"]
    assert package.knowledge.incident_services == ["payment"]
    assert package.cause["text"] in package.knowledge.query_text  # query mode "both": question + cause message


def test_cause_downstream_of_the_selected_service_is_found(sources):
    package = build(sources, service="gateway")
    assert package.cause["service"] == "payment"
    assert {"order", "payment"} <= set(package.downstream)


def test_every_cited_id_must_come_from_the_package(sources):
    package = build(sources)
    k = package.knowledge
    expected = ({e["doc_id"] for e in package.timeline}
                | {d["evidence_id"] for d, _ in k.incidents} | {d["evidence_id"] for d, _ in k.adrs})
    assert package.allowed_ids == expected
    assert package.cause["doc_id"] in package.allowed_ids and "ADR-003" not in package.allowed_ids


def test_quiet_window_gives_no_cause_and_falls_back_to_the_question(sources):
    package = build(sources, window=("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"))
    assert package.timeline == [] and package.cause is None and package.symptoms == []
    assert package.knowledge.query_text == QUESTION


def test_without_a_window_the_last_hour_of_logs_is_used_and_reported(sources):
    package = build(sources, service="gateway", window=None)
    assert package.default_window
    assert package.end == "2026-11-13T11:47:03.637Z"  # latest log of gateway and the services it calls
    assert package.start == "2026-11-13T10:47:03.637Z"
    assert package.cause["service"] == "inventory"  # the most recent problem (the unknown-cause case)


def test_a_given_window_is_kept_and_not_flagged_as_default(sources):
    package = build(sources)
    assert (package.start, package.end) == SCN_01 and not package.default_window


def test_half_a_window_is_rejected(sources):
    with pytest.raises(ValueError):
        build(sources, window=(SCN_01[0], None))


@pytest.mark.parametrize("service", [None, "", "billing"])
def test_missing_or_unknown_service_is_rejected(sources, service):
    with pytest.raises(ValueError):
        build(sources, service=service)


def test_impact_logs_come_from_services_upstream_of_the_cause_and_match_the_label(sources):
    package = build(sources)  # SCN-01, service payment: gateway is upstream of payment but not a cause candidate
    assert package.affected_services["observed"] == ["gateway", "notification", "order", "payment"]  # the label
    gateway = [e for e in package.timeline if e["service"] == "gateway"]
    assert gateway and all(e["scope"] == "impact only" for e in gateway)
    assert package.cause["scope"] == "cause search"
    assert "inventory" in package.affected_services["possible"]  # upstream in the graph, no log evidence


def test_every_log_group_gets_a_similarity_to_the_question(sources):
    package = build(sources)
    assert package.timeline and all(isinstance(e["similarity"], float) for e in package.timeline)


def test_uncertainty_follows_the_zone_and_the_log_signals(sources):
    likely = build(sources, zone=(0.0, 0.0))
    assert likely.uncertainty["level"] == "likely" and not likely.insufficient_evidence
    unknown = build(sources, zone=(2.0, 2.0))
    assert unknown.uncertainty["level"] == "unknown" and unknown.insufficient_evidence
    quiet = build(sources, window=("2026-01-01T00:00:00Z", "2026-01-01T01:00:00Z"))
    assert quiet.uncertainty["level"] == "missing_context" and quiet.missing_context


def group(doc_id, service, message, first, count):
    return {"doc_id": doc_id, "evidence_id": doc_id, "kind": "log", "services": [service],
            "text": f"{service}: {message}", "first_seen": first, "last_seen": first, "count": count}


WINDOW = ("2026-11-20T10:00:00Z", "2026-11-20T11:00:00Z")


def test_isolated_cause_lowers_likely_to_possible():
    logs = MemoryLogs([group("LOG-A", "gateway", "Authentication to auth-server.example.com failed",
                             "2026-11-20T10:05:00Z", 1)], encode=fake_encode)
    search = MemoryKnowledge(load_corpus(), model_key="fake", encode=fake_encode)
    package = build_evidence(QUESTION, "gateway", graph=FakeGraph(), logs=logs, search=search,
                             start=WINDOW[0], end=WINDOW[1], zone=(0.0, 0.0))
    assert package.cause["doc_id"] == "LOG-A"
    assert package.uncertainty["level"] == "possible"
    assert any("only once" in reason for reason in package.uncertainty["reasons"])


def test_symptoms_the_cause_cannot_explain_lower_the_level_and_are_listed():
    # cause on gateway (nobody calls gateway); order waits on payment: not the cause, not depending on it
    logs = MemoryLogs([group("LOG-A", "gateway", "Authentication to auth-server.example.com failed",
                             "2026-11-20T10:05:00Z", 5),
                       group("LOG-B", "order", "Timeout calling payment after 5000 ms", "2026-11-20T10:07:00Z", 3)],
                      encode=fake_encode)
    search = MemoryKnowledge(load_corpus(), model_key="fake", encode=fake_encode)
    package = build_evidence(QUESTION, "gateway", graph=FakeGraph(), logs=logs, search=search,
                             start=WINDOW[0], end=WINDOW[1], zone=(0.0, 0.0))
    assert [e["doc_id"] for e in package.unexplained_symptoms] == ["LOG-B"]
    assert package.uncertainty["level"] == "possible"
    assert package.affected_services["observed"] == ["gateway"]


@pytest.mark.skipif(not os.environ.get("INCIDENTIQ_DB_TESTS"),
                    reason="needs PostgreSQL loaded with app.load_postgres (set INCIDENTIQ_DB_TESTS=1)")
def test_postgres_log_groups_match_the_memory_ones():
    from app.db import postgres_connection
    services = ["payment", "notification", "order", "inventory"]
    keys = ("doc_id", "services", "text", "count", "first_seen", "last_seen", "fingerprint")
    with postgres_connection() as connection:
        from_db = PostgresLogs(connection).groups(services, *SCN_01)
        latest_db = PostgresLogs(connection).latest(services)
    from_memory = MemoryLogs().groups(services, *SCN_01)
    assert from_db  # the window is not empty
    assert ([{k: g[k] for k in keys} for g in from_db]
            == [{k: g[k] for k in keys} for g in sorted(from_memory, key=lambda g: g["first_seen"])])
    assert latest_db == MemoryLogs().latest(services)


@pytest.mark.skipif(not os.environ.get("INCIDENTIQ_DB_TESTS"),
                    reason="needs PostgreSQL loaded with app.load_postgres (set INCIDENTIQ_DB_TESTS=1)")
def test_postgres_log_similarity_matches_the_memory_one():
    from app.db import postgres_connection
    from app.index_embeddings import index_model
    services = ["payment", "notification", "order", "inventory"]
    with postgres_connection() as connection:
        index_model(connection, "test-fake", fake_encode)
        try:
            groups = PostgresLogs(connection).groups(services, *SCN_01)
            from_db = PostgresLogs(connection, model_key="test-fake", encode=fake_encode).similarity(QUESTION, groups)
        finally:
            connection.execute("DELETE FROM knowledge_embeddings WHERE model = 'test-fake'")
            connection.execute("DELETE FROM event_embeddings WHERE model = 'test-fake'")
            connection.commit()
    from_memory = MemoryLogs(encode=fake_encode, model_key="test-fake").similarity(QUESTION, groups)
    assert from_db.keys() == from_memory.keys() and from_db
    assert all(abs(from_db[k] - from_memory[k]) < 1e-5 for k in from_db)


def test_a_hint_from_another_service_is_listed_among_the_reasons():
    from app.evidence import assess_uncertainty
    doc = {"evidence_id": "INC-001", "root_service": "payment"}
    cause = {"service": "inventory", "count": 5}
    result = assess_uncertainty("insufficient", cause, [], False, hint=(doc, 0.8))
    assert result["level"] == "unknown"
    assert any("another service (INC-001 on payment)" in reason for reason in result["reasons"])


def test_leave_one_out_removes_the_episode_incident_from_the_evidence(sources):
    full = build(sources, zone=(0.0, 0.0))
    first = full.knowledge.incidents[0][0]["evidence_id"]
    without = build(sources, zone=(0.0, 0.0), exclude_ids={first})
    assert first not in {d["evidence_id"] for d, _ in without.knowledge.incidents}
    assert first not in without.allowed_ids
    assert len(without.knowledge.incidents) == len(full.knowledge.incidents)  # the next one takes its place
