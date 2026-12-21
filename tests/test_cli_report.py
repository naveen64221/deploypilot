from deploypilot import report, rules
from deploypilot.cli import main

from .conftest import CASES, case


def test_cli_analyzes_log_file_without_key(capsys, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(["analyze", "--no-llm", "--log", str(CASES / "workflow_bad_action.log")]) == 0
    assert "workflow_config" in capsys.readouterr().out


def test_cli_needs_input():
    assert main(["analyze"]) == 2


def test_markdown_report_has_marker_and_sections():
    md = report.markdown(rules.classify(case("pip_version_not_found")), "o/r CI #3")
    assert md.startswith(report.MARKER)
    assert "**Root cause:**" in md and "How to fix" in md and "```text" in md


def test_dotenv_is_loaded_but_real_env_wins(tmp_path, monkeypatch):
    from deploypilot.config import load_dotenv

    (tmp_path / ".env").write_text("# comment\nDP_A=from_file\nDP_B='quoted'\n")
    monkeypatch.setenv("DP_A", "from_env")
    monkeypatch.delenv("DP_B", raising=False)
    load_dotenv(str(tmp_path / ".env"))
    import os

    assert os.environ["DP_A"] == "from_env" and os.environ["DP_B"] == "quoted"
    monkeypatch.delenv("DP_B")
