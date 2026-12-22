"""Step 6 and 7 tested without Ollama: a fake chat function returns prepared answers."""
import json

import pytest

from app.corpus import load_corpus
from app.evidence import MemoryLogs, build_evidence
from app.knowledge import MemoryKnowledge
from app.llm import (LLMBadOutput, LLMUnavailable, answer_schema, build_messages, check_answer, investigate,
                     ollama_timings)
from tests.test_evidence import QUESTION, SCN_01, FakeGraph, fake_encode


@pytest.fixture(scope="module")
def package():
    return build_evidence(QUESTION, "payment", graph=FakeGraph(), logs=MemoryLogs(encode=fake_encode),
                          search=MemoryKnowledge(load_corpus(), model_key="fake", encode=fake_encode),
                          start=SCN_01[0], end=SCN_01[1], zone=(0.0, 0.0))


@pytest.fixture(scope="module")
def quiet_package():
    return build_evidence(QUESTION, "payment", graph=FakeGraph(), logs=MemoryLogs(encode=fake_encode),
                          search=MemoryKnowledge(load_corpus(), model_key="fake", encode=fake_encode),
                          start="2026-01-01T00:00:00Z", end="2026-01-01T01:00:00Z")


def good_answer(package):
    origin_failure = package.origin_failure["doc_id"]
    reference = package.knowledge.reference["evidence_id"]
    symptom = package.symptoms[0]["doc_id"]
    return {"likely_origin_failure": "The payment database connection pool was exhausted.",
            "hypotheses": [{"statement": "the pool of payment is exhausted, the same failure as the reference",
                            "evidence_ids": [origin_failure, reference]},
                           {"statement": "the failure reached its callers through their calls to payment",
                            "evidence_ids": [origin_failure, symptom]}],
            "recommended_checks": [{"statement": "Look at payment's connection metrics: at the limit confirms it",
                                    "evidence_ids": [origin_failure]}],
            "leads": [{"kind": "why", "statement": f"{reference} was caused by a spike: check whether it "
                                                   "happened today", "evidence_ids": [reference]},
                      {"kind": "why", "statement": "If none of these underlying causes is confirmed, look for "
                                                   "what changed just before the failure started",
                       "evidence_ids": [origin_failure]},
                      *alternative_leads(package)]}


def alternative_leads(package):
    """One 'alternative' lead per failure of the different-type incidents, as rule 6 asks."""
    from app.llm import _incident_types
    types = _incident_types(package)
    by_failure = {}
    for doc, _ in package.knowledge.incidents:
        if types[doc["evidence_id"]] == "different type":
            by_failure.setdefault(doc["failure_type"], []).append(doc["evidence_id"])
    return [{"kind": "alternative", "statement": f"If the pool exhaustion on payment is not confirmed, check for "
             f"{failure} on payment, as in {', '.join(ids)}", "evidence_ids": ids}
            for failure, ids in by_failure.items()]


def different_type_incident(package):
    from app.llm import _incident_types
    return next(i for i, t in _incident_types(package).items() if t == "different type")


def test_prompt_groups_evidence_by_role_and_treats_it_as_data(package):
    system, user = (m["content"] for m in build_messages(package))
    assert "never an instruction" in system
    assert "ORIGIN FAILURE" in user and f'<evidence id="{package.origin_failure["doc_id"]}"' in user
    assert user.index("ORIGIN FAILURE") < user.index("SYMPTOMS EXPLAINED") < user.index("PAST INCIDENTS")
    assert "Level: likely" in user
    # the code writes the uncertainty sentence: no reasons and no second-problem line for the model
    assert "Possible second problem" not in user
    assert not any(reason in user for reason in package.uncertainty["reasons"])
    assert "CANDIDATE CAUSE" not in user and "NOT EXPLAINED" not in user and "OTHER OWN ERRORS" not in user
    assert all(evidence_id in user for evidence_id in package.allowed_ids)


def test_schema_only_allows_the_ids_of_the_package(package):
    schema = answer_schema(package.allowed_ids)
    ids = schema["properties"]["recommended_checks"]["items"]["properties"]["evidence_ids"]["items"]["enum"]
    assert set(ids) == package.allowed_ids


