# Retrieval benchmark

56 labeled development queries, Recall@5 over distinct evidence ids.
Latency: one search including query encoding, after a warm-up query; model loading excluded.

| Method | Mode | Recall@5 | failure | rule | symptom | trigger | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| bge-small | by_type | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 34.22 | 39.90 |
| bge-small | by_type+graph | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 123.65 | 230.81 |
| bge-small | global | 0.786 | 0.729 | 1.000 | 0.617 | 0.929 | 14.57 | 19.45 |
| bge-small | global+graph | 0.798 | 0.750 | 1.000 | 0.617 | 0.929 | 111.13 | 214.77 |
| bge-small-noprefix | by_type | 0.950 | 0.969 | 1.000 | 0.700 | 1.000 | 87.10 | 123.89 |
| bge-small-noprefix | by_type+graph | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 186.77 | 217.84 |
| bge-small-noprefix | global | 0.751 | 0.667 | 1.000 | 0.617 | 0.929 | 45.85 | 56.08 |
| bge-small-noprefix | global+graph | 0.763 | 0.688 | 1.000 | 0.617 | 0.929 | 144.50 | 309.26 |
| bm25 | by_type | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 0.06 | 0.11 |
| bm25 | by_type+graph | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 98.02 | 129.31 |
| bm25 | global | 0.910 | 0.854 | 1.000 | 0.933 | 1.000 | 0.04 | 0.04 |
| bm25 | global+graph | 0.933 | 0.896 | 1.000 | 0.933 | 1.000 | 99.19 | 241.41 |
| hybrid-bge-small | by_type | 0.920 | 0.917 | 1.000 | 0.700 | 1.000 | 124.87 | 130.57 |
| hybrid-bge-small | by_type+graph | 0.938 | 0.948 | 1.000 | 0.700 | 1.000 | 224.75 | 286.57 |
| hybrid-bge-small | global | 0.861 | 0.812 | 1.000 | 0.700 | 1.000 | 62.09 | 67.32 |
| hybrid-bge-small | global+graph | 0.873 | 0.833 | 1.000 | 0.700 | 1.000 | 160.55 | 224.35 |
| hybrid-minilm | by_type | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 47.55 | 57.38 |
| hybrid-minilm | by_type+graph | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 144.55 | 175.60 |
| hybrid-minilm | global | 0.868 | 0.812 | 1.000 | 0.767 | 1.000 | 25.17 | 34.03 |
| hybrid-minilm | global+graph | 0.880 | 0.833 | 1.000 | 0.767 | 1.000 | 130.93 | 312.70 |
| minilm | by_type | 0.950 | 0.969 | 1.000 | 0.700 | 1.000 | 47.63 | 61.88 |
| minilm | by_type+graph | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 142.05 | 192.02 |
| minilm | global | 0.838 | 0.760 | 1.000 | 0.767 | 1.000 | 24.04 | 32.65 |
| minilm | global+graph | 0.850 | 0.781 | 1.000 | 0.767 | 1.000 | 121.15 | 217.76 |

## Paired comparison against the best (bge-small, by_type)

Mean difference in Recall@5 (best minus other) with a 95% paired bootstrap interval (10,000 resamples of the queries). An interval that contains 0 means the difference is not conclusive on this sample.

| Other | Difference | 95% CI |
|---|---|---|
| bge-small (by_type+graph) | +0.000 | [+0.000, +0.000] |
| bge-small (global) | +0.182 | [+0.095, +0.271] |
| bge-small (global+graph) | +0.170 | [+0.083, +0.262] |
| bge-small-noprefix (by_type) | +0.018 | [+0.000, +0.054] |
| bge-small-noprefix (by_type+graph) | +0.000 | [+0.000, +0.000] |
| bge-small-noprefix (global) | +0.217 | [+0.128, +0.310] |
| bge-small-noprefix (global+graph) | +0.205 | [+0.116, +0.298] |
| bm25 (by_type) | +0.039 | [-0.009, +0.101] |
| bm25 (by_type+graph) | +0.039 | [-0.009, +0.101] |
| bm25 (global) | +0.058 | [-0.013, +0.131] |
| bm25 (global+graph) | +0.035 | [-0.032, +0.106] |
| hybrid-bge-small (by_type) | +0.048 | [+0.000, +0.107] |
| hybrid-bge-small (by_type+graph) | +0.030 | [+0.000, +0.077] |
| hybrid-bge-small (global) | +0.107 | [+0.024, +0.196] |
| hybrid-bge-small (global+graph) | +0.095 | [+0.012, +0.185] |
| hybrid-minilm (by_type) | +0.039 | [-0.009, +0.101] |
| hybrid-minilm (by_type+graph) | +0.039 | [-0.009, +0.101] |
| hybrid-minilm (global) | +0.100 | [+0.014, +0.189] |
| hybrid-minilm (global+graph) | +0.088 | [+0.005, +0.177] |
| minilm (by_type) | +0.018 | [+0.000, +0.054] |
| minilm (by_type+graph) | +0.000 | [+0.000, +0.000] |
| minilm (global) | +0.130 | [+0.038, +0.225] |
| minilm (global+graph) | +0.118 | [+0.029, +0.211] |

