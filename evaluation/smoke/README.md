# Smoke test: LLM step on the INC-013 episode 

**Date:** 2026-12-02 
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


# Smoke test: LLM step on the INC-013 episode 

**Date:** 2026-12-04/
**Input:** question "Checkout is returning errors since about 13:00. What is going on?", service `payment`,
window 2026-08-19T12:58Z – 13:58Z (the INC-013 episode).  
**Setup:** MiniLM, by_type + graph; `qwen3:4b` on Ollama 0.40.18 (CPU), temperature 0, think off.  
**Output:** `inc13_qwen3-4b.txt`.
**Changes since the first run:** leave-one-out (INC-013 excluded from the evidence); prompt v2 (likely_cause
names the failure; past underlying causes only as checks; meaning of each uncertainty level).


## What works

- `likely_cause` names the failure and where it happened ("Database connection pool exhaustion on payment"), not why.
- The hypotheses cover only the failure and its propagation (pool exhausted → order timeouts and 502s) and cite the current logs.
- INC-001's underlying cause (a marketing campaign) appears only as a check, not as today's cause.
- The observed facts match the four log groups of the timeline, including the single timeout (LOG-0323, x1).
- Latency: 225.8 s (prompt 1931 tokens, answer 391 tokens), against 243–265 s before. One run only.

1. **Leads taken from a different failure.** One check and the uncertainty sentence use INC-002 and INC-014
   ("payment provider down or DNS issues", "external provider issues"). Both are `api_timeout`, not pool
   exhaustion: the prompt labelled them "likely" next to INC-001 because the zone was applied to every
   incident, so the model read them as support.
   → Change: no per-incident zone label. The best incident of the cause's service becomes the reference;
   the others are labelled same type / different type against its `failure_type`. Only the reference and
   same-type incidents give leads; different-type incidents are alternative hypotheses only.
2. **ADR misread.** One check says "check if the pool size was increased (per ADR-001)". ADR-001 fixes the
   pool at 50, alerts above 80% for 5 minutes, and says batch jobs must use their own pool: a rule that
   points to the real underlying cause (a nightly batch job) without knowing INC-013.
   → To do: tell the model to read ADRs as rules to verify ("the ADR says X: check whether it was respected").
3. **No check verifies the failure itself.** No check looks at the pool usage or the ADR-001 alert, while
   the brief's example does ("Inspect pool saturation").
   → To do: at least one check must verify the candidate failure.
4. **The likely level is not shown to rest on evidence.** INC-001, the incident the level rests on, is not in
   `evidence_ids`; it only appears as text inside a check.
   → To do: the reference incident and the cause log must be cited.
5. **Uncertainty sentence.** It starts with "The failure is likely…" instead of the level (the check flagged
   it) and gives no precise reason from the code, only "as seen in past incidents".
   → To do: require the brief's format ("Likely: …") and at least one reason given by the code.
6. **No open lead.** The checks do not say what to conclude if none of the past underlying causes is
   confirmed (a new underlying cause).
   → To do: add an open lead to the checks.

**Effect on reported results:** INC-013 is now used to tune the prompt twice, so its result after the
changes will be optimistic. It is reported as a development case, never as a test result.


# Smoke test: LLM step on the INC-013 episode

**Date:** 2026-12-07
**Input:** same question, service and window as above; INC-013 excluded (leave-one-out).
**Setup:** MiniLM, by_type + graph; `qwen3:4b` on Ollama 0.40.18 (CPU), temperature 0, think off.
**Output:** `inc13_qwen3-4b_loo_prompt-v3.txt` (the last run only; the intermediate outputs were not saved).
**Runs:** four, each after a change (below). Results quoted per run.

## Changes since the second run

1. **Reference and failure type** (finding 1 of the second run). No per-incident zone label. The best
   incident of the cause's service is the reference; the others are same type / different type against its
   `failure_type`. Leads only from the reference and same-type incidents; different type = alternative
   hypothesis only. No reference when the level is unknown.
2. **Response structure.** `observed_facts` removed: the facts are the log groups, listed by the code in
   `retrieved_evidence` with their role. Checks now cite evidence; `evidence_ids` = what the model cited.
3. **Prompt rules.** At least one check verifies the failure itself; ADRs are rules to verify, using only
   their text; leads in a fixed order; a last open lead ("If none of …": the failure is the same, the
   underlying cause may be new, look just before the failure started); only services observed today are
   named as affected; the uncertainty sentence starts with "Level:" and gives a reason (with an example).
4. **Check.** Also reports: candidate cause or reference never cited; missing open lead; no reason after
   the level; services named as affected but not observed today (word heuristic).
5. **Uncertainty reason** now names the precedent: "(INC-001, db_pool_exhaustion on payment)".
6. **Timeout** raised from 300 s to 600 s: the first run timed out at 300 s with the server idle.

## Findings

1. **Fixed.** No leads from INC-002/INC-014; the first check verifies the pool; ADR-001 quoted correctly
   ("check whether pool size changes were reviewed"); INC-001 and ADR-001 cited; the sentence starts with
   "Likely:" and names INC-001.
2. **Services not observed today.** In two of three runs with the new rules the hypothesis said that notification had errors: it is only in INC-001's symptoms and in the graph. The check reports it (`valid: false`). Accepted as a model limit and measured on the development cases; a larger model and removing past symptoms from the prompt are to be tried.
3. **Same input, different answer.** Two runs with the same prompt at temperature 0 differed (with and without the notification claim). The second reused Ollama's prompt cache (prompt 0.3 s against 101.8 s). → One run per case is not enough to judge stability (open question: runs per case).
4. **Narrow open lead.** The open lead looks only at the pool ("configuration", "pool usage"), not at what else changed. 
5. **Latency.** Last runs: 242 s (cold: load 12.6 s, prompt 2398 tokens in 101 s, answer 323 tokens in 128 s), 260 s, 169 s (prompt cached). Removing `observed_facts` halved the answer (639 → 323–422 tokens), but the prompt now takes about 100 s and grows with the number of log groups.

**Effect on reported results:** INC-013 has now been used to tune the prompt three times. Its result is optimistic and is reported as a development case only.