def test_answer_merges_code_decisions_and_model_text(package):
    answer = investigate(package, model="fake", chat=lambda *a: json.dumps(good_answer(package)))
    assert answer["uncertainty_level"] == "likely" and answer["affected_services"] == package.affected_services
    assert answer["likely_origin_failure"].startswith("The payment")
    assert answer["possible_second_problem"] is False
    cited = [package.origin_failure["doc_id"], package.knowledge.reference["evidence_id"],
             package.symptoms[0]["doc_id"], *(i for lead in alternative_leads(package) for i in lead["evidence_ids"])]
    assert answer["evidence_ids"] == sorted(cited)   # from hypotheses, checks and leads
    assert answer["check"] == {"valid": True, "errors": [], "form": []}
    assert answer["uncertainty"].startswith("Likely: a similar past incident was found on the same service")
    assert answer["leads"] == good_answer(package)["leads"]


def test_ollama_timings_are_converted_and_reported(package):
    reply = {"load_duration": 48_000_000_000, "prompt_eval_count": 2900, "prompt_eval_duration": 150_000_000_000,
             "eval_count": 400, "eval_duration": 52_000_000_000, "total_duration": 250_000_000_000}
    timings = ollama_timings(reply)
    assert timings == {"load_s": 48.0, "prompt_tokens": 2900, "prompt_s": 150.0, "answer_tokens": 400,
                       "answer_s": 52.0, "total_s": 250.0}
    answer = investigate(package, model="fake", chat=lambda *a: (json.dumps(good_answer(package)), timings))
    assert answer["ollama"] == timings and answer["attempts"] == 1


def test_check_reports_invented_ids_and_uncited_claims(package):
    bad = good_answer(package)
    bad["hypotheses"] = [{"statement": "it was the CDN", "evidence_ids": ["INC-999"]},
                         {"statement": "no source", "evidence_ids": []}]
    errors, _ = check_answer(bad, package)
    assert any("INC-999" in p for p in errors) and any("cites no evidence" in p for p in errors)


def test_check_reports_a_failure_when_context_is_missing(quiet_package):
    answer = {"likely_origin_failure": "Database pool", "hypotheses": [], "recommended_checks": [], "leads": []}
    errors, form = check_answer(answer, quiet_package)
    assert any("missing context" in p for p in errors) and form == []
    answer["likely_origin_failure"] = None
    assert check_answer(answer, quiet_package) == ([], [])


def test_invalid_json_is_retried_once_then_reported(package):
    replies = iter(["not json", json.dumps(good_answer(package))])
    assert investigate(package, model="fake", chat=lambda *a: next(replies))["check"]["valid"]
    with pytest.raises(LLMBadOutput):
        investigate(package, model="fake", chat=lambda *a: "still not json")


def test_unreachable_ollama_is_a_clear_error(package):
    with pytest.raises(LLMUnavailable):
        investigate(package, model="fake", url="http://127.0.0.1:9", chat=__import__("app.llm").llm.ollama_chat)


def test_prompt_has_no_reference_rule_and_copies_the_evidence_path():
    from app.llm import SYSTEM_PROMPT
    assert "if there is no reference: write no \"why\" lead from past incidents" in SYSTEM_PROMPT
    assert "Copy each symptom's path exactly as shown in the evidence" in SYSTEM_PROMPT


def test_prompt_keeps_the_failure_apart_from_past_underlying_causes():
    from app.llm import SYSTEM_PROMPT
    # likely_origin_failure is the failure, never the reason; past underlying causes are only checks to verify
    assert "never say why it happened" in SYSTEM_PROMPT.lower()
    assert "never present it as today's cause" in SYSTEM_PROMPT
    assert 'kind "why": possible reasons why the failure happened today' in SYSTEM_PROMPT
    # what each level means: none is a confirmation
    assert "No level is a confirmation" in SYSTEM_PROMPT
    assert "already been seen on this service" in SYSTEM_PROMPT
    assert "candidate to verify before trusting it" in SYSTEM_PROMPT


def test_incidents_are_labelled_by_type_against_the_reference_without_a_zone_label():
    from app.llm import _incident
    reference = {"evidence_id": "INC-001", "failure_type": "db_pool_exhaustion", "root_service": "payment"}
    same = {"evidence_id": "INC-005", "failure_type": "db_pool_exhaustion", "root_service": "payment", "text": "t"}
    other = {"evidence_id": "INC-002", "failure_type": "api_timeout", "root_service": "payment", "text": "t"}
    origin_failure = {"service": "payment"}
    assert 'incident_type="reference"' in _incident({**reference, "text": "t"}, 0.78, origin_failure, reference)
    low_same = _incident(same, 0.40, origin_failure, reference)
    assert 'incident_type="same type"' in low_same and 'similarity="0.40"' in low_same
    different = _incident(other, 0.56, origin_failure, reference)
    assert 'incident_type="different type"' in different
    for text in (low_same, different):
        assert not any(word in text for word in ("likely", "possible", "weak", "strong", "relevance"))