## Graph-aware vs vector-only (same method, same top-5 rule)

Mean difference in Recall@5 (with graph minus without) with a 95% paired bootstrap interval.

| Method | Top-5 rule | Without graph | With graph | Difference | 95% CI |
|---|---|---|---|---|---|
| bge-small | global | 0.786 | 0.798 | +0.012 | [+0.000, +0.036] |
| bge-small | by_type | 0.968 | 0.968 | +0.000 | [+0.000, +0.000] |
| bge-small-noprefix | global | 0.751 | 0.763 | +0.012 | [+0.000, +0.036] |
| bge-small-noprefix | by_type | 0.950 | 0.968 | +0.018 | [+0.000, +0.054] |
| bm25 | global | 0.910 | 0.933 | +0.024 | [+0.000, +0.060] |
| bm25 | by_type | 0.929 | 0.929 | +0.000 | [+0.000, +0.000] |
| hybrid-bge-small | global | 0.861 | 0.873 | +0.012 | [+0.000, +0.036] |
| hybrid-bge-small | by_type | 0.920 | 0.938 | +0.018 | [+0.000, +0.054] |
| hybrid-minilm | global | 0.868 | 0.880 | +0.012 | [+0.000, +0.036] |
| hybrid-minilm | by_type | 0.929 | 0.929 | +0.000 | [+0.000, +0.000] |
| minilm | global | 0.838 | 0.850 | +0.012 | [+0.000, +0.036] |
| minilm | by_type | 0.950 | 0.968 | +0.018 | [+0.000, +0.054] |

## Scores for choosing a relevance threshold

Best score of each query, separately for answerable and no-evidence queries. Scores are on different scales per method and must not be compared across methods. Hybrid methods are left out: their fused score only ranks documents.

Extremes: lowest best-score of an answerable query vs highest best-score of a no-evidence query (if the second is higher, no threshold separates the two groups without errors).

| Method | Mode | Min (answerable) | Max (no evidence) |
|---|---|---|---|
| bge-small | by_type | 0.654 | 0.725 |
| bge-small | by_type+graph | 0.654 | 0.725 |
| bge-small | global | 0.654 | 0.725 |
| bge-small | global+graph | 0.654 | 0.725 |
| bge-small-noprefix | by_type | 0.644 | 0.722 |
| bge-small-noprefix | by_type+graph | 0.644 | 0.722 |
| bge-small-noprefix | global | 0.644 | 0.722 |
| bge-small-noprefix | global+graph | 0.644 | 0.722 |
| bm25 | by_type | 2.850 | 7.757 |
| bm25 | by_type+graph | 2.850 | 7.757 |
| bm25 | global | 2.850 | 7.757 |
| bm25 | global+graph | 2.850 | 7.757 |
| minilm | by_type | 0.470 | 0.526 |
| minilm | by_type+graph | 0.470 | 0.526 |
| minilm | global | 0.470 | 0.526 |
| minilm | global+graph | 0.470 | 0.526 |

Means (± standard deviation) and the threshold halfway between them, with its errors: no-evidence queries at or above it (out of 28) and answerable queries below it (out of 28). Chosen on the same queries it is measured on: errors are optimistic.

