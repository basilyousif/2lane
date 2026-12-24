import pytest

from gateway.routing import choose_route


@pytest.mark.parametrize(
    "mode,task,length,expected_profile,expected_reason",
    [
        ("auto", "extract", 12, "fast", "short_extraction_or_classification"),
        ("auto", "classify", 240, "fast", "short_extraction_or_classification"),
        ("auto", "classify", 241, "strong", "prompt_exceeds_fast_limit"),
        ("auto", "reason", 20, "strong", "general_or_reasoning_task"),
        ("auto", "general", 20, "strong", "general_or_reasoning_task"),
        ("fast", "reason", 241, "fast", "explicit_profile"),
        ("strong", "classify", 20, "strong", "explicit_profile"),
    ],
)
def test_policy(mode, task, length, expected_profile, expected_reason):
    route = choose_route(mode, task, "a" * length)
    assert (route.profile, route.reason) == (expected_profile, expected_reason)