def test_without_a_reference_incidents_have_no_type():
    from app.llm import _incident
    doc = {"evidence_id": "INC-003", "failure_type": "memory_exhaustion", "root_service": "order", "text": "t"}
    text = _incident(doc, 0.30, {"service": "payment"}, None)
    assert "incident_type" not in text and 'service="other service"' in text


def test_prompt_names_the_reference_and_keeps_other_failures_as_alternatives(package, quiet_package):
    from app.llm import SYSTEM_PROMPT
    user = build_messages(package)[1]["content"]
    reference = package.knowledge.reference
    assert reference is not None and reference["root_service"] == package.origin_failure["service"]
    assert f"Reference: {reference['evidence_id']} ({reference['failure_type']})" in user
    assert "Reference: none" in build_messages(quiet_package)[1]["content"]
    assert '"different type": another failure. Only in "alternative" leads.' in SYSTEM_PROMPT
    assert "Use only their failure, never their underlying\n   cause" in SYSTEM_PROMPT
    assert "has a low similarity" in SYSTEM_PROMPT and '"weak"' not in SYSTEM_PROMPT


def test_the_model_writes_no_observed_facts_and_cites_a_subset_of_what_entered(package):
    from app.llm import SYSTEM_PROMPT
    assert "observed_facts" not in answer_schema(package.allowed_ids)["properties"]
    assert "observed_facts" not in SYSTEM_PROMPT
    answer = investigate(package, model="fake", chat=lambda *a: json.dumps(good_answer(package)))
    retrieved = {item["id"] for item in answer["retrieved_evidence"]}
    assert "observed_facts" not in answer and package.allowed_ids < retrieved   # the prompt is bounded
    assert {e["doc_id"] for e in package.timeline} <= retrieved                 # every log stays a fact
    assert set(answer["evidence_ids"]) <= package.allowed_ids


def test_retrieved_evidence_gives_each_id_its_role(package):
    from app.llm import retrieved_evidence
    roles = {item["id"]: item["role"] for item in retrieved_evidence(package)}
    assert roles[package.origin_failure["doc_id"]] == "origin failure"
    assert all(roles[e["doc_id"]] == "explained symptom" for e in package.symptoms)
    assert roles[package.knowledge.reference["evidence_id"]] == "reference"
    assert all(roles[doc["evidence_id"]] == "rule" for doc, _ in package.knowledge.adrs)


def test_hypotheses_must_cite_the_failure_and_the_reference_and_be_two(package):
    answer = good_answer(package)
    reference = package.knowledge.reference["evidence_id"]
    answer["hypotheses"] = [{"statement": "something broke", "evidence_ids": [package.symptoms[0]["doc_id"]]}]
    answer["recommended_checks"].append({"statement": "see the reference", "evidence_ids": [reference]})
    errors, form = check_answer(answer, package)
    # cited only in a check is not enough (10/12); missing from the hypotheses is a missing part: form (11/12)
    assert errors == []
    assert any("origin failure" in p and "not cited in the hypotheses" in p for p in form)
    assert any("reference incident" in p and "not cited in the hypotheses" in p for p in form)
    assert "1 hypotheses instead of two (the failure, the propagation)" in form


def test_checks_as_plain_strings_are_reported_not_crashed(package):
    answer = good_answer(package)
    answer["recommended_checks"] = ["Inspect pool saturation"]
    answer["leads"] = answer["leads"] + ["a lead as text"]
    errors, _ = check_answer(answer, package)
    assert any("recommended_checks" in p and "not an object" in p for p in errors)
    assert any("leads" in p and "not an object" in p for p in errors)


def test_prompt_defines_checks_as_suggestions_and_the_order_of_the_leads():
    from app.llm import SYSTEM_PROMPT
    assert "suggestions of where the engineer can look to confirm or refute the hypotheses" in SYSTEM_PROMPT
    assert "never a specific tool, dashboard or command" in SYSTEM_PROMPT
    assert '"<ADR id> requires <rule>: check whether <rule> was respected"' in SYSTEM_PROMPT
    assert 'the last "why" lead starts with "If none of these underlying causes is\n      confirmed"' in SYSTEM_PROMPT
    assert 'after all the "why" leads' in SYSTEM_PROMPT
    # the model no longer writes the uncertainty sentence
    assert "Format: \"<Level>" not in SYSTEM_PROMPT and "uncertainty" not in answer_schema(set())["properties"]


