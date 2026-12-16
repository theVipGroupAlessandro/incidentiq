# Development runs — variant A (2026-12-15)

## Setup
- **Model**: qwen3:4b (Ollama), current prompt.
- **Search text**: vague customer question + log line of the origin failure (mode `both`).
- **Embedding**: MiniLM; uncertainty thresholds (0.452, 0.531), calibrated on the 56-query benchmark.
- **Episodes**: the 20 development episodes (INC-001..020), leave-one-out (`--exclude INC-0xx`).
- **Two series, 35 runs**:
  - *failure* (20 runs): the selected service is the service of the failure;
  - *cascade* (15 runs): the selected service is the affected service farthest from the failure
    (gateway excluded, ties broken alphabetically). Five episodes (006, 007, 008, 011, 012) have no
    other affected service, so they have no cascade run.

## How the reference is judged
The reference is the most similar past incident on the failure's service that reaches the uncertainty zone; the level
rests on it. It does not promise to explain the failure: the most similar incident can be of another type. So a
reference of another type is reported as a descriptive figure, and it counts as an **error only when the level is
likely**, because then the level promises a precedent that does not exist.

## Results

| Measure | Result |
|---|---|
| Origin failure correct | **35/35** |
| Episodes with a same-type past incident (19 runs): reference of the same type | **19/19** (likely 16, possible 3) |
| Episodes without a same-type past incident (16 runs): no reference (level unknown) | 4/16 (007, 008, 011, 020 cascade) |
| Reference of another type (descriptive) | 12/35 |
| of which given as **likely** (error) | **9/35** (004 ×2, 009 cascade, 010 ×2, 015 ×2, 016 ×2) |
| of which given as possible (not an error: the level warns) | 3/35 (009 failure, 012, 020 failure) |
| When the level is likely, the reference is of the same type | 16/25 |
| Valid answers (`check_answer`) | **29/35** |
| Time per run | 188–445 s (median about 310 s) |

- **Failure vs cascade series**: same reference in every pair except INC-020 (failure: INC-003 possible;
  cascade: none). The level changes in 3 pairs (003, 009, 019).
- **Similarity of the chosen reference**: 0.52–0.84 when of the same type, 0.45–0.71 when of another type. The two ranges
  overlap, so no single threshold separates them on these runs.
- **Invalid answers (6)**: 007, 008, 011 and 020 cascade (no reference; "why" leads built on incidents of other
  services or types; 008 also a hypothesis without evidence), 005 failure ("why" lead with INC-019, another type),
  018 cascade (INC-012 and INC-007 presented as api_timeout).
- **Form issues found by the code, most frequent**: no "alternative" lead (29 runs), last "why" lead not the open
  lead (10), check using an underlying cause (9), ADR lead without "check whether" (6).

## Manual review
- **Errors the code does not catch**: at least one in **27/35** runs (47 in total).
- **Most frequent kinds**:
  - claims carried over from a reference of another type (its cause, "matches", "same type"):
    the 12 runs with a reference of another type;
  - checks on the order of symptoms with wrong logic (e.g. "gateway before order" when both call the same
    service): 9 runs;
  - "check whether timeouts are implemented" (ADR-002) although the log already shows a 3000 ms timeout: 5 runs;
  - wrong ADR-005 numbers (memory limits): 4 runs.
- **Form issues the code does not catch**: checks that say what would confirm but not what would refute
  (25/35); origin failure not written as "<failure> on <service>" (9); missing ADR lead (5).
- **Where the limit is**: model ignores a clear rule 21 runs; error caused by a reference of another type 12;
  prompt unclear 2 (007, 008).

## Caveats
- Failure and cascade runs of the same episode almost always give the same reference, so there are about
  20 independent cases, not 35.
- Data are synthetic; the figures are indicative.
