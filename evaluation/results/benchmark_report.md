# Retrieval benchmark

56 labeled development queries, Recall@5 over distinct evidence ids.
Latency: one search including query encoding, after a warm-up query; model loading excluded.

| Method | Mode | Recall@5 | failure | rule | symptom | trigger | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| bge-small | by_type | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 27.49 | 35.13 |
| bge-small | by_type+graph | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 111.53 | 139.06 |
| bge-small | global | 0.798 | 0.750 | 1.000 | 0.617 | 0.929 | 14.20 | 18.92 |
| bge-small | global+graph | 0.810 | 0.771 | 1.000 | 0.617 | 0.929 | 103.96 | 141.54 |
| bge-small-noprefix | by_type | 0.950 | 0.969 | 1.000 | 0.700 | 1.000 | 20.72 | 26.33 |
| bge-small-noprefix | by_type+graph | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 112.22 | 156.35 |
| bge-small-noprefix | global | 0.768 | 0.698 | 1.000 | 0.617 | 0.929 | 10.48 | 13.78 |
| bge-small-noprefix | global+graph | 0.780 | 0.719 | 1.000 | 0.617 | 0.929 | 93.60 | 124.78 |
| bm25 | by_type | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 0.06 | 0.08 |
| bm25 | by_type+graph | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 93.00 | 124.14 |
| bm25 | global | 0.910 | 0.854 | 1.000 | 0.933 | 1.000 | 0.04 | 0.05 |
| bm25 | global+graph | 0.933 | 0.896 | 1.000 | 0.933 | 1.000 | 95.34 | 187.49 |
| hybrid-bge-small | by_type | 0.920 | 0.917 | 1.000 | 0.700 | 1.000 | 27.31 | 33.21 |
| hybrid-bge-small | by_type+graph | 0.938 | 0.948 | 1.000 | 0.700 | 1.000 | 125.20 | 167.36 |
| hybrid-bge-small | global | 0.861 | 0.812 | 1.000 | 0.700 | 1.000 | 13.68 | 18.39 |
| hybrid-bge-small | global+graph | 0.873 | 0.833 | 1.000 | 0.700 | 1.000 | 103.59 | 122.49 |
| hybrid-minilm | by_type | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 11.74 | 14.58 |
| hybrid-minilm | by_type+graph | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 95.37 | 114.36 |
| hybrid-minilm | global | 0.880 | 0.833 | 1.000 | 0.767 | 1.000 | 5.89 | 7.19 |
| hybrid-minilm | global+graph | 0.880 | 0.833 | 1.000 | 0.767 | 1.000 | 93.75 | 121.76 |
| minilm | by_type | 0.950 | 0.969 | 1.000 | 0.700 | 1.000 | 11.49 | 14.19 |
| minilm | by_type+graph | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 99.22 | 129.60 |
| minilm | global | 0.838 | 0.760 | 1.000 | 0.767 | 1.000 | 5.83 | 7.21 |
| minilm | global+graph | 0.850 | 0.781 | 1.000 | 0.767 | 1.000 | 88.21 | 115.41 |

## Paired comparison against the best (bge-small, by_type)

Mean difference in Recall@5 (best minus other) with a 95% paired bootstrap interval (10,000 resamples of the queries). An interval that contains 0 means the difference is not conclusive on this sample.

| Other | Difference | 95% CI |
|---|---|---|
| bge-small (by_type+graph) | +0.000 | [+0.000, +0.000] |
| bge-small (global) | +0.170 | [+0.083, +0.259] |
| bge-small (global+graph) | +0.158 | [+0.071, +0.250] |
| bge-small-noprefix (by_type) | +0.018 | [+0.000, +0.054] |
| bge-small-noprefix (by_type+graph) | +0.000 | [+0.000, +0.000] |
| bge-small-noprefix (global) | +0.199 | [+0.110, +0.292] |
| bge-small-noprefix (global+graph) | +0.188 | [+0.098, +0.280] |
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
| hybrid-minilm (global) | +0.088 | [+0.005, +0.175] |
| hybrid-minilm (global+graph) | +0.088 | [+0.005, +0.175] |
| minilm (by_type) | +0.018 | [+0.000, +0.054] |
| minilm (by_type+graph) | +0.000 | [+0.000, +0.000] |
| minilm (global) | +0.130 | [+0.038, +0.225] |
| minilm (global+graph) | +0.118 | [+0.029, +0.211] |