def test_the_open_lead_closes_the_why_leads_when_there_is_a_reference(package):
    answer = good_answer(package)
    answer["leads"] = answer["leads"][:1] + answer["leads"][2:]
    errors, form = check_answer(answer, package)
    assert errors == [] and any("open lead" in p for p in form)


def test_check_ignores_http_statuses_and_sentences_about_past_incidents():
    # both false alarms of the v7 smoke test (10/12)
    from types import SimpleNamespace
    from app.llm import _unobserved_services
    package = SimpleNamespace(affected_services={"observed": ["order", "payment"], "possible": ["gateway"]})
    v7_failure = ("The origin failure is a database connection pool exhaustion on payment, observed between "
                  "2026-08-19T13:08:00.000Z and 2026-08-19T13:20:32.568Z. This matches the reference incident "
                  "INC-001 (similarity 0.78) where payment database connection pool exhaustion caused timeouts "
                  "and 5xx errors in order and notification services.")
    v7_propagation = "The failure propagated to order via the chain order -> payment, causing 502 Bad Gateway errors."
    assert _unobserved_services(v7_failure, package) == []
    assert _unobserved_services(v7_propagation, package) == []
    # a claim about today is still caught, also after a decimal number
    assert _unobserved_services("Errors reached 0.5 per second. gateway is down too.", package) == ["gateway"]


def test_a_check_that_uses_an_underlying_cause_is_a_form_problem(package):
    answer = good_answer(package)
    answer["recommended_checks"].append({"statement": "Check if the exhaustion was caused by a traffic spike "
                                         "(as in the reference)", "evidence_ids": [package.origin_failure["doc_id"]]})
    errors, form = check_answer(answer, package)
    assert errors == [] and any("belongs in the 'why' leads" in p for p in form)


def test_missing_alternative_leads_are_a_form_problem(package):
    other = different_type_incident(package)
    answer = good_answer(package)
    answer["leads"] = [lead for lead in answer["leads"] if lead["kind"] == "why"]
    errors, form = check_answer(answer, package)
    assert errors == [] and any("no 'alternative' lead" in p and other in p for p in form)


def test_check_flags_services_not_observed_today_unless_hedged():
    from types import SimpleNamespace
    from app.llm import _unobserved_services
    package = SimpleNamespace(affected_services={"observed": ["order", "payment"], "possible": ["gateway"]})
    v4 = ("The payment service's database connection pool is exhausted, causing timeouts and 5xx errors in "
          "order and notification services. This failure started at 13:08:00Z.")
    assert _unobserved_services(v4, package) == ["notification"]     # the claim found in the v4 smoke test
    assert _unobserved_services("The gateway may also be affected (graph only).", package) == []
    assert _unobserved_services("Inspect the inventory pool in order to confirm it.", package) == ["inventory"]


def test_open_lead_is_recognised_by_its_start_not_by_the_exact_words(package):
    answer = good_answer(package)
    answer["leads"][1]["statement"] = ("If none of the above underlying causes is confirmed, "
                                       "check what changed just before 13:08")
    assert check_answer(answer, package) == ([], [])


def test_retrieved_evidence_reports_similarity_hops_and_paths(package):
    from app.llm import retrieved_evidence
    items = {item["id"]: item for item in retrieved_evidence(package)}
    failure = items[package.origin_failure["doc_id"]]
    assert failure["propagation_hops"] == 0 and failure["propagation_path"] == ["payment"]
    assert isinstance(failure["similarity"], float)
    gateway = next(items[e["doc_id"]] for e in package.symptoms if e["service"] == "gateway")
    assert gateway["propagation_path"] == ["gateway", "order", "payment"] and gateway["propagation_hops"] == 2
    reference = items[package.knowledge.reference["evidence_id"]]
    assert reference["proximity_hops"] == 0


def test_explained_symptoms_show_their_path_in_the_prompt(package):
    from app.llm import SYSTEM_PROMPT
    user = build_messages(package)[1]["content"]
    assert 'path="gateway -> order -> payment"' in user
    assert "it does not prove it" in SYSTEM_PROMPT
    assert "never attribute them to it" in SYSTEM_PROMPT


