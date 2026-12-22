import pytest

from agent.test_generator import SUPPORTED_TEST_TYPES, generate_test_cases, parse_test_cases


def test_parses_reply_wrapped_in_code_fence():
    reply = '```json\n[{"name": "Title", "test_type": "page_title", "expected_result": "The title is present"}]\n```'
    assert parse_test_cases(reply)[0]["test_type"] == "page_title"


def test_parses_reply_with_surrounding_text():
    reply = 'Here you go:\n[{"name": "HTTPS", "test_type": "https_security", "expected_result": "The site uses HTTPS"}]\nGood luck!'
    assert parse_test_cases(reply)[0]["test_type"] == "https_security"


def test_drops_unsupported_incomplete_and_missing_result_cases():
    reply = """[
        {"name": "Login", "test_type": "login", "expected_result": "Login works"},
        {"test_type": "page_load", "expected_result": "Loads"},
        {"name": "Missing result", "test_type": "page_load"},
        {"name": "Load", "test_type": "page_load", "expected_result": "The page loads successfully"}
    ]"""
    assert parse_test_cases(reply) == [{"name": "Load", "test_type": "page_load", "expected_result": "The page loads successfully"}]


@pytest.mark.parametrize("reply", [
    "Sorry, I cannot do that.",
    "[not valid json]",
    '[{"name": "Login", "test_type": "login", "expected_result": "Login works"}]',
])
def test_rejects_unusable_replies(reply):
    with pytest.raises(ValueError):
        parse_test_cases(reply)


def test_fallback_cases_use_supported_types():
    for test_case in generate_test_cases("https://example.com"):
        assert test_case["test_type"] in SUPPORTED_TEST_TYPES


def test_expanded_types_are_supported():
    assert {"element_presence", "text_presence", "click", "fill_input"}.issubset(set(SUPPORTED_TEST_TYPES))
