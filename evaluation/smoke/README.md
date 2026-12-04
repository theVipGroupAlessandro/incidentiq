# Smoke test: LLM step on the INC-013 episode 

**Date:** 2026-12-02/03  
**Input:** question "Checkout is returning errors since about 13:00. What is going on?", service `payment`,
window 2026-08-19T12:58Z – 13:58Z (the INC-013 episode).  
**Setup:** MiniLM, by_type + graph; `qwen3:4b` on Ollama 0.40.18 (CPU), temperature 0, think off.  
**Output:** `inc13_qwen3-4b.txt`.

This is a development episode, not one of the five held-out scenarios. It was run to check the full chain
before the evaluation; the changes it led to are listed below.

## Findings

1. **Leakage in the evaluation set-up.** The evidence package contained INC-013 itself (similarity 0.71, support "likely"): the record of the incident being investigated. The hypothesis that matches the true cause (nightly batch job) comes from reading that record, not from the logs.
 → Change: leave-one-out in the evaluation (the episode's own incident is excluded).
2. **Uncertainty sentence reduced to one word.** The model answered `"uncertainty": "likely"`, while prompt rule 5 asks for one sentence that starts with the level and explains it. The citation check passed because it only verified the first word.
→ Change: the check enforces rule 5 (rule fixed before running the development cases).
3. **Answer quality (observed, not corrected).** The hypotheses cite only past incidents, not the current logs that support the propagation; ADR-001 is not used; the answer does not address the checkout (gateway). These are reviewed manually on all development cases before deciding on any prompt change.
4. **Latency.** 252.7 s and 251.0 s per answer (205 s in one warm run). Breakdown of one run: model load 10.5 s, prompt 1638 tokens in 58.4 s, answer 527 tokens in 182.0 s. Most of the time is spent writing the answer. The answer was identical across runs.
5. **Offline execution.** Loading MiniLM from the local cache still sent requests to the Hugging Face Hub (warning at start-up).
→ To do: set `HF_HUB_OFFLINE=1` and verify with egress blocked.

**Effect on reported results:** the INC-013 development case was used to find these problems, so its result
after the changes is slightly optimistic (at least for the uncertainty field).



## Second run: leave-one-out (`--exclude INC-013`)

**Output:** `inc13_qwen3-4b_leave-one-out.txt` (with the prompt).

- Without INC-013 the package holds INC-001 (same failure: pool exhausted, 0.78), INC-002 and INC-014
  (timeouts to the external payment provider, 0.56 and 0.55). All three are marked "likely": the last two only
  just pass the upper bound (0.531) although they describe a different failure.
- The model finds the right failure (pool exhausted) but gives one hypothesis only, with the trigger of INC-001
  (marketing campaign); the real trigger was the nightly batch job. Nothing in the logs points to a traffic spike.
- Recommended checks: one detail not in the evidence (pool size increased after INC-001; the mitigation was
  scale-out and queueing). ADR-001 is in the package and its content is used in a check, but it is never cited.
- The uncertainty sentence is still the single word "likely".
- Stability: runs without a cached prompt gave identical answers; one run with a cached prompt (prompt read in
  0.2 s) gave a slightly different answer. Few runs: a hypothesis, not a measurement.
- Time: 242.9 s (prompt 1663 tokens in 61.1 s, answer 516 tokens in 173.0 s).