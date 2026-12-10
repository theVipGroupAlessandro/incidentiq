"""Step 4 tested on the real corpus with a tiny fake embedding model and a fake graph,
so it runs without models, Neo4j or PostgreSQL."""
import hashlib
import os

import numpy as np
import pytest

from app.corpus import load_corpus
from app.knowledge import MemoryKnowledge, PostgresKnowledge, query_text, retrieve_knowledge, support_level


def fake_encode(texts):
    """Bag of words hashed into 384 dimensions (the size the database expects), normalized: similar wording -> similar vectors."""
    vectors = np.zeros((len(texts), 384))
    for row, text in enumerate(texts):
        for word in text.lower().replace(":", " ").replace(".", " ").split():
            vectors[row, int(hashlib.md5(word.encode()).hexdigest(), 16) % 384] += 1
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return vectors / np.where(norms == 0, 1, norms)


class FakeGraph:
    """Same answers as the real topology for the services used below; accepted ADRs from the corpus."""
    DOWNSTREAM = {"gateway": {"inventory": 1, "order": 1, "notification": 2, "payment": 2},
                  "order": {"inventory": 1, "notification": 1, "payment": 1},
                  "payment": {"notification": 1, "order": 2, "inventory": 3}}

    def downstream(self, service):
        return self.DOWNSTREAM.get(service, {})

    def accepted_adrs(self, services=None):
        adrs = {d["evidence_id"]: d for d in load_corpus() if d["kind"] == "adr" and d["status"] == "accepted"}
        return sorted(e for e, d in adrs.items() if services is None or set(d["services"]) & set(services))


FAILURE = {"service": "payment",
           "text": "payment: Database connection pool exhausted (50/50 connections in use)"}


@pytest.fixture(scope="module")
def search():
    return MemoryKnowledge(load_corpus(), model_key="fake", encode=fake_encode)


def test_query_text_modes():
    assert query_text("Checkout fails", FAILURE, "question") == "Checkout fails"
    assert query_text("Checkout fails", FAILURE, "message") == FAILURE["text"]
    assert query_text("Checkout fails", FAILURE, "both") == "Checkout fails " + FAILURE["text"]
    assert query_text("Checkout fails", None, "message") == "Checkout fails"  # no failure: fall back to the question


def test_incidents_come_only_from_the_failure_service(search):
    result = retrieve_knowledge(search, FakeGraph(), "Checkout fails", service="gateway",
                                origin_failure=FAILURE, zone=(0.0, 0.0))
    assert result.incident_services == ["payment"]
    assert all(doc["root_service"] == "payment" for doc, _ in result.incidents)
    assert result.incidents[0][0]["evidence_id"] in {"INC-001", "INC-013"}  # the two pool exhaustions on payment


def test_adrs_are_accepted_and_superseded_ones_never_appear(search):
    result = retrieve_knowledge(search, FakeGraph(), "How much memory should order get?", service="order",
                                zone=(0.0, 0.0))
    ids = [doc["evidence_id"] for doc, _ in result.adrs]
    assert len(ids) == 2 and "ADR-003" not in ids


def test_without_a_failure_incidents_come_from_the_selected_service_and_its_callees(search):
    result = retrieve_knowledge(search, FakeGraph(), "Order reports timeouts calling payment", service="order",
                                zone=(0.0, 0.0))
    assert result.incident_services == ["inventory", "notification", "order", "payment"]


def test_search_widens_and_flags_insufficient_evidence_when_nothing_is_similar(search):
    result = retrieve_knowledge(search, FakeGraph(), "Checkout fails", service="gateway", origin_failure=FAILURE,
                                zone=(2.0, 2.0))  # unreachable zone
    assert result.widened and not result.sufficient and result.support == "insufficient"
    assert set(result.incident_services) == {"gateway", "inventory", "order", "notification", "payment"}


@pytest.mark.skipif(not os.environ.get("INCIDENTIQ_DB_TESTS"), reason="needs PostgreSQL (set INCIDENTIQ_DB_TESTS=1)")
def test_postgres_backend_matches_the_memory_backend():
    from app.db import postgres_connection
    from app.index_embeddings import index_model
    with postgres_connection() as connection:
        index_model(connection, "test-fake", fake_encode)
        try:
            database = PostgresKnowledge(connection, model_key="test-fake", encode=fake_encode)
            memory = MemoryKnowledge(load_corpus(), model_key="test-fake", encode=fake_encode)
            for kind, kwargs in (("incident", {"root_services": ["payment"]}), ("adr", {"evidence_ids": ["ADR-001"]})):
                from_db = [doc["doc_id"] for doc, _ in database.search(FAILURE["text"], kind, 5, **kwargs)]
                from_memory = [doc["doc_id"] for doc, _ in memory.search(FAILURE["text"], kind, 5, **kwargs)]
                assert from_db == from_memory
        finally:
            connection.execute("DELETE FROM knowledge_embeddings WHERE model = 'test-fake'")
            connection.execute("DELETE FROM event_embeddings WHERE model = 'test-fake'")
            connection.commit()


def test_support_level_follows_the_uncertainty_zone():
    zone = (0.456, 0.531)
    assert support_level(0.40, zone) == "insufficient"
    assert support_level(0.456, zone) == "possible"   # the lower bound is inside the zone
    assert support_level(0.50, zone) == "possible"
    assert support_level(0.531, zone) == "likely"     # the upper bound already counts as likely
    assert support_level(None, zone) == "insufficient"


def test_result_reports_the_support_of_the_best_incident(search):
    likely = retrieve_knowledge(search, FakeGraph(), "Checkout fails", service="gateway",
                                origin_failure=FAILURE, zone=(0.0, 0.0))
    possible = retrieve_knowledge(search, FakeGraph(), "Checkout fails", service="gateway",
                                  origin_failure=FAILURE, zone=(0.0, 2.0))
    assert likely.support == "likely" and likely.sufficient and not likely.widened
    assert possible.support == "possible" and possible.sufficient and not possible.widened
    # The reference is the best incident of the failure's service, the one the level rests on.
    assert likely.reference is likely.incidents[0][0] and possible.reference is possible.incidents[0][0]


class StubSearch:
    """Fixed results: one weak incident on inventory, a strong one on payment found only by widening."""
    INVENTORY = {"doc_id": "INC-015", "evidence_id": "INC-015", "kind": "incident", "root_service": "inventory"}
    PAYMENT = {"doc_id": "INC-001", "evidence_id": "INC-001", "kind": "incident", "root_service": "payment"}

    def search(self, text, kind, top_k, root_services=None, evidence_ids=None):
        if kind == "adr":
            return []
        if root_services == {"inventory"}:
            return [(self.INVENTORY, 0.30)]
        return [(self.PAYMENT, 0.80), (self.INVENTORY, 0.30)]


def test_widened_incidents_are_evidence_and_a_hint_but_never_make_the_evidence_sufficient():
    origin_failure = {"service": "inventory", "text": "inventory: Database connection pool exhausted"}
    result = retrieve_knowledge(StubSearch(), FakeGraph(), "Stock checks fail", service="gateway",
                                origin_failure=origin_failure, zone=(0.452, 0.531))
    assert result.widened and [doc["evidence_id"] for doc, _ in result.incidents] == ["INC-001", "INC-015"]
    assert result.support == "insufficient" and not result.sufficient
    assert result.hint[0]["evidence_id"] == "INC-001"
    assert result.reference is None  # unknown: no reference, even though a hint exists on another service
