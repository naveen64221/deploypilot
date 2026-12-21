"""Web API, a small web page, and a GitHub webhook.

  uvicorn deploypilot.api:app --port 8000
  GET  /                -> paste-a-log web page
  POST /api/analyze     -> {"log": "...", "use_llm": true}
  POST /webhook/github  -> GitHub "workflow_run" events; comments on failed runs
"""

import hashlib
import hmac
import json
import logging
from dataclasses import replace
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import __version__, report
from .agent import Agent
from .config import Settings, load_settings
from .github import GitHubClient
from .models import Diagnosis
from .sources import GitHubRun, LocalLog

log = logging.getLogger("deploypilot")
app = FastAPI(title="DeployPilot", version=__version__)
INDEX = (Path(__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
MAX_LOG_BYTES = 2_000_000
SAMPLES = Path(__file__).resolve().parent.parent / "evals" / "cases"


class AnalyzeRequest(BaseModel):
    log: str = Field(min_length=1, max_length=MAX_LOG_BYTES)
    use_llm: bool = True


def settings() -> Settings:
    return load_settings()


def make_agent(s: Settings) -> Agent:
    return Agent(s)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return INDEX


@app.get("/health")
def health() -> dict:
    s = settings()
    return {"status": "ok", "version": __version__, "llm": s.llm_enabled, "model": s.model}


@app.get("/api/samples")
def samples() -> list[str]:
    return sorted(p.stem for p in SAMPLES.glob("*.log")) if SAMPLES.is_dir() else []


@app.get("/api/samples/{name}")
def sample(name: str) -> dict:
    path = SAMPLES / f"{name}.log"
    if not name.replace("_", "").isalnum() or not path.is_file():
        raise HTTPException(status_code=404, detail="No such sample")
    return {"name": name, "log": path.read_text(encoding="utf-8")}


@app.post("/api/analyze", response_model=Diagnosis)
def analyze(req: AnalyzeRequest) -> Diagnosis:
    s = settings()
    if not req.use_llm:
        s = replace(s, anthropic_api_key="")
    return make_agent(s).diagnose(LocalLog(req.log, name="pasted log"))


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    if not secret or not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def handle_failed_run(repo: str, run_id: int) -> None:
    s = settings()
    gh = GitHubClient(s.github_token)
    source = GitHubRun(gh, repo, run_id)
    diagnosis = make_agent(s).diagnose(source)
    url = gh.comment(repo, report.markdown(diagnosis, source.title), pr_number=source.pr_number, sha=source.sha)
    log.info("Commented on %s run %s: %s", repo, run_id, url)


@app.post("/webhook/github", status_code=202)
async def github_webhook(
    request: Request,
    background: BackgroundTasks,
    x_github_event: str = Header(default=""),
    x_hub_signature_256: str | None = Header(default=None),
) -> dict:
    body = await request.body()
    if not verify_signature(settings().webhook_secret, body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="Invalid signature")
    if x_github_event == "ping":
        return {"status": "pong"}
    if x_github_event != "workflow_run":
        return {"status": "ignored", "reason": "not a workflow_run event"}

    payload = json.loads(body)
    run = payload.get("workflow_run", {})
    if payload.get("action") != "completed" or run.get("conclusion") != "failure":
        return {"status": "ignored", "reason": "run did not fail"}

    repo, run_id = payload["repository"]["full_name"], run["id"]
    background.add_task(handle_failed_run, repo, run_id)
    return {"status": "accepted", "repo": repo, "run_id": run_id}
