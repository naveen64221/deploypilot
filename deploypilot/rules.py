"""Fast rule-based classifier: known failure signatures as regexes.

Used three ways:
1. As a hint for the LLM ("rules think this is a dependency problem").
2. As a fallback when no API key is set, so DeployPilot always answers.
3. As the baseline in the evals, to prove the agent adds value.
"""

import re

from .logs import clean
from .models import Diagnosis

# (pattern, weight). Stronger, more specific signatures get bigger weights.
SIGNATURES: dict[str, list[tuple[str, float]]] = {
    "test_failure": [
        (r"^FAILED \S+::", 3), (r"=+ \d+ failed", 3), (r"Tests run: \d+, Failures: [1-9]", 3),
        (r"There (?:was|were) \d+ failures?", 3), (r"\bAssertionError\b", 2), (r"^\s*FAIL\s+\S+", 2),
        (r"Tests:\s+\d+ failed", 3), (r"expect\(.*\)\.to", 1), (r"--- FAIL:", 3),
    ],
    "dependency_install": [
        (r"No matching distribution found", 4), (r"Could not find a version that satisfies", 4),
        (r"npm ERR! code E(?:RESOLVE|NOTARGET|404)", 4), (r"\bERESOLVE\b", 3),
        (r"ModuleNotFoundError: No module named", 3), (r"Cannot find module '", 3),
        (r"Could not resolve dependencies", 4), (r"Could not (?:find|resolve) artifact", 4),
        (r"ResolutionImpossible", 4), (r"go: .* unknown revision", 3),
    ],
    "build_compile": [
        (r"COMPILATION ERROR", 4), (r"error: cannot find symbol", 4), (r"error TS\d{4}:", 4),
        (r"^\s*SyntaxError:", 2), (r"error\[E\d{4}\]", 4), (r"undefined reference to", 4),
        (r"Failed to execute goal .*maven-compiler-plugin", 4), (r"Build failed with \d+ errors?", 3),
    ],
    "lint_or_format": [
        (r"would reformat", 4), (r"Found \d+ errors?\.?$", 2), (r"\bruff\b", 2), (r"\bflake8\b", 2),
        (r"✖ \d+ problems?", 4), (r"\beslint\b", 2), (r"Code style issues found", 4),
        (r"\bprettier\b", 1), (r"gofmt", 3), (r"oh no! 💥", 3),
    ],
    "docker_build": [
        (r"failed to solve", 4), (r"ERROR \[[^\]]*\d+/\d+\]", 3), (r"COPY failed", 4),
        (r"pull access denied", 3), (r"manifest unknown", 3), (r"failed to compute cache key", 4),
    ],
    "permission_auth": [
        (r"Resource not accessible by integration", 5), (r"Bad credentials", 4), (r"\b401 Unauthorized\b", 3),
        (r"\b403 Forbidden\b", 3), (r"denied: (?:requested access|permission)", 4),
        (r"could not read Username", 4), (r"Permission to \S+ denied", 4), (r"Credentials could not be loaded", 4),
    ],
    "workflow_config": [
        (r"Invalid workflow file", 5), (r"Unable to resolve action", 5), (r"Unrecognized named-value", 5),
        (r"Can't find 'action\.ya?ml'", 5), (r"Input required and not supplied", 4),
        (r"Unexpected input\(s\)", 3),
    ],
    "out_of_memory": [
        (r"JavaScript heap out of memory", 5), (r"java\.lang\.OutOfMemoryError", 5),
        (r"exit code 137", 4), (r"\bENOMEM\b", 4), (r"Killed\s*$", 2),
    ],
    "timeout_or_cancel": [
        (r"has exceeded the maximum execution time", 5), (r"The operation was canceled", 4),
        (r"\btimed out after\b", 2),
    ],
    "network_flaky": [
        (r"\bECONNRESET\b", 3), (r"\bETIMEDOUT\b", 3), (r"Connection reset by peer", 3),
        (r"Temporary failure in name resolution", 4), (r"503 Service Unavailable", 3),
        (r"TLS handshake timeout", 4), (r"Read timed out", 2),
    ],
}

COMPILED = {cat: [(re.compile(p, re.I | re.M), w) for p, w in sigs] for cat, sigs in SIGNATURES.items()}

ADVICE: dict[str, list[str]] = {
    "test_failure": ["Run the failing test locally to reproduce it.",
                     "Compare the expected and actual values in the assertion and fix the code or the test."],
    "dependency_install": ["Check the package name and version in the requirements/package/pom file.",
                           "Pin a version that exists, or add the missing package, then reinstall locally."],
    "build_compile": ["Open the file and line from the compiler error and fix the code.",
                      "Build locally with the same command as CI before pushing."],
    "lint_or_format": ["Run the formatter/linter locally "
                       "(for example `ruff format`, `black .`, `npm run lint -- --fix`).",
                       "Commit the formatted files."],
    "docker_build": ["Check the Dockerfile step that failed (paths in COPY must exist in the build context).",
                     "Run `docker build .` locally to reproduce."],
    "permission_auth": ["Add the needed `permissions:` to the workflow "
                        "(for example `contents: write`, `pull-requests: write`).",
                        "Check that the secret or token exists and has not expired."],
    "workflow_config": ["Fix the workflow YAML: check action names, versions (`@v4`) and required inputs.",
                        "Validate it with `actionlint`."],
    "out_of_memory": ["Raise the memory limit (for example `NODE_OPTIONS=--max-old-space-size=4096` or `-Xmx`).",
                      "Reduce parallelism or use a larger runner."],
    "timeout_or_cancel": ["Find the slow or hanging step; add caching or a `timeout-minutes` limit.",
                          "Check whether a newer run cancelled this one (concurrency groups)."],
    "network_flaky": ["Re-run the job; this looks like a temporary network problem.",
                      "Add retries or caching for downloads if it keeps happening."],
    "unknown": ["Open the failed step's log and read the last error message.",
                "Re-run with debug logging (`ACTIONS_STEP_DEBUG=true`)."],
}


def score(text: str) -> tuple[dict[str, float], dict[str, list[str]]]:
    """Score every category; also return the lines that matched."""
    lines = clean(text)
    scores: dict[str, float] = {}
    matches: dict[str, list[str]] = {}
    for category, patterns in COMPILED.items():
        total, hit_lines = 0.0, []
        for rx, weight in patterns:
            found = [ln.strip() for ln in lines if rx.search(ln)]
            if found:
                total += weight
                hit_lines.extend(found[:2])
        if total:
            scores[category] = total
            matches[category] = list(dict.fromkeys(hit_lines))[:5]
    return scores, matches


def classify(text: str, failed_job: str | None = None) -> Diagnosis:
    scores, matches = score(text)
    if not scores:
        return Diagnosis(category="unknown", root_cause="No known failure signature found in the log.",
                         confidence=0.2, fix_steps=ADVICE["unknown"], failed_job=failed_job, source="rules")
    best = max(scores, key=scores.get)
    confidence = round(min(0.9, scores[best] / sum(scores.values()) * min(1.0, scores[best] / 4)), 2)
    evidence = matches[best]
    return Diagnosis(
        category=best,  # type: ignore[arg-type]
        root_cause=f"Matched known {best.replace('_', ' ')} signature: {evidence[0][:200]}",
        confidence=max(confidence, 0.3),
        evidence=evidence,
        fix_steps=ADVICE[best],
        failed_job=failed_job,
        source="rules",
    )
