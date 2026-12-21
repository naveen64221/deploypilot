from deploypilot import logs

from .conftest import case


def test_strips_timestamps_and_colours():
    lines = logs.clean("2026-12-21T22:05:00.1000000Z \x1b[31mERROR: boom\x1b[0m")
    assert lines == ["ERROR: boom"]


def test_redacts_common_secrets():
    text = ("token ghp_" + "a" * 36 + " key sk-ant-api03-" + "b" * 30 + " aws AKIA" + "C" * 16
            + " password=hunter2hunter2 Authorization: Bearer " + "d" * 40)
    out = logs.redact(text)
    for secret in ("ghp_aaaa", "sk-ant-api03-bbb", "AKIACCCC", "hunter2", "dddddddd"):
        assert secret not in out
    assert "[REDACTED_GITHUB_TOKEN]" in out and "[REDACTED_ANTHROPIC_KEY]" in out


def test_excerpt_keeps_error_lines_with_line_numbers():
    big = "\n".join(f"step {i} ok" for i in range(5000)) + "\nE   AssertionError: 1 != 2\n" + "\n".join(
        f"cleanup {i}" for i in range(100))
    out = logs.excerpt(big, max_chars=4000)
    assert "AssertionError" in out
    assert "5001|" in out  # original line number kept
    assert len(out) <= 4100
    assert "step 10 ok" not in out


def test_excerpt_of_real_case_redacts_secret():
    out = logs.excerpt(case("jest_failure_with_secret"))
    assert "sk-ant-api03" not in out
    assert "formatPrice" in out


def test_search_handles_invalid_regex():
    assert "No lines match" in logs.search("hello", "([")
    assert "1| hello" in logs.search("hello\nworld", "hel")
