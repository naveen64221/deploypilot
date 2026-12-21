"""Command line.

  python -m deploypilot analyze --log evals/cases/pytest_assertion.log
  python -m deploypilot analyze --repo owner/name --run 123456789 --comment --summary
"""

import argparse
import os
import sys
from dataclasses import replace

from . import report
from .agent import Agent
from .config import load_settings
from .github import GitHubClient
from .sources import GitHubRun, LocalLog


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="deploypilot", description="Explain why a CI run failed.")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("analyze", help="Diagnose a failed run or a log file")
    a.add_argument("--log", help="Path to a CI log file")
    a.add_argument("--repo-dir", help="Local checkout, so the agent can read files (with --log)")
    a.add_argument("--repo", help="GitHub repository, owner/name")
    a.add_argument("--run", type=int, help="Workflow run ID")
    a.add_argument("--no-llm", action="store_true", help="Use only the rule-based classifier")
    a.add_argument("--json", action="store_true", help="Print JSON instead of text")
    a.add_argument("--comment", action="store_true", help="Post the diagnosis on the PR (or commit)")
    a.add_argument("--summary", action="store_true", help="Write it to the GitHub Actions job summary")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = load_settings()
    if args.no_llm:
        settings = replace(settings, anthropic_api_key="")

    gh = None
    if args.log:
        with open(args.log, encoding="utf-8", errors="replace") as f:
            source = LocalLog(f.read(), repo_dir=args.repo_dir, name=os.path.basename(args.log))
    elif args.repo and args.run:
        gh = GitHubClient(settings.github_token)
        source = GitHubRun(gh, args.repo, args.run)
    else:
        print("Give --log FILE, or --repo OWNER/NAME --run ID", file=sys.stderr)
        return 2

    if not settings.llm_enabled:
        print("(No ANTHROPIC_API_KEY: using the rule-based classifier.)", file=sys.stderr)

    diagnosis = Agent(settings).diagnose(source)
    print(diagnosis.model_dump_json(indent=2) if args.json else report.terminal(diagnosis))

    body = report.markdown(diagnosis, source.title)
    if args.summary and os.getenv("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(body + "\n")
    if args.comment and gh and isinstance(source, GitHubRun):
        url = gh.comment(source.repo, body, pr_number=source.pr_number, sha=source.sha)
        print(f"Commented: {url}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