| Method | Mode | Mean (answerable) | Mean (no evidence) | Midpoint threshold | No evidence above | Answerable below |
|---|---|---|---|---|---|---|
| bge-small | by_type | 0.767 ± 0.053 | 0.643 ± 0.045 | 0.705 | 2 | 3 |
| bge-small | by_type+graph | 0.767 ± 0.053 | 0.643 ± 0.045 | 0.705 | 2 | 3 |
| bge-small | global | 0.767 ± 0.053 | 0.643 ± 0.045 | 0.705 | 2 | 3 |
| bge-small | global+graph | 0.767 ± 0.053 | 0.643 ± 0.045 | 0.705 | 2 | 3 |
| bge-small-noprefix | by_type | 0.771 ± 0.052 | 0.655 ± 0.042 | 0.713 | 3 | 4 |
| bge-small-noprefix | by_type+graph | 0.771 ± 0.052 | 0.655 ± 0.042 | 0.713 | 3 | 4 |
| bge-small-noprefix | global | 0.771 ± 0.052 | 0.655 ± 0.042 | 0.713 | 3 | 4 |
| bge-small-noprefix | global+graph | 0.771 ± 0.052 | 0.655 ± 0.042 | 0.713 | 3 | 4 |
| bm25 | by_type | 8.999 ± 3.986 | 3.348 ± 1.843 | 6.173 | 2 | 6 |
| bm25 | by_type+graph | 8.751 ± 4.231 | 3.289 ± 1.801 | 6.020 | 2 | 6 |
| bm25 | global | 8.999 ± 3.986 | 3.348 ± 1.843 | 6.173 | 2 | 6 |
| bm25 | global+graph | 8.751 ± 4.231 | 3.289 ± 1.801 | 6.020 | 2 | 6 |
| minilm | by_type | 0.658 ± 0.101 | 0.354 ± 0.089 | 0.506 | 1 | 3 |
| minilm | by_type+graph | 0.658 ± 0.101 | 0.354 ± 0.089 | 0.506 | 1 | 3 |
| minilm | global | 0.658 ± 0.101 | 0.354 ± 0.089 | 0.506 | 1 | 3 |
| minilm | global+graph | 0.658 ± 0.101 | 0.354 ± 0.089 | 0.506 | 1 | 3 |

Uncertainty zone used by the system: from mean(answerable) - 2 SD to mean(no evidence) + 2 SD. Below: insufficient evidence; inside: possible; at or above: likely. If the bounds cross, there is no zone and the midpoint between the means is used.

| Method | Mode | Lower | Upper | Answerable below (missed) | Answerable possible | No evidence possible | No evidence above (wrong) |
|---|---|---|---|---|---|---|---|
| bge-small | by_type | 0.662 | 0.734 | 1 | 8 | 10 | 0 |
| bge-small | by_type+graph | 0.662 | 0.734 | 1 | 8 | 10 | 0 |
| bge-small | global | 0.662 | 0.734 | 1 | 8 | 10 | 0 |
| bge-small | global+graph | 0.662 | 0.734 | 1 | 8 | 10 | 0 |
| bge-small-noprefix | by_type | 0.667 | 0.738 | 2 | 6 | 10 | 0 |
| bge-small-noprefix | by_type+graph | 0.667 | 0.738 | 2 | 6 | 10 | 0 |
| bge-small-noprefix | global | 0.667 | 0.738 | 2 | 6 | 10 | 0 |
| bge-small-noprefix | global+graph | 0.667 | 0.738 | 2 | 6 | 10 | 0 |
| bm25 | by_type | 1.027 | 7.034 | 0 | 9 | 24 | 2 |
| bm25 | by_type+graph | 0.290 | 6.890 | 0 | 10 | 24 | 2 |
| bm25 | global | 1.027 | 7.034 | 0 | 9 | 24 | 2 |
| bm25 | global+graph | 0.290 | 6.890 | 0 | 10 | 24 | 2 |
| minilm | by_type | 0.456 | 0.531 | 0 | 4 | 4 | 0 |
| minilm | by_type+graph | 0.456 | 0.531 | 0 | 4 | 4 | 0 |
| minilm | global | 0.456 | 0.531 | 0 | 4 | 4 | 0 |
| minilm | global+graph | 0.456 | 0.531 | 0 | 4 | 4 | 0 |

## Misses (relevant evidence not in the top 5)

- Q17 (symptom): missing INC-004, INC-013; found INC-014 INC-002 INC-001 ADR-002 ADR-005
- Q18 (symptom): missing INC-010, INC-016; found INC-015 INC-019 INC-009 ADR-005 ADR-002
