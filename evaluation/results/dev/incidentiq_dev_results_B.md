# Development runs — variant B vs A (2026-12-16)

## What changes
Variant B tests whether the **order of the evidence in the prompt** matters (suggested by the tutor).

| Variant | Order of the evidence in the user message |
|---|---|
| A | question → origin failure → symptoms → past incidents → ADRs |
| B | question → past incidents → ADRs → origin failure → symptoms |

- Same model (qwen3:4b), same content: only the order changes (`--evidence-order knowledge-first`).
- Reference, uncertainty level, origin failure and affected services are computed by the code **before** the prompt,
  so they are identical in A and B. Only part B, written by the model, can change.

## Runs
10 runs of the *failure* series (selected service = service of the failure), compared with the A runs of the same
episodes:
- 7 episodes where the reference is of another type than today's failure: 004, 009, 010, 012, 015, 016, 020;
- 3 controls where the reference is of the same type: 001, 003, 019.

The subset was chosen, not sampled: it targets the cases where part B depends most on the reference.

## Results

| Measure | A | B |
|---|---|---|
| Reference and level | same | same |
| Valid answers (`check_answer`) | 10/10 | **7/10** (010, 012, 016) |
| Errors found by the code | 0 | 7 (in 3 runs) |
| Errors found in the manual review | 18 | **26** |
| **Origin failure rewritten with the reference's type** | 0/10 | **5/10** (004, 010, 012, 016, 020) |
| Manual errors in the 3 controls | 6 | 5 |
| Time per run | 268–396 s | 183–474 s |

## Why B is worse: the model anchors on the reference
With the past incidents first, the model reads today's failure through the reference. In 5 of the 7 runs with a
reference of another type, it rewrites the origin failure as if it were of the reference's type. Part B then
contradicts part A, which shows the correct origin failure. In A this never happens: the origin failure written by
the model is correct in 10/10 runs.

| Episode | Today's failure (from the logs) | Reference | `likely_origin_failure` in A | `likely_origin_failure` in B |
|---|---|---|---|---|
| INC-004 | 401 Unauthorized on payment | INC-002 (api_timeout) | 401 Unauthorized on payment | **api_timeout on payment** |
| INC-010 | timeout calling warehouse-api on inventory | INC-016 (auth_failure) | Timeout on inventory | **auth_failure on inventory** |
| INC-012 | 401 Unauthorized on notification | INC-006 (api_timeout) | Authentication to smtp.example.com failed: 401 Unauthorized on notification | **api_timeout on notification** |
| INC-016 | 401 Unauthorized on inventory | INC-010 (api_timeout) | Authentication to warehouse-api.example.com failed: 401 Unauthorized (credentials expired) on inventory | **api_timeout on inventory** |
| INC-020 | token refresh failed for tax-api on order | INC-003 (memory_exhaustion) | Access token refresh failed for tax-api.example.com: invalid_client on order | **memory_exhaustion on order** |

**Example, INC-004.** In B the first hypothesis says:
> "The origin failure is an api_timeout on payment, as seen in LOG-0102 (payment: Authentication to
> payment-provider.example.com failed: 401 Unauthorized (credentials expired))"

The same sentence cites a log showing an authentication failure and calls it a timeout. All the checks then follow
the reference (maintenance window of INC-002, DNS of INC-014), none checks the credentials. In A, with the same
reference, the model also said the 401 "matches" INC-002, but it kept the correct failure and checked the
credentials in the vault: in B the anchoring reaches the failure itself.

In two runs (INC-010, INC-012) the model also invents the content of the log to fit the reference ("LOG-0265 shows
401 Unauthorized responses", while the log shows a timeout).

With a reference of the same type (controls 001, 003, 019) there is no noticeable difference.

## Why the code did not catch it
`likely_origin_failure` is free text written by the model. The code does not know the type of today's failure
(evaluation labels are never loaded), so it cannot check that the model's failure matches the origin failure. The
contradiction was found only in the manual review.

## Conclusion
- **The order matters: keep A** (today's logs before past knowledge).
- B confirms that the weak point is a reference of another type: the earlier the model reads it, the more it is
  dragged by it. The two limits add up: the pipeline gives a reference of another type, and the model anchors on it.
- Caveats: 10 runs, a chosen subset, synthetic data, one run per case (the same setup gives the same answer).
  The difference (5/7 vs 0/7) is large, but the figures are indicative.
- The manual review was done with AI assistance, with the same criterion as for A; not yet spot-checked.
