import json
from pathlib import Path

import pytest

from deploypilot import rules

from .conftest import case

LABELS = json.loads((Path(__file__).resolve().parent.parent / "evals" / "labels.json").read_text())
TUNED = [name for name, label in LABELS.items() if not label.get("holdout")]


@pytest.mark.parametrize("name", TUNED)
def test_rules_classify_known_signatures(name):
    d = rules.classify(case(name))
    assert d.category == LABELS[name]["category"]
    assert d.source == "rules"
    assert d.evidence and d.fix_steps


def test_unknown_log_gets_low_confidence():
    d = rules.classify("all good\nnothing to see here")
    assert d.category == "unknown"
    assert d.confidence < 0.5
