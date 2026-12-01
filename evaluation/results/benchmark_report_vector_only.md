# Retrieval benchmark

56 labeled development queries, Recall@5 over distinct evidence ids.
Latency: one search including query encoding, after a warm-up query; model loading excluded.

| Method | Mode | Recall@5 | failure | rule | symptom | trigger | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| bge-small | by_type | 0.968 | 1.000 | 1.000 | 0.700 | 1.000 | 37.67 | 57.57 |
| bge-small | global | 0.786 | 0.729 | 1.000 | 0.617 | 0.929 | 18.09 | 22.93 |
| bge-small-noprefix | by_type | 0.950 | 0.969 | 1.000 | 0.700 | 1.000 | 21.10 | 29.12 |
| bge-small-noprefix | global | 0.751 | 0.667 | 1.000 | 0.617 | 0.929 | 12.52 | 15.27 |
| bm25 | by_type | 0.929 | 0.917 | 1.000 | 0.783 | 1.000 | 0.06 | 0.07 |
| bm25 | global | 0.910 | 0.854 | 1.000 | 0.933 | 1.000 | 0.04 | 0.05 |
| minilm | by_type | 0.950 | 0.969 | 1.000 | 0.700 | 1.000 | 11.72 | 15.78 |
| minilm | global | 0.838 | 0.760 | 1.000 | 0.767 | 1.000 | 6.73 | 8.26 |

## Paired comparison against the best (bge-small, by_type)

Mean difference in Recall@5 (best minus other) with a 95% paired bootstrap interval (10,000 resamples of the queries). An interval that contains 0 means the difference is not conclusive on this sample.

| Other | Difference | 95% CI |
|---|---|---|
| bge-small (global) | +0.182 | [+0.095, +0.271] |
| bge-small-noprefix (by_type) | +0.018 | [+0.000, +0.054] |
| bge-small-noprefix (global) | +0.217 | [+0.128, +0.310] |
| bm25 (by_type) | +0.039 | [-0.009, +0.101] |
| bm25 (global) | +0.058 | [-0.013, +0.131] |
| minilm (by_type) | +0.018 | [+0.000, +0.054] |
| minilm (global) | +0.130 | [+0.038, +0.225] |

## Scores for choosing a relevance threshold

Lowest best-score among answerable queries vs highest best-score among no-evidence queries. Scores are on different scales per method and must not be compared across methods.

| Method | Mode | Min top score (answerable) | Max top score (no evidence) |
|---|---|---|---|
| bge-small | by_type | 0.654 | 0.725 |
| bge-small | global | 0.654 | 0.725 |
| bge-small-noprefix | by_type | 0.644 | 0.722 |
| bge-small-noprefix | global | 0.644 | 0.722 |
| bm25 | by_type | 2.850 | 7.757 |
| bm25 | global | 2.850 | 7.757 |
| minilm | by_type | 0.470 | 0.526 |
| minilm | global | 0.470 | 0.526 |

## Misses (relevant evidence not in the top 5)

- Q17 (symptom): missing INC-004, INC-013; found INC-014 INC-002 INC-001 ADR-002 ADR-005
- Q18 (symptom): missing INC-010, INC-016; found INC-015 INC-019 INC-009 ADR-005 ADR-002
