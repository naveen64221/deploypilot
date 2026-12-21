# DeployPilot

[![CI](https://github.com/naveen64221/deploypilot/actions/workflows/ci.yml/badge.svg)](https://github.com/naveen64221/deploypilot/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB)
![Claude](https://img.shields.io/badge/AI-Claude_tool_use-D97757)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)

**An AI agent that explains why your CI failed and how to fix it.**

When a GitHub Actions run fails, DeployPilot reads the failed job's log, investigates with tools
(searches the log, opens the workflow and source files at the failing commit), and comments on the
pull request with the root cause, the evidence lines, the fix and a suggested patch.

```
## 🤖 DeployPilot: why this run failed (naveen64221/deploypilot · CI #14)

Category: `test_failure` · Confidence: 🟢 92% · Job: test

Root cause: Cart.total() adds the discount instead of subtracting it (1 + discount),
so test_total_with_discount gets 44.0 instead of 36.0.

Evidence from the log
  E       assert 44.0 == 36.0
  FAILED demo/test_cart.py::test_total_with_discount - assert 44.0 == 36.0

How to fix
  1. In demo/cart.py, change (1 + self.discount) back to (1 - self.discount).

Suggested patch
  -        return round(subtotal * (1 + self.discount), 2)
  +        return round(subtotal * (1 - self.discount), 2)
```
<sub>Example comment. Exact wording varies per run.</sub>

## How it works

```
 failed run ──▶ GitHub API: failed jobs + logs
                     │
                     ▼
              clean + redact secrets ──▶ error-focused excerpt (10,000 lines → ~150)
                     │
          rule-based classifier (first guess, and fallback)
                     │
                     ▼
        ┌──────── Claude agent loop (max 6 steps) ────────┐
        │ tools: get_log_excerpt · search_log · read_file  │
        │ ends with submit_diagnosis (JSON schema)         │
        └──────────────────────────────────────────────────┘
                     │  validated with Pydantic, retried if invalid
                     ▼
     PR comment · job summary · CLI · web page · JSON API
```

- **Agent, not a single prompt.** Claude decides what to look at next. For a missing package it opens
  `requirements.txt`; for a failing test it opens the test and the code under test.
- **Structured output.** The answer is a tool call with a JSON schema (category, root cause,
  confidence, evidence, fix steps, files, patch), validated with Pydantic. An invalid answer is sent back
  to the model to correct. The last step forces `submit_diagnosis`, so the loop always ends.
- **Always answers.** No API key, API down, or bad output: DeployPilot falls back to the rule-based
  classifier and says so.
- **Cost control.** Logs are cut to an error-focused excerpt with line numbers, files are trimmed, and
  every diagnosis reports its tool calls and tokens.

## Evals

`evals/` has 18 labeled CI failures (pytest, Jest, Maven, TypeScript, pip, npm, pnpm, Go, Rust,
Docker, permissions, workflow YAML, out of memory, timeouts, network). Each case lists the category and
the keywords a good answer must mention (the package, test, file or setting at fault).

- **Category accuracy:** right failure type?
- **Held-out accuracy:** 4 cases added after the rules were written, with no rule changes for them.
- **Specificity:** does the answer name the actual culprit?
- **Secrets leaked:** must be 0. One case contains a fake API key.

| Engine | Accuracy | Held-out | Specificity | Leaks | Avg time | Avg tokens |
|--------|----------|----------|-------------|-------|----------|------------|
| Rule-based baseline | 78% (14/18) | 0% (0/4) | 44% | 0 | <0.01s | 0 |
| **Claude agent** (claude-sonnet-5-5) | **94% (17/18)** | **75% (3/4)** | **100%** | **0** | 6.7s | 4,335 |

<sub>One run on Dec 21, 2026. LLM results vary a little between runs. Full table: [evals/claude_results.md](evals/claude_results.md).</sub>

- The rules were written alongside the 14 tuned cases, so their accuracy there is optimistic. On
  held-out failures they score 0% and can only point at a matched line, not explain why.
- The agent named the real culprit in every case (the package, test, file or setting), and on
  failures it had never seen it reasoned from the evidence. For example, it noticed that `1999` vs
  `19990` is a factor of 10 and suspected cents/decimal handling, while saying it could not read the
  source and lowering its confidence.
- The one miss is debatable: Spring tests failed because no PostgreSQL was reachable. The label says
  `test_failure`; the agent answered `workflow_config` because the fix is adding a `services: postgres`
  block to the workflow. The label stays as it is. I did not change labels to raise the score.
- CI runs the rule baseline on every push as a regression test (no API key needed). The agent eval
  runs on demand: `python evals/run_evals.py --llm`.

## Security

- **Secret redaction** before anything reaches the model or a comment: GitHub, Anthropic, AWS and
  Slack tokens, bearer tokens, `password=`/`api_key=` values and private keys. Tested, and checked in
  every eval run.
- **Prompt injection:** log and file text is passed as data, and the system prompt tells the model it is
  never instructions. The model can only read; it cannot push code or run commands.
- **Least privilege:** the workflow gets `actions: read`, `contents: read` and comment permissions only.
  `read_file` cannot leave the repository (path traversal is blocked and tested).
- **Webhook:** every request must carry a valid `X-Hub-Signature-256` HMAC, compared in constant time.
- **Keys** come from environment variables or GitHub secrets; `.env` is gitignored. Gitleaks scans
  every commit; the fake keys in the eval logs are allowlisted by path.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate     # Windows Git Bash: source .venv/Scripts/activate
pip install -r requirements-dev.txt
cp .env.example .env                                   # add ANTHROPIC_API_KEY (optional), read automatically

pytest -q                                                       # 40 tests, no API key needed
python -m deploypilot analyze --log evals/cases/holdout_rust_panic.log
python -m deploypilot analyze --repo OWNER/REPO --run RUN_ID     # needs GITHUB_TOKEN
uvicorn deploypilot.api:app --port 8000                         # web page at http://localhost:8000
python evals/run_evals.py --llm                                 # evaluate the agent
```

Docker: `docker build -t deploypilot . && docker run -p 8000:8000 -e ANTHROPIC_API_KEY deploypilot`

## Use it on your repos

**GitHub Action (simplest).** Copy `.github/workflows/deploypilot.yml` into a repo whose main workflow
is named `CI`, and add an `ANTHROPIC_API_KEY` repository secret. When CI fails, DeployPilot comments
on the pull request (or the commit).

**Try it here.** On a new branch, change `1 - self.discount` to `1 + self.discount` in `demo/cart.py`
and open a pull request. CI fails and DeployPilot comments the cause and the fix.

**Webhook (many repos).** Run the API somewhere public, add a GitHub webhook for "Workflow runs"
pointing to `/webhook/github` with a secret, and set `GITHUB_TOKEN` and `GITHUB_WEBHOOK_SECRET`.

## Project layout

```
deploypilot/
  agent.py     Claude tool-use loop, tools, fallback
  logs.py      clean, redact, excerpt, search
  rules.py     failure signatures (baseline + fallback)
  sources.py   GitHub run or local log, same interface for the agent
  github.py    GitHub REST client (runs, jobs, logs, files, comments)
  api.py       FastAPI: web page, /api/analyze, signed webhook
  cli.py       command line, PR comment, job summary
evals/         18 labeled logs + eval runner
demo/          tiny app to break on purpose
```

## Roadmap

- [ ] Open a fix pull request automatically when confidence is high and the patch applies cleanly
- [ ] Remember past failures per repo (similar-failure search)
- [ ] Flaky test detection across runs
