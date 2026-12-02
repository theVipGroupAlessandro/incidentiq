"""Reciprocal Rank Fusion tested with two tiny fake rankings, then end to end with the real corpus."""
from app.corpus import load_corpus
from app.embeddings import SemanticIndex
from app.hybrid import RRF_K, HybridIndex
from app.keyword import BM25Index
from evaluation import benchmark
from tests.test_knowledge import fake_encode


class FixedIndex:
    """Returns a fixed ranking, whatever the query (respecting the filter)."""
    def __init__(self, documents, order, model_key="fixed"):
        self.documents, self.model_key = documents, model_key
        self.order = [next(d for d in documents if d["doc_id"] == i) for i in order]

    def search(self, query, top_k=5, where=None):
        found = [d for d in self.order if where is None or where(d)]
        return [(d, 1.0) for d in found[:top_k]]


DOCS = [{"doc_id": x, "kind": "incident"} for x in ("A", "B", "C", "D")]


def test_documents_high_in_both_rankings_come_first():
    hybrid = HybridIndex(FixedIndex(DOCS, ["A", "B", "C", "D"]), FixedIndex(DOCS, ["B", "A", "D", "C"]))
    ranked = [doc["doc_id"] for doc, _ in hybrid.search("q", top_k=4)]
    assert set(ranked[:2]) == {"A", "B"} and set(ranked[2:]) == {"C", "D"}


def test_fused_score_is_the_sum_of_reciprocal_ranks():
    hybrid = HybridIndex(FixedIndex(DOCS, ["A", "B", "C", "D"]), FixedIndex(DOCS, ["C", "A", "B", "D"]))
    scores = {doc["doc_id"]: score for doc, score in hybrid.search("q", top_k=4)}
    assert abs(scores["A"] - (1 / (RRF_K + 1) + 1 / (RRF_K + 2))) < 1e-12


def test_filter_applies_to_both_rankings():
    hybrid = HybridIndex(FixedIndex(DOCS, ["A", "B", "C", "D"]), FixedIndex(DOCS, ["D", "C", "B", "A"]))
    ranked = [doc["doc_id"] for doc, _ in hybrid.search("q", top_k=4, where=lambda d: d["doc_id"] in {"B", "C"})]
    assert sorted(ranked) == ["B", "C"]


def test_hybrid_runs_in_the_benchmark_and_is_left_out_of_the_threshold_tables(tmp_path):
    documents = load_corpus()
    factories = {"hybrid-minilm": lambda docs: HybridIndex(BM25Index(docs), SemanticIndex(docs, fake_encode, "fake"))}
    rows = benchmark.run(["hybrid-minilm"], documents=documents, factories=factories)
    summary = benchmark.summarize(rows)
    assert 0 <= summary[("hybrid-minilm", "by_type")]["recall_at_5"] <= 1
    report = tmp_path / "report.md"
    benchmark.write_report(rows, summary, report)
    threshold_part = report.read_text().split("## Scores for choosing a relevance threshold")[1]
    assert "hybrid-minilm" not in threshold_part.split("## Misses")[0]
