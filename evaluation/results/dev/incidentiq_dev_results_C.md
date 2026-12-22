# Development runs — variant C, qwen3:8b (2026-12-16)

## Setup
- **Model**: qwen3:8b (Ollama, CPU only, context 8192), same prompt as variant A.
- **Pipeline**: A (logs first, then past incidents and ADRs). Not tested with the 8B: variant B was already worse
  with the 4B (see `incidentiq_dev_results_B.md`).
- **Search text**: vague customer question + log line of the origin failure (mode `both`).
- **Embedding**: MiniLM; uncertainty thresholds (0.452, 0.531), calibrated on the 56-query benchmark.
- **Episodes**: the 20 development episodes (INC-001..020), leave-one-out (`--exclude INC-0xx`).
  The held-out scenarios SCN-01..05 were not used.
- **One series, 20 runs**: *failure* (the selected service is the service of the failure).
  The *cascade* series was not run: the decision on 16/12 was to compare the two models on the failure series.
- **Time**: 331–633 s per run, median 481 s (variant A with the 4B: median 309 s).

## How the reference is judged
As in variant A: the reference is the most similar past incident on the failure's service that reaches the
uncertainty zone. A reference of another type is a descriptive figure and counts as an **error only when the
level is likely**.

## Results

| Measure | 8B (C) | 4B (A), same series |
|---|---|---|
| Valid answers (`check_answer`) | **14/20** | 16/20 |
| Runs with manual errors | 18 | 15 |
| Manual errors (total) | 29 | 25 |
| Manual form issues (total) | 33 | 25 |
| Code errors (total) | 16 | 11 |
| Median time per run | 481 s | 309 s |

- **Reference**: present in 17 runs, of which 10 of the same type (9 likely, 1 possible) and 7 of another type.
  No reference in 3 runs (007, 008, 011), all with level unknown.
- **Reference of another type given as likely (error)**: 4 runs (004, 010, 015, 016), the same four as in the 4B failure series.
- **Alternative lead**: present in all 20 runs (the 4B in 16).

## Changes compared with the 4B (failure series)

| Error type | 4B | 8B |
|---|---|---|
| Check with wrong time logic | 5 | 0 |
| ADR-005 numbers wrong | 2 | 0 |
| Propagation path wrong | 0 | 3 (005, 010, 016) |
| ADR-002 lead contradicted by the log | 2 | 5 (002, 006, 014, 017, 018) |
| Unobserved service named | 0 | 4 (006, 007, 008, 012) |
| Placeholder `<...>` copied | 0 | 4 (007, 008, 011, 012) |

- The ADR-002 errors come from the retrieval: the model receives only the Context section of the ADR, which says
  that timeouts were missing; the Decision section with the 3 s limit is not in the package.
- The placeholders appear in the origin failure ("<failure> on <service>") in 4 runs and in the alternative lead in 3,
  always in the runs without a reference or with a reference that is not used. The 4B has none.

## Invalid answers (6)
- **No reference** (007, 008, 011): the "why" leads cite incidents that do not explain the failure.
- **Hypotheses or checks citing an incident of another type** (010, 013, 017): the rules forbid this in
  hypotheses and checks.


## Caveats
- One run per episode: the comparison with the 4B is not a statistical test, and the notes record that the same
  prompt can give different answers on different days. 16 against 14 valid runs is not a significant difference.
- Only the failure series; the 8B cascade series was not run.
- Data are synthetic; the figures are indicative.
