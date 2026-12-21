import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from deploypilot.config import Settings

CASES = Path(__file__).resolve().parent.parent / "evals" / "cases"


def case(name: str) -> str:
    return (CASES / f"{name}.log").read_text(encoding="utf-8")


def settings(key: str = "test-key", **overrides) -> Settings:
    values = dict(anthropic_api_key=key, github_token="", webhook_secret="s3cret", model="test-model",
                  max_steps=4, max_excerpt_chars=12000)
    values.update(overrides)
    return Settings(**values)


def tool_use(name: str, args: dict, id_: str = "t1"):
    return SimpleNamespace(type="tool_use", name=name, input=args, id=id_)


def text(t: str):
    return SimpleNamespace(type="text", text=t)


class FakeClaude:
    """Plays back scripted responses and records every request."""

    def __init__(self, *turns):
        self.turns = list(turns)
        self.requests: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.requests.append(copy.deepcopy(kwargs))  # snapshot: the agent keeps appending
        content = self.turns.pop(0)
        if isinstance(content, Exception):
            raise content
        return SimpleNamespace(content=content, usage=SimpleNamespace(input_tokens=100, output_tokens=20))


@pytest.fixture
def fake_claude():
    return FakeClaude
