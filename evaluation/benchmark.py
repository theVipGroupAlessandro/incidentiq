"""Retrieval benchmark on the labeled development queries (evaluation/queries.json): 28 with evidence, 28 without.

Run from the project root:  python -m evaluation.benchmark
Options: --methods bm25 minilm   (default: all)
         --graph   also run the two graph-aware modes (needs Neo4j: SSH tunnel open)
Outputs: evaluation/results/benchmark_per_query.csv and evaluation/results/benchmark_report.md

For every method and retrieval mode, each query is searched once (after one warm-up query, so the
first-call overhead is not counted) and scored with Recall@5 over distinct evidence ids.
Model loading time is not part of the latency. The held-out scenarios are never used here.
"""
import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np

from app.corpus import load_corpus
from app.embeddings import build_index, top_evidence
from app.hybrid import HybridIndex
from app.keyword import BM25Index
from app.knowledge import MemoryKnowledge, retrieve_knowledge

QUERIES_FILE = Path(__file__).parent / "queries.json"
RESULTS_DIR = Path(__file__).parent / "results"
K = 5
SEED = 0
ZONE_SD = 2  # uncertainty zone: mean of each group +/- this many standard deviations (a convention, not fitted)

# name -> function that builds the index from the documents
METHODS = {
    "bm25": lambda documents: BM25Index(documents),
    "bge-small": lambda documents: build_index(documents, "bge-small", use_query_prefix=True),
    "bge-small-noprefix": lambda documents: build_index(documents, "bge-small", use_query_prefix=False),
    "minilm": lambda documents: build_index(documents, "minilm"),
    # keyword + embedding, fused by rank (Reciprocal Rank Fusion): the "hybrid approach" of the brief
    "hybrid-minilm": lambda documents: HybridIndex(BM25Index(documents), build_index(documents, "minilm")),
    "hybrid-bge-small": lambda documents: HybridIndex(BM25Index(documents),
                                                      build_index(documents, "bge-small", use_query_prefix=True)),
}
# Fused scores only rank documents (see app/hybrid.py): no relevance zone is computed for them.
RANK_ONLY_METHODS = {"hybrid-minilm", "hybrid-bge-small"}

# How the top-5 evidence list is built:
#   global  = best 5 distinct evidence ids overall
#   by_type = best 3 incidents + best 2 ADRs (tests whether incidents crowd out the rules)
# The same two, with the graph filter of the real retriever (Neo4j): only incidents that started on the
# selected service or a service it calls, and only accepted ADRs linked to those services.
#   global+graph  = best 5 distinct evidence ids among the filtered documents
#   by_type+graph = the real retriever (app.knowledge): 3 incidents + 2 ADRs
# Queries have no time window, so there is no origin failure from the logs: the question alone is searched.
MODES = ("global", "by_type")
GRAPH_MODES = ("global+graph", "by_type+graph")


def graph_filter(graph, service):
    """Filter for documents allowed by the graph: the same rule as retrieve_knowledge without an origin failure."""
    services = {service, *graph.downstream(service)}
    adr_ids = set(graph.accepted_adrs(sorted(services)))
    return lambda d: ((d["kind"] == "incident" and d["root_service"] in services)
                      or (d["kind"] == "adr" and d["evidence_id"] in adr_ids))


def retrieve(index, query, mode, graph=None):
    """Top evidence ids with their scores for one query (a queries.json entry)."""
    text = query["question"]
    if mode == "global":
        return top_evidence(index.search(text, top_k=20), K)
    if mode == "global+graph":
        return top_evidence(index.search(text, top_k=20, where=graph_filter(graph, query["service"])), K)
    if mode == "by_type+graph":
        result = retrieve_knowledge(MemoryKnowledge.from_index(index), graph, text, service=query["service"])
        return [(doc["evidence_id"], score) for doc, score in result.incidents + result.adrs]
    incidents = top_evidence(index.search(text, top_k=10, where=lambda d: d["kind"] == "incident"), 3)
    adrs = top_evidence(index.search(text, top_k=10, where=lambda d: d["kind"] == "adr"), 2)
    return incidents + adrs