## Graph-aware vs vector-only (same method, same top-5 rule)

Mean difference in Recall@5 (with graph minus without) with a 95% paired bootstrap interval.

| Method | Top-5 rule | Without graph | With graph | Difference | 95% CI |
|---|---|---|---|---|---|
| bge-small | global | 0.798 | 0.810 | +0.012 | [+0.000, +0.036] |
| bge-small | by_type | 0.968 | 0.968 | +0.000 | [+0.000, +0.000] |
| bge-small-noprefix | global | 0.768 | 0.780 | +0.012 | [+0.000, +0.036] |
| bge-small-noprefix | by_type | 0.950 | 0.968 | +0.018 | [+0.000, +0.054] |
| bm25 | global | 0.910 | 0.933 | +0.024 | [+0.000, +0.060] |
| bm25 | by_type | 0.929 | 0.929 | +0.000 | [+0.000, +0.000] |
| hybrid-bge-small | global | 0.861 | 0.873 | +0.012 | [+0.000, +0.036] |
| hybrid-bge-small | by_type | 0.920 | 0.938 | +0.018 | [+0.000, +0.054] |
| hybrid-minilm | global | 0.880 | 0.880 | +0.000 | [+0.000, +0.000] |
| hybrid-minilm | by_type | 0.929 | 0.929 | +0.000 | [+0.000, +0.000] |
| minilm | global | 0.838 | 0.850 | +0.012 | [+0.000, +0.036] |
| minilm | by_type | 0.950 | 0.968 | +0.018 | [+0.000, +0.054] |

## Scores for choosing a relevance threshold

Best score of each query, separately for answerable and no-evidence queries. Scores are on different scales per method and must not be compared across methods. Hybrid methods are left out: their fused score only ranks documents.

Extremes: lowest best-score of an answerable query vs highest best-score of a no-evidence query (if the second is higher, no threshold separates the two groups without errors).

| Method | Mode | Min (answerable) | Max (no evidence) |
|---|---|---|---|
| bge-small | by_type | 0.655 | 0.725 |
| bge-small | by_type+graph | 0.655 | 0.725 |
| bge-small | global | 0.655 | 0.725 |
| bge-small | global+graph | 0.655 | 0.725 |
| bge-small-noprefix | by_type | 0.644 | 0.719 |
| bge-small-noprefix | by_type+graph | 0.644 | 0.719 |
| bge-small-noprefix | global | 0.644 | 0.719 |
| bge-small-noprefix | global+graph | 0.644 | 0.719 |
| bm25 | by_type | 2.839 | 7.796 |
| bm25 | by_type+graph | 2.839 | 7.796 |
| bm25 | global | 2.839 | 7.796 |
| bm25 | global+graph | 2.839 | 7.796 |
| minilm | by_type | 0.467 | 0.526 |
| minilm | by_type+graph | 0.467 | 0.526 |
| minilm | global | 0.467 | 0.526 |
| minilm | global+graph | 0.467 | 0.526 |

Means (± standard deviation) and the threshold halfway between them, with its errors: no-evidence queries at or above it (out of 28) and answerable queries below it (out of 28). Chosen on the same queries it is measured on: errors are optimistic.

