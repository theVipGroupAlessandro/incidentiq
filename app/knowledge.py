"""Step 4 of the investigation: retrieve past incidents and accepted ADRs for the current problem.

The graph decides WHERE to look, semantic search decides WHAT is similar:
  - incidents: only those that STARTED on the candidate service(s) (root_service), because a
    service that was merely affected saw timeouts, not the failure itself;
  - ADRs: only accepted ones that the graph links (AFFECTS) to the candidate service(s);
  - ranking: semantic similarity with the chosen embedding model (MiniLM by default),
    best 3 incidents + best 2 ADRs, so incidents cannot crowd out the rules;
  - an uncertainty zone on the best incident score (see ZONES): below it the evidence is insufficient
    (unknown cause), inside it the best incident is a possible explanation, at or above it a likely one.

Two interchangeable search backends: PostgresKnowledge (pgvector, the real system) and
MemoryKnowledge (in-memory index, for the benchmark and the tests).
"""
from dataclasses import dataclass, field

from app.embeddings import MODELS, SemanticIndex, load_encoder
from app.index_embeddings import to_pgvector

DEFAULT_MODEL = "minilm"
# Uncertainty zone per model, from the retrieval benchmark on the 56 development queries (01/12/2026):
# (mean of answerable queries - 2 SD, mean of no-evidence queries + 2 SD) of the best score.
# Scales differ per model: never share a zone. Recompute when queries or models change.
ZONES = {"minilm": (0.452, 0.531), "bge-small": (0.661, 0.732)}

# Support of the best incident for the candidate explanation
LIKELY, POSSIBLE, INSUFFICIENT = "likely", "possible", "insufficient"


def support_level(best_score, zone):
    """likely / possible / insufficient for the best incident score (None = no incident at all)."""
    lower, upper = zone
    if best_score is None or best_score < lower:
        return INSUFFICIENT
    return LIKELY if best_score >= upper else POSSIBLE


@dataclass
class KnowledgeResult:
    query_text: str
    incident_services: list
    incidents: list = field(default_factory=list)   # [(doc, score)], best first
    adrs: list = field(default_factory=list)        # [(doc, score)], best first
    widened: bool = False                            # True if the search looked beyond the failure's service
    support: str = INSUFFICIENT                      # likely / possible / insufficient: best incident of the
                                                     # failure's service vs the zone (widened incidents never count)
    hint: tuple | None = None                        # (doc, score): best incident found only by widening, on another
                                                     # service, that reaches the zone: a hint, not an explanation
    reference: dict | None = None                    # best incident of the failure's service when it reaches the zone:
                                                     # the incident the level rests on. Other incidents are labelled
                                                     # same / different type against its failure_type. None when
                                                     # the level is unknown or there is no origin failure.

    @property
    def sufficient(self):
        """insufficient_evidence is the negation: False only when no incident reaches the zone."""
        return self.support != INSUFFICIENT


def query_text(question, origin_failure, mode):
    """Text that is searched: the engineer's question, the origin failure's log message, or both."""
    message = origin_failure["text"] if origin_failure else None
    if mode == "question" or not message:
        return question
    if mode == "message":
        return message
    return f"{question} {message}"


class MemoryKnowledge:
    """Search the in-memory corpus (app.corpus) with an embedding model."""

    def __init__(self, documents, model_key=DEFAULT_MODEL, encode=None):
        prefix = MODELS[model_key]["query_prefix"] if model_key in MODELS else ""
        self.index = SemanticIndex(documents, encode or load_encoder(model_key), model_key, prefix)

    @classmethod
    def from_index(cls, index):
        """Wrap an index that is already built (SemanticIndex or BM25Index): used by the benchmark."""
        knowledge = cls.__new__(cls)
        knowledge.index = index
        return knowledge

    def search(self, text, kind, top_k, root_services=None, evidence_ids=None):
        def allowed(doc):
            return (doc["kind"] == kind
                    and (root_services is None or doc["root_service"] in root_services)
                    and (evidence_ids is None or doc["evidence_id"] in evidence_ids))
        return self.index.search(text, top_k=top_k, where=allowed)