def recall_at_k(found_ids, relevant_ids):
    """Share of the relevant evidence found in the top results; None when nothing is relevant."""
    if not relevant_ids:
        return None
    return len(set(found_ids) & set(relevant_ids)) / len(relevant_ids)


def evaluate(index, queries, method, mode, graph=None):
    """One row per query: what was found, Recall@5, the best score and the latency in ms."""
    retrieve(index, queries[0], mode, graph)  # warm-up, not measured
    rows = []
    for query in queries:
        start = time.perf_counter()
        results = retrieve(index, query, mode, graph)
        latency_ms = (time.perf_counter() - start) * 1000
        found = [evidence_id for evidence_id, _ in results]
        rows.append({
            "method": method, "mode": mode, "query_id": query["id"], "type": query["type"],
            "relevant": " ".join(query["relevant"]), "found": " ".join(found),
            "recall_at_5": recall_at_k(found, query["relevant"]),
            "top_score": round(max((score for _, score in results), default=0.0), 4),
            "latency_ms": round(latency_ms, 3),
        })
    return rows


def bootstrap_mean_diff_ci(a, b, n_resamples=10_000, seed=SEED, level=0.95):
    """Paired bootstrap: resample queries with replacement, return the CI of mean(a - b)."""
    differences = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(seed)
    samples = rng.choice(differences, size=(n_resamples, len(differences)), replace=True).mean(axis=1)
    tail = (1 - level) / 2 * 100
    return float(differences.mean()), float(np.percentile(samples, tail)), float(np.percentile(samples, 100 - tail))


def summarize(rows):
    """Mean Recall@5 (overall and by query type) and latency percentiles for each method/mode."""
    summary = {}
    for key in sorted({(row["method"], row["mode"]) for row in rows}):
        group = [row for row in rows if (row["method"], row["mode"]) == key]
        answerable = [row for row in group if row["recall_at_5"] is not None]
        latencies = [row["latency_ms"] for row in group]
        by_type = {}
        for query_type in sorted({row["type"] for row in answerable}):
            values = [row["recall_at_5"] for row in answerable if row["type"] == query_type]
            by_type[query_type] = sum(values) / len(values)
        answerable_scores = [row["top_score"] for row in answerable]
        none_scores = [row["top_score"] for row in group if row["recall_at_5"] is None]
        summary[key] = {
            "recall_at_5": sum(row["recall_at_5"] for row in answerable) / len(answerable),
            "threshold": midpoint_threshold(answerable_scores, none_scores),
            "zone": uncertainty_zone(answerable_scores, none_scores),
            "by_type": by_type,
            "p50_ms": float(np.percentile(latencies, 50)),
            "p95_ms": float(np.percentile(latencies, 95)),
            "answerable_top_score_min": min(row["top_score"] for row in answerable),
            "none_top_score_max": max((row["top_score"] for row in group if row["recall_at_5"] is None),
                                      default=None),
        }
    return summary


def midpoint_threshold(answerable_scores, none_scores):
    """Threshold halfway between the mean best-score of answerable and of no-evidence queries, and its errors.

    false_known:   no-evidence queries at or above the threshold (an unrelated incident would look relevant)
    false_unknown: answerable queries below it (a relevant incident would be flagged as insufficient)
    """
    if not answerable_scores or not none_scores:
        return None
    mean_answerable, mean_none = float(np.mean(answerable_scores)), float(np.mean(none_scores))
    threshold = (mean_answerable + mean_none) / 2
    return {
        "mean_answerable": mean_answerable, "sd_answerable": float(np.std(answerable_scores, ddof=1)),
        "mean_none": mean_none, "sd_none": float(np.std(none_scores, ddof=1)),
        "threshold": threshold,
        "false_known": sum(score >= threshold for score in none_scores),
        "false_unknown": sum(score < threshold for score in answerable_scores),
    }