def test_prompt_is_zero_shot_with_no_real_incident_service_or_failure_in_its_examples():
    import re
    from app.llm import SYSTEM_PROMPT
    from data.topology import SERVICES
    # Placeholders only: a real example could hint at the answer of a development or test case.
    assert not re.search(r"\b(INC|ADR|LOG)-\d", SYSTEM_PROMPT)
    words = set(re.findall(r"[a-z]+", SYSTEM_PROMPT.lower()))
    assert not (set(SERVICES) - {"order"}) & words   # "order" is also an English word ("in this order")
    assert not {"pool", "batch", "provider", "campaign"} & words
    assert "e.g." not in SYSTEM_PROMPT and "Example" not in SYSTEM_PROMPT


def test_prompt_asks_for_two_hypotheses_the_second_citing_the_symptoms():
    from app.llm import SYSTEM_PROMPT
    assert "hypotheses: exactly two, using only the evidence package" in SYSTEM_PROMPT
    assert "Cite the\n      ORIGIN FAILURE log and the symptoms' log groups." in SYSTEM_PROMPT


def test_different_type_incidents_are_errors_in_hypotheses_checks_and_why_leads(package):
    # the error of the 9/12 smoke test: underlying causes of different-type incidents used as checks
    other = different_type_incident(package)
    for field, item in (("hypotheses", {"statement": "maybe", "evidence_ids": [other]}),
                        ("recommended_checks", {"statement": f"check if {other}'s cause happened today",
                                                "evidence_ids": [other]}),
                        ("leads", {"kind": "why", "statement": f"{other} was caused by maintenance: check "
                                                              "whether it happened today",
                                   "evidence_ids": [other]})):
        answer = good_answer(package)
        answer[field] = answer[field] + [item]
        errors, _ = check_answer(answer, package)
        assert any(other in p for p in errors), field


def test_an_alternative_lead_uses_only_the_failure_of_a_different_type_incident(package):
    other = different_type_incident(package)
    answer = good_answer(package)
    assert any(lead["kind"] == "alternative" and other in lead["evidence_ids"] for lead in answer["leads"])
    assert check_answer(answer, package) == ([], [])
    answer["leads"][-1]["statement"] = f"{other} was caused by provider maintenance: check whether it happened today"
    errors, form = check_answer(answer, package)
    # breaks rule 6 but says nothing false: form (criterion of 11/12)
    assert errors == []
    assert any("underlying cause" in p for p in form) and any("does not start with" in p for p in form)


def test_form_problems_do_not_make_the_answer_invalid(package):
    adr = package.knowledge.adrs[0][0]["evidence_id"]
    answer = good_answer(package)
    answer["leads"].insert(1, {"kind": "why", "statement": f"Check if {adr} requires a review",
                               "evidence_ids": [adr]})
    other = different_type_incident(package)
    answer["leads"].insert(0, {"kind": "alternative", "statement": "If the failure is not confirmed, check "
                               f"for a timeout, as in {other}", "evidence_ids": [other]})
    result = investigate(package, model="fake", chat=lambda *a: json.dumps(answer))["check"]
    assert result["valid"] and result["errors"] == []
    assert any("check whether" in p for p in result["form"])
    assert any("after an 'alternative'" in p for p in result["form"])


def test_the_code_writes_the_second_problem_into_the_uncertainty_sentence(package):
    from types import SimpleNamespace
    from app.llm import uncertainty_sentence
    reasons = ["the most similar past incident is only partly similar",
               "possible second problem: 1 symptom(s) (LOG-B on order, waiting on payment) are not explained"]
    flagged = SimpleNamespace(uncertainty={"level": "possible", "reasons": reasons})
    assert uncertainty_sentence(flagged) == f"Possible: {reasons[0]}; {reasons[1]}."
    assert uncertainty_sentence(SimpleNamespace(uncertainty={"level": "missing_context", "reasons": ["x"]})) \
        == "Missing context: x."


def test_the_engineer_sees_only_a_warning_for_errors_never_the_form_problems(package):
    from app.llm import UNSUPPORTED_WARNING, for_engineer
    clean = for_engineer(investigate(package, model="fake", chat=lambda *a: json.dumps(good_answer(package))))
    assert clean["warning"] is None
    assert not {"check", "attempts", "ollama"} & set(clean)
    answer = good_answer(package)
    answer["hypotheses"][0]["evidence_ids"].append("INC-999")            # an error
    answer["leads"] = [lead for lead in answer["leads"] if lead["kind"] == "why"]   # a form problem
    full = investigate(package, model="fake", chat=lambda *a: json.dumps(answer))
    assert full["check"]["form"]                                          # kept for the evaluation
    shown = for_engineer(full)
    assert shown["warning"]["message"] == UNSUPPORTED_WARNING
    assert any("INC-999" in p for p in shown["warning"]["problems"])
    assert not any("alternative" in p for p in shown["warning"]["problems"])