| Method | Mode | Mean (answerable) | Mean (no evidence) | Midpoint threshold | No evidence above | Answerable below |
|---|---|---|---|---|---|---|
| bge-small | by_type | 0.766 ± 0.052 | 0.641 ± 0.045 | 0.703 | 2 | 3 |
| bge-small | by_type+graph | 0.766 ± 0.052 | 0.641 ± 0.045 | 0.703 | 2 | 3 |
| bge-small | global | 0.766 ± 0.052 | 0.641 ± 0.045 | 0.703 | 2 | 3 |
| bge-small | global+graph | 0.766 ± 0.052 | 0.641 ± 0.045 | 0.703 | 2 | 3 |
| bge-small-noprefix | by_type | 0.769 ± 0.052 | 0.652 ± 0.042 | 0.710 | 3 | 3 |
| bge-small-noprefix | by_type+graph | 0.769 ± 0.052 | 0.652 ± 0.042 | 0.710 | 3 | 3 |
| bge-small-noprefix | global | 0.769 ± 0.052 | 0.652 ± 0.042 | 0.710 | 3 | 3 |
| bge-small-noprefix | global+graph | 0.769 ± 0.052 | 0.652 ± 0.042 | 0.710 | 3 | 3 |
| bm25 | by_type | 8.985 ± 3.966 | 3.349 ± 1.846 | 6.167 | 2 | 6 |
| bm25 | by_type+graph | 8.738 ± 4.210 | 3.290 ± 1.804 | 6.014 | 2 | 6 |
| bm25 | global | 8.985 ± 3.966 | 3.349 ± 1.846 | 6.167 | 2 | 6 |
| bm25 | global+graph | 8.738 ± 4.210 | 3.290 ± 1.804 | 6.014 | 2 | 6 |
| minilm | by_type | 0.657 ± 0.102 | 0.353 ± 0.089 | 0.505 | 1 | 2 |
| minilm | by_type+graph | 0.657 ± 0.102 | 0.353 ± 0.089 | 0.505 | 1 | 2 |
| minilm | global | 0.657 ± 0.102 | 0.353 ± 0.089 | 0.505 | 1 | 2 |
| minilm | global+graph | 0.657 ± 0.102 | 0.353 ± 0.089 | 0.505 | 1 | 2 |

Uncertainty zone used by the system: from mean(answerable) - 2 SD to mean(no evidence) + 2 SD. Below: insufficient evidence; inside: possible; at or above: likely. If the bounds cross, there is no zone and the midpoint between the means is used.

| Method | Mode | Lower | Upper | Answerable below (missed) | Answerable possible | No evidence possible | No evidence above (wrong) |
|---|---|---|---|---|---|---|---|
| bge-small | by_type | 0.661 | 0.732 | 1 | 8 | 9 | 0 |
| bge-small | by_type+graph | 0.661 | 0.732 | 1 | 8 | 9 | 0 |
| bge-small | global | 0.661 | 0.732 | 1 | 8 | 9 | 0 |
| bge-small | global+graph | 0.661 | 0.732 | 1 | 8 | 9 | 0 |
| bge-small-noprefix | by_type | 0.665 | 0.736 | 2 | 5 | 10 | 0 |
| bge-small-noprefix | by_type+graph | 0.665 | 0.736 | 2 | 5 | 10 | 0 |
| bge-small-noprefix | global | 0.665 | 0.736 | 2 | 5 | 10 | 0 |
| bge-small-noprefix | global+graph | 0.665 | 0.736 | 2 | 5 | 10 | 0 |
| bm25 | by_type | 1.053 | 7.041 | 0 | 9 | 25 | 1 |
| bm25 | by_type+graph | 0.318 | 6.899 | 0 | 10 | 24 | 2 |
| bm25 | global | 1.053 | 7.041 | 0 | 9 | 25 | 1 |
| bm25 | global+graph | 0.318 | 6.899 | 0 | 10 | 24 | 2 |
| minilm | by_type | 0.452 | 0.531 | 0 | 4 | 5 | 0 |
| minilm | by_type+graph | 0.452 | 0.531 | 0 | 4 | 5 | 0 |
| minilm | global | 0.452 | 0.531 | 0 | 4 | 5 | 0 |
| minilm | global+graph | 0.452 | 0.531 | 0 | 4 | 5 | 0 |

## Misses (relevant evidence not in the top 5)

- Q17 (symptom): missing INC-004, INC-013; found INC-014 INC-002 INC-001 ADR-002 ADR-005
- Q18 (symptom): missing INC-010, INC-016; found INC-015 INC-019 INC-009 ADR-005 ADR-002
