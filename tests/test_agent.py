from pathlib import Path

from deploypilot.agent import Agent
from deploypilot.sources import LocalLog

from .conftest import case, settings, text, tool_use

DIAGNOSIS = {
    "category": "dependency_install",
    "root_cause": "requests==9.9.9 does not exist on PyPI.",
    "confidence": 0.95,
    "evidence": ["ERROR: No matching distribution found for requests==9.9.9"],
    "fix_steps": ["Pin requests==2.32.3 in requirements.txt"],
    "files_to_change": ["requirements.txt"],
    "patch": "-requests==9.9.9\n+requests==2.32.3",
}


def test_agent_uses_tools_then_submits(fake_claude, tmp_path: Path):
    (tmp_path / "requirements.txt").write_text("fastapi==0.115.0\nrequests==9.9.9\n")
    claude = fake_claude(
        [text("Let me check the requirements."), tool_use("read_file", {"path": "requirements.txt"}, "a")],
        [tool_use("search_log", {"job_id": 1, "pattern": "requests"}, "b")],
        [tool_use("submit_diagnosis", DIAGNOSIS, "c")],
    )
    source = LocalLog(case("pip_version_not_found"), repo_dir=str(tmp_path))
    d = Agent(settings(), client=claude).diagnose(source)

    assert d.source == "llm"
    assert d.category == "dependency_install"
    assert d.tool_calls == 2
    assert d.input_tokens == 300 and d.output_tokens == 60
    # The agent sent the file content back to the model as a tool result.
    second_request = claude.requests[1]["messages"][-1]["content"][0]
    assert second_request["type"] == "tool_result" and "requests==9.9.9" in second_request["content"]
    # The first prompt includes the rules' guess and the log excerpt.
    assert "dependency_install" in claude.requests[0]["messages"][0]["content"]


def test_last_step_forces_submit(fake_claude):
    claude = fake_claude(
        [tool_use("search_log", {"job_id": 1, "pattern": "x"}, "a")],
        [tool_use("search_log", {"job_id": 1, "pattern": "y"}, "b")],
        [tool_use("submit_diagnosis", DIAGNOSIS, "c")],
    )
    Agent(settings(max_steps=3), client=claude).diagnose(LocalLog(case("pip_version_not_found")))
    assert [t["name"] for t in claude.requests[-1]["tools"]] == ["submit_diagnosis"]
    assert len(claude.requests[0]["tools"]) == 4


def test_invalid_submission_is_sent_back_for_correction(fake_claude):
    bad = dict(DIAGNOSIS, category="cosmic_rays")
    claude = fake_claude([tool_use("submit_diagnosis", bad, "a")], [tool_use("submit_diagnosis", DIAGNOSIS, "b")])
    d = Agent(settings(), client=claude).diagnose(LocalLog(case("pip_version_not_found")))
    assert d.category == "dependency_install"
    error = claude.requests[1]["messages"][-1]["content"][0]
    assert error["is_error"] is True


def test_falls_back_to_rules_when_model_fails(fake_claude):
    claude = fake_claude(RuntimeError("API down"))
    d = Agent(settings(), client=claude).diagnose(LocalLog(case("ruff_lint")))
    assert d.source == "rules"
    assert d.category == "lint_or_format"
    assert "AI analysis unavailable" in d.root_cause


def test_no_key_means_rules_only():
    d = Agent(settings(key="")).diagnose(LocalLog(case("node_heap_oom")))
    assert d.source == "rules" and d.category == "out_of_memory"


def test_secrets_never_reach_the_model(fake_claude):
    claude = fake_claude([tool_use("submit_diagnosis", dict(DIAGNOSIS, category="test_failure"), "a")])
    Agent(settings(), client=claude).diagnose(LocalLog(case("jest_failure_with_secret")))
    assert "sk-ant-api03" not in str(claude.requests)


def test_read_file_cannot_escape_repo(tmp_path: Path):
    (tmp_path / "repo").mkdir()
    (tmp_path / "secret.txt").write_text("top secret")
    source = LocalLog("log", repo_dir=str(tmp_path / "repo"))
    assert source.read_file("../secret.txt") == "Refused: path is outside the repository."


def test_thinking_blocks_are_sent_back_with_signature(fake_claude):
    from types import SimpleNamespace

    thinking = SimpleNamespace(type="thinking", thinking="The pin looks wrong.", signature="sig123")
    claude = fake_claude(
        [thinking, tool_use("search_log", {"job_id": 1, "pattern": "requests"}, "a")],
        [tool_use("submit_diagnosis", DIAGNOSIS, "b")],
    )
    Agent(settings(), client=claude).diagnose(LocalLog(case("pip_version_not_found")))
    sent = claude.requests[1]["messages"][1]["content"][0]
    assert sent == {"type": "thinking", "thinking": "The pin looks wrong.", "signature": "sig123"}
