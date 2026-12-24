from benchmarks.run import CASES, matches, p95, summarize

import json


def test_workload_has_unique_ids_and_accepted_answers():
    cases = json.loads(CASES.read_text(encoding="utf-8"))
    assert len(cases) == len({case["id"] for case in cases}) == 32
    assert {case["task"] for case in cases} == {"extract", "classify", "reason", "general"}
    assert all(case["accepted"] and all(case["accepted"]) for case in cases)


def test_exact_answer_grading_normalizes_case_spacing_and_trailing_punctuation():
    assert matches("  JANE   Austen. ", ["Jane Austen"])
    assert matches("**YES**", ["yes"])
    assert not matches("The answer is 66.", ["66"])
    assert not matches("48", ["4"])


def test_p95_uses_nearest_rank():
    assert p95(list(range(1, 101))) == 95
    assert p95([]) is None


def test_summary_counts_errors_as_failed_answers():
    rows = [
        {"mode": mode, "profile": "strong", "passed": True, "first_text_ms": 10, "error": None}
        for mode in ("strong", "fast", "auto")
    ]
    rows.append({"mode": "auto", "passed": False, "first_text_ms": None, "error": "timeout"})
    assert summarize(rows)["auto"] == {
        "requests": 2, "passed": 1, "pass_rate_percent": 50.0, "errors": 1,
        "strong_responses": 1, "fallbacks": 0, "p95_first_text_ms": 10,
    }