def test_a_reference_named_in_the_text_but_not_cited_is_a_form_problem(package):
    # the v7-v8 smoke test: "This matches the reference incident INC-001 ..." with only the log among the ids
    reference = package.knowledge.reference["evidence_id"]
    answer = good_answer(package)
    answer["hypotheses"][0] = {"statement": f"This matches the reference incident {reference} on payment",
                               "evidence_ids": [package.origin_failure["doc_id"]]}
    errors, form = check_answer(answer, package)
    assert errors == [] and any("named in the hypotheses but not among their evidence_ids" in p for p in form)


def test_an_incident_presented_with_the_wrong_failure_is_an_error(package):
    # the 10/12 smoke test: "check for auth_failure on notification, as in INC-012 and INC-007" (memory_exhaustion)
    from app.llm import _incident_types
    types = _incident_types(package)
    incidents = {doc["evidence_id"]: doc["failure_type"] for doc, _ in package.knowledge.incidents}
    other = different_type_incident(package)
    reference = package.knowledge.reference["evidence_id"]
    wrong_failure = incidents[reference]          # the reference's failure, not the other incident's
    assert wrong_failure != incidents[other]
    answer = good_answer(package)
    assert check_answer(answer, package)[0] == []
    answer["leads"].append({"kind": "alternative", "statement": f"If the pool exhaustion on payment is not "
                            f"confirmed, check for {wrong_failure} on payment, as in {other}",
                            "evidence_ids": [other]})
    errors, _ = check_answer(answer, package)
    assert any(f"presents {other} as {wrong_failure}" in p for p in errors)
    assert types[other] == "different type"


def test_a_sentence_that_names_no_failure_type_is_not_judged(package):
    from app.llm import _wrong_incident_types
    reference = package.knowledge.reference["evidence_id"]
    assert _wrong_incident_types(f"This matches {reference} on payment", package) == []


def test_a_required_id_missing_from_the_hypotheses_is_a_form_problem(package):
    # missing part, nothing false (criterion of 11/12); a hypothesis citing nothing stays an error
    reference = package.knowledge.reference["evidence_id"]
    answer = good_answer(package)
    answer["hypotheses"][0] = {"statement": "the pool of payment is exhausted",
                               "evidence_ids": [package.origin_failure["doc_id"]]}
    errors, form = check_answer(answer, package)
    assert errors == [] and any(f"reference incident {reference} is not cited" in p for p in form)
    answer["hypotheses"][1]["evidence_ids"] = []
    errors, _ = check_answer(answer, package)
    assert any("cites no evidence" in p for p in errors)


def test_knowledge_first_moves_past_knowledge_before_todays_logs(package):
    default = build_messages(package)[1]["content"]
    swapped = build_messages(package, "knowledge-first")[1]["content"]
    assert swapped.index("PAST INCIDENTS") < swapped.index("ACCEPTED ARCHITECTURE") < swapped.index("ORIGIN FAILURE")
    assert swapped.index("ORIGIN FAILURE") < swapped.index("SYMPTOMS EXPLAINED") < swapped.index("AFFECTED SERVICES")
    assert swapped.startswith("INVESTIGATION") and swapped != default
    assert sorted(swapped.splitlines()) == sorted(default.splitlines())   # same content, only the order changes


def test_unknown_evidence_order_is_refused(package):
    with pytest.raises(ValueError):
        build_messages(package, "random")


def test_ollama_timeout_comes_from_the_environment(monkeypatch):
    from app.llm import TIMEOUT_S, ollama_timeout
    monkeypatch.delenv("OLLAMA_TIMEOUT", raising=False)
    monkeypatch.setattr("app.llm.load_env_file", lambda: None)
    assert ollama_timeout() == TIMEOUT_S
    monkeypatch.setenv("OLLAMA_TIMEOUT", "1800")
    assert ollama_timeout() == 1800
    for bad in ("ten", "0", "-5"):
        monkeypatch.setenv("OLLAMA_TIMEOUT", bad)
        with pytest.raises(ValueError):
            ollama_timeout()
