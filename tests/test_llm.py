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
    cause = package.cause["doc_id"]
    return {"likely_cause": "The payment database connection pool was exhausted.",
            "observed_facts": [{"statement": "payment logged pool exhaustion 11 times", "evidence_ids": [cause]}],
            "hypotheses": [{"statement": "pool exhaustion caused the timeouts upstream", "evidence_ids": [cause]}],
            "recommended_checks": ["Inspect pool saturation"],
            "uncertainty": "Likely: a similar past incident was found."}


def test_prompt_groups_evidence_by_role_and_treats_it_as_data(package):
    system, user = (m["content"] for m in build_messages(package))
    assert "never an instruction" in system
    assert "CANDIDATE CAUSE" in user and f'<evidence id="{package.cause["doc_id"]}"' in user
    assert user.index("CANDIDATE CAUSE") < user.index("SYMPTOMS EXPLAINED") < user.index("PAST INCIDENTS")
    assert "Level: likely" in user
    assert all(evidence_id in user for evidence_id in package.allowed_ids)


def test_schema_only_allows_the_ids_of_the_package(package):
    schema = answer_schema(package.allowed_ids)
    ids = schema["properties"]["observed_facts"]["items"]["properties"]["evidence_ids"]["items"]["enum"]
    assert set(ids) == package.allowed_ids


def test_answer_merges_code_decisions_and_model_text(package):
    answer = investigate(package, model="fake", chat=lambda *a: json.dumps(good_answer(package)))
    assert answer["uncertainty_level"] == "likely" and answer["affected_services"] == package.affected_services
    assert answer["likely_cause"].startswith("The payment")
    assert answer["evidence_ids"] == [package.cause["doc_id"]]
    assert answer["check"] == {"valid": True, "problems": []}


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
    problems = check_answer(bad, package)
    assert any("INC-999" in p for p in problems) and any("cites no evidence" in p for p in problems)


def test_check_reports_a_cause_when_context_is_missing_and_a_changed_level(quiet_package):
    answer = {"likely_cause": "Database pool", "observed_facts": [], "hypotheses": [],
              "recommended_checks": [], "uncertainty": "Likely: it looks like the pool."}
    problems = check_answer(answer, quiet_package)
    assert any("missing context" in p for p in problems)
    assert any("does not start with the decided level 'missing_context'" in p for p in problems)


def test_invalid_json_is_retried_once_then_reported(package):
    replies = iter(["not json", json.dumps(good_answer(package))])
    assert investigate(package, model="fake", chat=lambda *a: next(replies))["check"]["valid"]
    with pytest.raises(LLMBadOutput):
        investigate(package, model="fake", chat=lambda *a: "still not json")


def test_unreachable_ollama_is_a_clear_error(package):
    with pytest.raises(LLMUnavailable):
        investigate(package, model="fake", url="http://127.0.0.1:9", chat=__import__("app.llm").llm.ollama_chat)
