"""Settings read from environment variables. Keys never live in code or Git."""

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: str = ".env") -> None:
    """Read KEY=value lines from .env into the environment (real env vars win)."""
    file = Path(path)
    if not file.is_file():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    anthropic_api_key: str
    github_token: str
    webhook_secret: str
    model: str
    max_steps: int
    max_excerpt_chars: int

    @property
    def llm_enabled(self) -> bool:
        return bool(self.anthropic_api_key)


def load_settings() -> Settings:
    load_dotenv()
    return Settings(
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", ""),
        github_token=os.getenv("GITHUB_TOKEN", ""),
        webhook_secret=os.getenv("GITHUB_WEBHOOK_SECRET", ""),
        model=os.getenv("DEPLOYPILOT_MODEL", "claude-sonnet-5-5"),
        max_steps=int(os.getenv("DEPLOYPILOT_MAX_STEPS", "6")),
        max_excerpt_chars=int(os.getenv("DEPLOYPILOT_MAX_EXCERPT_CHARS", "12000")),
    )
