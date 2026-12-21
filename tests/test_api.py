import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from deploypilot import api

from .conftest import case, settings


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api, "settings", lambda: settings(key=""))
    return TestClient(api.app)


def sign(body: bytes, secret: str = "s3cret") -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_index_and_health(client):
    assert "DeployPilot" in client.get("/").text
    assert client.get("/health").json()["llm"] is False


def test_analyze_pasted_log(client):
    r = client.post("/api/analyze", json={"log": case("docker_copy_failed"), "use_llm": False})
    assert r.status_code == 200
    assert r.json()["category"] == "docker_build"


def test_samples_listed_and_loaded(client):
    names = client.get("/api/samples").json()
    assert "pytest_assertion" in names
    assert "AssertionError" in client.get("/api/samples/pytest_assertion").json()["log"]
    assert client.get("/api/samples/..%2Fsecret").status_code == 404


def test_webhook_rejects_bad_signature(client):
    r = client.post("/webhook/github", content=b"{}", headers={"X-GitHub-Event": "ping",
                                                                "X-Hub-Signature-256": "sha256=bad"})
    assert r.status_code == 401


def test_webhook_queues_failed_runs_only(client, monkeypatch):
    handled = []
    monkeypatch.setattr(api, "handle_failed_run", lambda repo, run_id: handled.append((repo, run_id)))

    def post(conclusion):
        body = json.dumps({"action": "completed", "repository": {"full_name": "naveen64221/shop"},
                           "workflow_run": {"id": 42, "conclusion": conclusion}}).encode()
        return client.post("/webhook/github", content=body,
                           headers={"X-GitHub-Event": "workflow_run", "X-Hub-Signature-256": sign(body)})

    assert post("success").json()["status"] == "ignored"
    r = post("failure")
    assert r.status_code == 202 and r.json()["status"] == "accepted"
    assert handled == [("naveen64221/shop", 42)]
