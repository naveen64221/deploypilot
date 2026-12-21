import httpx

from deploypilot.github import GitHubClient
from deploypilot.sources import GitHubRun

from .conftest import case


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path == "/repos/o/r/actions/runs/7":
        return httpx.Response(200, json={"head_sha": "abc1234", "path": ".github/workflows/ci.yml", "name": "CI",
                                         "run_number": 3, "pull_requests": [{"number": 12}]})
    if path == "/repos/o/r/actions/runs/7/jobs":
        return httpx.Response(200, json={"jobs": [
            {"id": 1, "name": "lint", "conclusion": "success", "steps": []},
            {"id": 2, "name": "test", "conclusion": "failure",
             "steps": [{"name": "Install", "conclusion": "success"}, {"name": "Run pytest", "conclusion": "failure"}]},
        ]})
    if path == "/repos/o/r/actions/jobs/2/logs":
        return httpx.Response(302, headers={"Location": "https://logs.example.com/job2.txt"})
    if request.url.host == "logs.example.com":
        assert "Authorization" not in request.headers  # token not leaked to storage host
        return httpx.Response(200, text=case("pytest_assertion"))
    if path == "/repos/o/r/contents/tests/test_cart.py":
        assert request.url.params["ref"] == "abc1234"
        return httpx.Response(200, text="def test_total_with_discount():\n    ...\n")
    if path == "/repos/o/r/issues/12/comments" and request.method == "POST":
        return httpx.Response(201, json={"html_url": "https://github.com/o/r/pull/12#c1"})
    return httpx.Response(404, json={"message": "Not Found"})


def test_github_run_source_end_to_end():
    gh = GitHubClient("ghp_test", transport=httpx.MockTransport(handler))
    run = GitHubRun(gh, "o/r", 7)
    assert run.pr_number == 12
    assert run.jobs() == [{"id": 2, "name": "test", "failed_step": "Run pytest", "conclusion": "failure"}]
    assert "AssertionError" in run.raw_log(2)
    assert "test_total_with_discount" in run.read_file("tests/test_cart.py")
    assert run.read_file("missing.py").startswith("File not found")
    assert gh.comment("o/r", "hi", pr_number=12).endswith("#c1")
