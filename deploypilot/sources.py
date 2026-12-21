"""Where the failure comes from. The agent's tools work the same for both:

- GitHubRun: a real failed workflow run, read through the GitHub API.
- LocalLog: a log file (and optionally a local checkout), for demos, tests and evals.
"""

from pathlib import Path

from . import logs
from .github import GitHubClient, GitHubError

MAX_FILE_CHARS = 8000


def _number(text: str) -> str:
    return "\n".join(f"{i + 1:>4}| {line}" for i, line in enumerate(text.splitlines()))


def _trim(text: str) -> str:
    return text if len(text) <= MAX_FILE_CHARS else text[:MAX_FILE_CHARS] + "\n... (file trimmed)"


class Source:
    title: str = ""
    workflow_path: str | None = None

    def jobs(self) -> list[dict]:
        raise NotImplementedError

    def raw_log(self, job_id: int) -> str:
        raise NotImplementedError

    def read_file(self, path: str) -> str:
        raise NotImplementedError


class LocalLog(Source):
    def __init__(self, log_text: str, repo_dir: str | None = None, name: str = "local log"):
        self.log_text = log_text
        self.repo_dir = Path(repo_dir).resolve() if repo_dir else None
        self.title = name

    def jobs(self) -> list[dict]:
        return [{"id": 1, "name": self.title, "failed_step": None, "conclusion": "failure"}]

    def raw_log(self, job_id: int) -> str:
        return self.log_text

    def read_file(self, path: str) -> str:
        if not self.repo_dir:
            return "No repository is available in this mode; diagnose from the log only."
        target = (self.repo_dir / path).resolve()
        if self.repo_dir not in target.parents and target != self.repo_dir:
            return "Refused: path is outside the repository."
        if not target.is_file():
            return f"File not found: {path}"
        return _number(_trim(logs.redact(target.read_text(errors="replace"))))


class GitHubRun(Source):
    def __init__(self, client: GitHubClient, repo: str, run_id: int):
        self.client, self.repo, self.run_id = client, repo, run_id
        self.run = client.get_run(repo, run_id)
        self.sha = self.run["head_sha"]
        self.workflow_path = self.run.get("path")
        self.title = f"{repo} · {self.run.get('name', 'workflow')} #{self.run.get('run_number', run_id)}"
        self._jobs: list[dict] | None = None
        self._logs: dict[int, str] = {}

    @property
    def pr_number(self) -> int | None:
        prs = self.run.get("pull_requests") or []
        return prs[0]["number"] if prs else None

    def jobs(self) -> list[dict]:
        if self._jobs is None:
            self._jobs = self.client.failed_jobs(self.repo, self.run_id)
        return self._jobs

    def raw_log(self, job_id: int) -> str:
        if job_id not in self._logs:
            self._logs[job_id] = self.client.job_log(self.repo, job_id)
        return self._logs[job_id]

    def read_file(self, path: str) -> str:
        try:
            return _number(_trim(logs.redact(self.client.file(self.repo, path, self.sha))))
        except GitHubError:
            return f"File not found at commit {self.sha[:7]}: {path}"