class PostgresKnowledge:
    """Search knowledge_documents / knowledge_embeddings in PostgreSQL with pgvector (exact search)."""

    def __init__(self, connection, model_key=DEFAULT_MODEL, encode=None):
        self.connection = connection
        self.model_key = model_key
        self.encode = encode or load_encoder(model_key)
        self.prefix = MODELS[model_key]["query_prefix"] if model_key in MODELS else ""

    def search(self, text, kind, top_k, root_services=None, evidence_ids=None):
        vector = to_pgvector(self.encode([self.prefix + text])[0])
        rows = self.connection.execute(
            "SELECT d.doc_id, d.evidence_id, d.kind, d.services, d.root_service, d.failure_type, d.status, d.body, "
            "       1 - (e.embedding <=> %(vector)s::vector) AS score "
            "FROM knowledge_documents d JOIN knowledge_embeddings e ON e.doc_id = d.doc_id "
            "WHERE e.model = %(model)s AND d.kind = %(kind)s "
            "  AND (%(roots)s::text[] IS NULL OR d.root_service = ANY(%(roots)s::text[])) "
            "  AND (%(ids)s::text[] IS NULL OR d.evidence_id = ANY(%(ids)s::text[])) "
            "ORDER BY e.embedding <=> %(vector)s::vector LIMIT %(k)s",
            {"vector": vector, "model": self.model_key, "kind": kind, "k": top_k,
             "roots": list(root_services) if root_services is not None else None,
             "ids": list(evidence_ids) if evidence_ids is not None else None}).fetchall()
        keys = ("doc_id", "evidence_id", "kind", "services", "root_service", "failure_type", "status", "text")
        return [(dict(zip(keys, row[:8])), float(row[8])) for row in rows]


def best_per_evidence(results, k):
    """Keep the best-scoring document of each evidence id (an ADR has several sections), best first."""
    best = {}
    for doc, score in results:
        best.setdefault(doc["evidence_id"], (doc, score))
    return list(best.values())[:k]


def retrieve_knowledge(search, graph, question, service=None, origin_failure=None, query_mode="both",
                       zone=ZONES[DEFAULT_MODEL], k_incidents=3, k_adrs=2, exclude_ids=()):
    """Incidents and accepted ADRs for one investigation.

    search: MemoryKnowledge or PostgresKnowledge.
    graph:  object with downstream(service) -> {service: hops} and accepted_adrs(services) -> [ADR ids]
            (app.graph_neo4j.Neo4jGraph in the real system).
    service: the service the engineer selected (None = no graph filter for incidents).
    origin_failure: the origin failure from step 3 (a timeline entry), or None.
    exclude_ids: evidence ids never returned (evaluation only, leave-one-out: the record of the incident
             being investigated must not be part of its own evidence).
    """
    text = query_text(question, origin_failure, query_mode)

    # Where incidents may have started: the origin failure's service if we have one; otherwise the selected
    # service and everything it calls (where a failure can be); otherwise anywhere.
    graph_services = {service, *graph.downstream(service)} if service else None
    incident_services = {origin_failure["service"]} if origin_failure else graph_services
    widened = False

    def kept(results):
        return [(doc, score) for doc, score in results if doc["evidence_id"] not in exclude_ids]

    def find_incidents(services):
        return best_per_evidence(kept(search.search(text, "incident", 20, root_services=services)), k_incidents)

    def best(found):
        return max((score for _, score in found), default=None)

    incidents = find_incidents(incident_services)
    # Sufficiency is judged only on incidents of the origin failure's service (same rule as the evaluation labels):
    # the same failure on another service is a hint for the engineer, not a known explanation.
    support = support_level(best(incidents), zone)
    hint = None

    if origin_failure and graph_services and support == INSUFFICIENT:
        # Nothing similar on the origin failure's service: look at the other candidate services, as evidence only.
        incident_services, widened = graph_services | {origin_failure["service"]}, True
        incidents = find_incidents(incident_services)
        others = [(doc, score) for doc, score in incidents
                  if doc["root_service"] != origin_failure["service"] and support_level(score, zone) != INSUFFICIENT]
        hint = others[0] if others else None

    # Accepted ADRs linked by the graph to the services involved (all accepted ADRs if no service is known).
    adr_services = (graph_services or set()) | ({origin_failure["service"]} if origin_failure else set())
    adr_ids = graph.accepted_adrs(sorted(adr_services) if adr_services else None)
    adrs = best_per_evidence(kept(search.search(text, "adr", 20, evidence_ids=adr_ids)), k_adrs)

    return KnowledgeResult(
        query_text=text,
        incident_services=sorted(incident_services) if incident_services else [],
        incidents=incidents,
        adrs=adrs,
        widened=widened,
        support=support,
        hint=hint,
        reference=incidents[0][0] if origin_failure and support != INSUFFICIENT else None,
    )
