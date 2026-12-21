"""The structured answer DeployPilot produces for every failed run."""

from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "test_failure",
    "dependency_install",
    "build_compile",
    "lint_or_format",
    "docker_build",
    "permission_auth",
    "workflow_config",
    "out_of_memory",
    "timeout_or_cancel",
    "network_flaky",
    "unknown",
]

CATEGORIES: list[str] = list(Category.__args__)  # type: ignore[attr-defined]


class Diagnosis(BaseModel):
    category: Category
    root_cause: str = Field(description="One or two sentences: what broke and why")
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: list[str] = Field(default_factory=list, description="Exact log lines that prove the cause")
    fix_steps: list[str] = Field(default_factory=list)
    files_to_change: list[str] = Field(default_factory=list)
    patch: str | None = Field(default=None, description="Optional unified diff")
    failed_job: str | None = None
    source: Literal["llm", "rules"] = "rules"
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