def uncertainty_zone(answerable_scores, none_scores, k=ZONE_SD):
    """Zone where a best score is only a "possible" explanation.

    lower = mean(answerable) - k * sd(answerable): below it the evidence is insufficient (unknown cause)
    upper = mean(no evidence) + k * sd(no evidence): at or above it the incident is a likely explanation
    If lower >= upper the two groups do not overlap at this k: there is no zone and the midpoint between
    the means is used as a single threshold.
    """
    if len(answerable_scores) < 2 or len(none_scores) < 2:
        return None
    a, n = np.asarray(answerable_scores, dtype=float), np.asarray(none_scores, dtype=float)
    lower = float(a.mean() - k * a.std(ddof=1))
    upper = float(n.mean() + k * n.std(ddof=1))
    if lower >= upper:
        lower = upper = float((a.mean() + n.mean()) / 2)
    return {
        "lower": lower, "upper": upper,
        "answerable_below": int((a < lower).sum()),                     # relevant precedent missed
        "answerable_possible": int(((a >= lower) & (a < upper)).sum()),
        "none_possible": int(((n >= lower) & (n < upper)).sum()),
        "none_above": int((n >= upper).sum()),                           # unrelated incident looks likely
    }


def paired_recalls(rows, key_a, key_b):
    """Recall@5 of two method/mode pairs on the same answerable queries, in the same order."""
    def by_query(key):
        return {row["query_id"]: row["recall_at_5"] for row in rows
                if (row["method"], row["mode"]) == key and row["recall_at_5"] is not None}
    a, b = by_query(key_a), by_query(key_b)
    shared = sorted(set(a) & set(b))
    return [a[q] for q in shared], [b[q] for q in shared]


