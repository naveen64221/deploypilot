"""Small GitHub REST API client: just what DeployPilot needs."""

import httpx

API = "https://api.github.com"


class GitHubError(RuntimeError):
    pass


class GitHubClient:
    def __init__(self, token: str, transport: httpx.BaseTransport | None = None):
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
                   "User-Agent": "deploypilot"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        # follow_redirects: job logs are served from a signed storage URL.
        # httpx drops the Authorization header when a redirect leaves api.github.com.
        self.http = httpx.Client(base_url=API, headers=headers, timeout=30,
                                 follow_redirects=True, transport=transport)

    def _get(self, path: str, **kwargs) -> httpx.Response:
        response = self.http.get(path, **kwargs)
        if response.status_code >= 400:
            raise GitHubError(f"GET {path} -> {response.status_code}: {response.text[:200]}")
        return response

    def get_run(self, repo: str, run_id: int) -> dict:
        return self._get(f"/repos/{repo}/actions/runs/{run_id}").json()

    def failed_jobs(self, repo: str, run_id: int) -> list[dict]:
        jobs = self._get(f"/repos/{repo}/actions/runs/{run_id}/jobs",
                         params={"filter": "latest", "per_page": 100}).json()["jobs"]
        result = []
        for job in jobs:
            if job.get("conclusion") in ("failure", "timed_out", "cancelled"):
                failed_step = next((s["name"] for s in job.get("steps", [])
                                    if s.get("conclusion") in ("failure", "timed_out", "cancelled")), None)
                result.append({"id": job["id"], "name": job["name"], "failed_step": failed_step,
                               "conclusion": job["conclusion"]})
        return result

    def job_log(self, repo: str, job_id: int) -> str:
        return self._get(f"/repos/{repo}/actions/jobs/{job_id}/logs").text

    def file(self, repo: str, path: str, ref: str) -> str:
        response = self._get(f"/repos/{repo}/contents/{path.lstrip('/')}", params={"ref": ref},
                             headers={"Accept": "application/vnd.github.raw"})
        return response.text

    def comment(self, repo: str, body: str, pr_number: int | None = None, sha: str | None = None) -> str:
        if pr_number:
            path = f"/repos/{repo}/issues/{pr_number}/comments"
        elif sha:
            path = f"/repos/{repo}/commits/{sha}/comments"
        else:
            raise GitHubError("Need a pull request number or a commit SHA to comment on.")
        response = self.http.post(path, json={"body": body})
        if response.status_code >= 400:
            raise GitHubError(f"POST {path} -> {response.status_code}: {response.text[:200]}")
        return response.json().get("html_url", "")
