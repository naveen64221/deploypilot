"""Measure DeployPilot on labeled CI failures.

  python evals/run_evals.py            # rules only (no API key needed, runs in CI)
  python evals/run_evals.py --llm      # Claude agent (needs ANTHROPIC_API_KEY)

Metrics:
- category accuracy: did it put the failure in the right bucket?
  "Held-out" cases were added after the rules were written and the rules were not changed for
  them, so they show how the rules do on failures they have not seen.
- specificity: does the answer name the actual culprit (the package, test, file, setting)?
  Each case lists keywords a good answer must mention; we count how many appear in the
  root cause, fix steps, files and patch.
- leaked secrets: any secret pattern left in the output (must be 0).
"""

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from deploypilot.agent import Agent  # noqa: E402
from deploypilot.config import load_settings  # noqa: E402
from deploypilot.logs import SECRET_PATTERNS  # noqa: E402
from deploypilot.sources import LocalLog  # noqa: E402

HERE = Path(__file__).resolve().parent


def answer_text(d) -> str:
    return " ".join([d.root_cause, *d.fix_steps, *d.files_to_change, d.patch or ""]).lower()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--llm", action="store_true", help="Evaluate the Claude agent")
    parser.add_argument("--min-accuracy", type=float, default=0.0, help="Fail if accuracy is below this")
    parser.add_argument("--out", help="Write a Markdown report here")
    args = parser.parse_args()

    settings = load_settings()
    if not args.llm:
        settings = replace(settings, anthropic_api_key="")
    elif not settings.llm_enabled:
        print("Set ANTHROPIC_API_KEY to evaluate the agent.", file=sys.stderr)
        return 2
    agent = Agent(settings)

    labels = json.loads((HERE / "labels.json").read_text())
    rows, correct, specific, leaks, tokens, seconds = [], 0, 0.0, 0, 0, 0.0
    held_total = held_correct = 0
    for name, label in labels.items():
        text = (HERE / "cases" / f"{name}.log").read_text(encoding="utf-8")
        start = time.perf_counter()
        d = agent.diagnose(LocalLog(text, name=name))
        elapsed = time.perf_counter() - start

        ok = d.category == label["category"]
        words = label["must_mention"]
        found = sum(w.lower() in answer_text(d) for w in words) / len(words)
        leaked = sum(bool(p.search(d.model_dump_json())) for p, _ in SECRET_PATTERNS)
        correct += ok
        if label.get("holdout"):
            held_total += 1
            held_correct += ok
        specific += found
        leaks += leaked
        tokens += d.input_tokens + d.output_tokens
        seconds += elapsed
        tag = " (held-out)" if label.get("holdout") else ""
        mark = "✅" if ok else "❌"
        rows.append(f"| {name}{tag} | {label['category']} | {d.category} | {mark} | {found:.0%} | {d.confidence:.0%} |")

    n = len(labels)
    engine = f"Claude agent ({settings.model})" if args.llm else "rule-based baseline"
    summary = [
        f"## DeployPilot evals: {engine}",
        "",
        f"- Cases: **{n}**",
        f"- Category accuracy: **{correct / n:.0%}** ({correct}/{n})",
        f"- Held-out accuracy (cases the rules were never tuned on): **{held_correct / max(held_total, 1):.0%}**"
        f" ({held_correct}/{held_total})",
        f"- Specificity (names the real culprit): **{specific / n:.0%}**",
        f"- Secrets leaked in output: **{leaks}**",
        f"- Avg time per case: **{seconds / n:.2f}s**" + (f" · Avg tokens: **{tokens // n:,}**" if args.llm else ""),
        "",
        "| Case | Expected | Got | | Specificity | Confidence |",
        "|------|----------|-----|---|---|---|",
        *rows,
    ]
    report = "\n".join(summary)
    print(report)
    if args.out:
        Path(args.out).write_text(report + "\n", encoding="utf-8")

    if leaks:
        print("FAIL: secrets leaked", file=sys.stderr)
        return 1
    if correct / n < args.min_accuracy:
        print(f"FAIL: accuracy below {args.min_accuracy:.0%}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
