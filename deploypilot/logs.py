"""Clean, redact and shrink CI logs before anyone (human or model) reads them.

CI logs are huge (often 10,000+ lines) and noisy. The model only needs the
lines around the failure, so we cut the log down to a small "excerpt".
Secrets are masked first, so a leaked token in a log never reaches the LLM
or a PR comment.
"""

import re

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")
# GitHub Actions prefixes every line with an ISO timestamp.
TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ?")

SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
     "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"), "[REDACTED_GITHUB_TOKEN]"),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{10,}"), "[REDACTED_ANTHROPIC_KEY]"),
    (re.compile(r"\bsk-[A-Za-z0-9]{20,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]{16,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(password|passwd|secret|api[_-]?key|token)(\s*[=:]\s*)(['\"]?)[^\s'\"]{6,}\3"),
     r"\1\2[REDACTED]"),
]

ERROR_HINT = re.compile(
    r"(##\[error\]|\w*errors?\b|\bfailed\b|\bfailure\b|\bfatal\b|exception|traceback|"
    r"cannot find|not found|denied|refused|exit code [1-9]|\bFAIL\b|✖|panic:)",
    re.I,
)


def redact(text: str) -> str:
    for pattern, replacement in SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def clean(text: str) -> list[str]:
    """Remove colours and timestamps, mask secrets, return lines."""
    text = redact(ANSI.sub("", text.replace("\r\n", "\n")))
    return [TIMESTAMP.sub("", line).rstrip() for line in text.split("\n")]


def excerpt(text: str, max_chars: int = 12000, context: int = 4, tail: int = 40) -> str:
    """Keep the error lines (with a few lines around each) plus the end of the log.

    Line numbers are kept so the model can cite exact evidence.
    """
    lines = clean(text)
    keep: set[int] = set(range(max(0, len(lines) - tail), len(lines)))
    for i, line in enumerate(lines):
        if ERROR_HINT.search(line):
            keep.update(range(max(0, i - context), min(len(lines), i + context + 1)))

    out: list[str] = []
    previous = -2
    for i in sorted(keep):
        if i != previous + 1:
            out.append("   ...")
        out.append(f"{i + 1:>5}| {lines[i]}")
        previous = i
    result = "\n".join(out)

    if len(result) > max_chars:
        # Keep the end: CI failures are almost always reported last.
        result = "   ... (earlier lines trimmed)\n" + result[-max_chars:]
    return result


def search(text: str, pattern: str, limit: int = 30) -> str:
    """Return log lines matching a regex (or plain text if the regex is invalid)."""
    try:
        rx = re.compile(pattern, re.I)
    except re.error:
        rx = re.compile(re.escape(pattern), re.I)
    hits = [f"{i + 1:>5}| {line}" for i, line in enumerate(clean(text)) if rx.search(line)]
    if not hits:
        return f"No lines match {pattern!r}."
    more = f"\n   ... {len(hits) - limit} more matches" if len(hits) > limit else ""
    return "\n".join(hits[:limit]) + more
