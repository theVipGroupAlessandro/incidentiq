from app.corpus import load_corpus
from app.graph_local import downstream_callees, upstream_callers
from data.topology import CALLS, SERVICES
from evaluation import benchmark


class FakeGraph:
    """The Neo4j graph answered from data/topology.py (tests only)."""
    def services(self):
        return list(SERVICES)

    def upstream(self, service):
        return upstream_callers(service, SERVICES, CALLS)

    def downstream(self, service):
        return downstream_callees(service, SERVICES, CALLS)

    def accepted_adrs(self, services=None):
        adrs = {d["evidence_id"]: d for d in load_corpus() if d["kind"] == "adr" and d["status"] == "accepted"}
        return sorted(e for e, d in adrs.items() if services is None or set(d["services"]) & set(services))


def test_recall_counts_found_relevant_evidence():
    assert benchmark.recall_at_k(["INC-001", "INC-005", "ADR-001"], ["INC-001", "INC-013", "ADR-001"]) == 2 / 3
    assert benchmark.recall_at_k(["INC-001"], []) is None  # no-evidence query: reported separately


def test_bootstrap_interval_contains_the_mean_and_is_reproducible():
    a, b = [1, 1, 0.5, 1, 0], [0.5, 1, 0.5, 0, 0]
    mean, low, high = benchmark.bootstrap_mean_diff_ci(a, b)
    assert low <= mean <= high
    assert benchmark.bootstrap_mean_diff_ci(a, b) == (mean, low, high)


def test_identical_methods_have_a_zero_difference():
    mean, low, high = benchmark.bootstrap_mean_diff_ci([1, 0.5, 0], [1, 0.5, 0])
    assert (mean, low, high) == (0.0, 0.0, 0.0)


def test_benchmark_runs_end_to_end_with_bm25_only():
    rows = benchmark.run(["bm25"])
    assert len(rows) == 56 * len(benchmark.MODES)
    summary = benchmark.summarize(rows)
    assert 0 <= summary[("bm25", "global")]["recall_at_5"] <= 1


def test_by_type_mode_returns_three_incidents_and_two_adrs():
    rows = benchmark.run(["bm25"])
    found = [row["found"].split() for row in rows if row["mode"] == "by_type"][0]
    assert [e.startswith("INC") for e in found] == [True, True, True, False, False]


def test_graph_mode_uses_the_graph_filters_and_is_reported():
    rows = benchmark.run(["bm25"], graph=FakeGraph())
    graph_rows = [row for row in rows if row["mode"] in benchmark.GRAPH_MODES]
    assert len(graph_rows) == 56 * 2
    assert all("ADR-003" not in row["found"].split() for row in graph_rows)  # superseded: never retrieved
    summary = benchmark.summarize(rows)
    assert ("bm25", "global+graph") in summary and ("bm25", "by_type+graph") in summary


def test_graph_mode_keeps_incidents_on_the_service_or_downstream():
    corpus = {d["evidence_id"]: d for d in load_corpus() if d["kind"] == "incident"}
    rows = benchmark.run(["bm25"], graph=FakeGraph())
    for row in (r for r in rows if r["mode"] in benchmark.GRAPH_MODES and r["query_id"] == "Q09"):  # gateway: calls everything
        assert row["found"]
    for row in (r for r in rows if r["mode"] in benchmark.GRAPH_MODES and r["query_id"] == "Q05"):  # notification
        allowed = {"notification", *downstream_callees("notification", SERVICES, CALLS)}
        assert all(corpus[e]["root_service"] in allowed for e in row["found"].split() if e.startswith("INC"))


def test_midpoint_threshold_sits_between_the_means_and_counts_errors():
    t = benchmark.midpoint_threshold([0.6, 0.7, 0.45], [0.3, 0.4, 0.55])
    assert abs(t["threshold"] - (0.5833333 + 0.4166667) / 2) < 1e-6
    assert t["false_known"] == 1      # 0.55 is above 0.5
    assert t["false_unknown"] == 1    # 0.45 is below 0.5
    assert benchmark.midpoint_threshold([0.6], []) is None


def test_uncertainty_zone_uses_two_standard_deviations_and_counts_each_side():
    answerable, none = [0.60, 0.65, 0.70, 0.75, 0.48], [0.30, 0.35, 0.40, 0.45, 0.55]
    z = benchmark.uncertainty_zone(answerable, none)
    assert z["lower"] < z["upper"]
    assert z["answerable_below"] + z["answerable_possible"] <= len(answerable)
    assert z["none_possible"] + z["none_above"] <= len(none)


def test_uncertainty_zone_collapses_to_the_midpoint_when_groups_do_not_overlap():
    z = benchmark.uncertainty_zone([0.90, 0.91, 0.92], [0.10, 0.11, 0.12])
    assert z["lower"] == z["upper"] == (0.91 + 0.11) / 2
    assert z["answerable_possible"] == z["none_possible"] == 0