def write_csv(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_report(rows, summary, path):
    types = sorted({row["type"] for row in rows if row["recall_at_5"] is not None})
    lines = ["# Retrieval benchmark", "",
             f"{len({row['query_id'] for row in rows})} labeled development queries, Recall@{K} over distinct evidence ids.",
             "Latency: one search including query encoding, after a warm-up query; model loading excluded.", "",
             "| Method | Mode | Recall@5 | " + " | ".join(types) + " | p50 ms | p95 ms |",
             "|---|---|---|" + "---|" * len(types) + "---|---|"]
    for (method, mode), s in summary.items():
        lines.append(f"| {method} | {mode} | {s['recall_at_5']:.3f} | "
                     + " | ".join(f"{s['by_type'].get(t, float('nan')):.3f}" for t in types)
                     + f" | {s['p50_ms']:.2f} | {s['p95_ms']:.2f} |")

    best = max(summary, key=lambda key: summary[key]["recall_at_5"])
    lines += ["", f"## Paired comparison against the best ({best[0]}, {best[1]})", "",
              "Mean difference in Recall@5 (best minus other) with a 95% paired bootstrap interval "
              "(10,000 resamples of the queries). An interval that contains 0 means the difference is not conclusive "
              "on this sample.", "", "| Other | Difference | 95% CI |", "|---|---|---|"]
    for key in summary:
        if key != best:
            mean, low, high = bootstrap_mean_diff_ci(*paired_recalls(rows, best, key))
            lines.append(f"| {key[0]} ({key[1]}) | {mean:+.3f} | [{low:+.3f}, {high:+.3f}] |")

    graph_methods = sorted({method for method, mode in summary if mode in GRAPH_MODES})
    if graph_methods:
        lines += ["", "## Graph-aware vs vector-only (same method, same top-5 rule)", "",
                  "Mean difference in Recall@5 (with graph minus without) with a 95% paired bootstrap interval.", "",
                  "| Method | Top-5 rule | Without graph | With graph | Difference | 95% CI |", "|---|---|---|---|---|---|"]
        for method in graph_methods:
            for base in MODES:
                with_graph = (method, f"{base}+graph")
                mean, low, high = bootstrap_mean_diff_ci(*paired_recalls(rows, with_graph, (method, base)))
                lines.append(f"| {method} | {base} | {summary[(method, base)]['recall_at_5']:.3f} | "
                             f"{summary[with_graph]['recall_at_5']:.3f} | {mean:+.3f} | [{low:+.3f}, {high:+.3f}] |")

    n_answerable = sum(1 for row in rows if row["recall_at_5"] is not None) // len(summary)
    n_none = len(rows) // len(summary) - n_answerable
    lines += ["", "## Scores for choosing a relevance threshold", "",
              "Best score of each query, separately for answerable and no-evidence queries. "
              "Scores are on different scales per method and must not be compared across methods. "
              "Hybrid methods are left out: their fused score only ranks documents.", "",
              "Extremes: lowest best-score of an answerable query vs highest best-score of a no-evidence query "
              "(if the second is higher, no threshold separates the two groups without errors).", "",
              "| Method | Mode | Min (answerable) | Max (no evidence) |", "|---|---|---|---|"]
    for (method, mode), s in summary.items():
        if method in RANK_ONLY_METHODS:
            continue
        lines.append(f"| {method} | {mode} | {s['answerable_top_score_min']:.3f} | {s['none_top_score_max']:.3f} |")
    lines += ["", f"Means (± standard deviation) and the threshold halfway between them, with its errors: "
              f"no-evidence queries at or above it (out of {n_none}) and answerable queries below it "
              f"(out of {n_answerable}). Chosen on the same queries it is measured on: errors are optimistic.", "",
              "| Method | Mode | Mean (answerable) | Mean (no evidence) | Midpoint threshold | "
              "No evidence above | Answerable below |", "|---|---|---|---|---|---|---|"]
    for (method, mode), s in summary.items():
        t = s["threshold"]
        if t and method not in RANK_ONLY_METHODS:
            lines.append(f"| {method} | {mode} | {t['mean_answerable']:.3f} ± {t['sd_answerable']:.3f} | "
                         f"{t['mean_none']:.3f} ± {t['sd_none']:.3f} | {t['threshold']:.3f} | "
                         f"{t['false_known']} | {t['false_unknown']} |")
    lines += ["", f"Uncertainty zone used by the system: from mean(answerable) - {ZONE_SD} SD to mean(no evidence) + "
              f"{ZONE_SD} SD. Below: insufficient evidence; inside: possible; at or above: likely. "
              "If the bounds cross, there is no zone and the midpoint between the means is used.", "",
              "| Method | Mode | Lower | Upper | Answerable below (missed) | Answerable possible | "
              "No evidence possible | No evidence above (wrong) |", "|---|---|---|---|---|---|---|---|"]
    for (method, mode), s in summary.items():
        z = s["zone"]
        if z and method not in RANK_ONLY_METHODS:
            lines.append(f"| {method} | {mode} | {z['lower']:.3f} | {z['upper']:.3f} | {z['answerable_below']} | "
                         f"{z['answerable_possible']} | {z['none_possible']} | {z['none_above']} |")

    lines += ["", "## Misses (relevant evidence not in the top 5)", ""]
    for row in rows:
        if row["recall_at_5"] is not None and row["recall_at_5"] < 1 and (row["method"], row["mode"]) == best:
            missing = set(row["relevant"].split()) - set(row["found"].split())
            lines.append(f"- {row['query_id']} ({row['type']}): missing {', '.join(sorted(missing))}; found {row['found']}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(methods, queries=None, documents=None, factories=METHODS, graph=None):
    """All methods in every mode; the graph-aware mode only when a graph is given."""
    queries = queries or json.loads(QUERIES_FILE.read_text(encoding="utf-8"))
    documents = documents or load_corpus()
    modes = MODES + (GRAPH_MODES if graph is not None else ())
    rows = []
    for method in methods:
        index = factories[method](documents)  # model loading happens here, outside the timing
        for mode in modes:
            rows += evaluate(index, queries, method, mode, graph)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--methods", nargs="*", choices=METHODS, default=list(METHODS))
    parser.add_argument("--graph", action="store_true", help="also run the graph-aware modes (needs Neo4j)")
    args = parser.parse_args()
    if args.graph:
        from app.db import neo4j_driver
        from app.graph_neo4j import Neo4jGraph
        with neo4j_driver() as driver:
            rows = run(args.methods, graph=Neo4jGraph(driver))
    else:
        rows = run(args.methods)
    summary = summarize(rows)
    write_csv(rows, RESULTS_DIR / "benchmark_per_query.csv")
    write_report(rows, summary, RESULTS_DIR / "benchmark_report.md")
    for (method, mode), s in summary.items():
        print(f"{method:<20} {mode:<8} Recall@5 {s['recall_at_5']:.3f}   p50 {s['p50_ms']:.2f} ms   p95 {s['p95_ms']:.2f} ms")
    print(f"\nDetails: {RESULTS_DIR / 'benchmark_report.md'}")


if __name__ == "__main__":
    main()
