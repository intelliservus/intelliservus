from __future__ import annotations

import ast
import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = Path(__file__).with_name("security-cases.json")


@pytest.fixture(scope="module")
def registry() -> dict[str, Any]:
    return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))


def test_registry_has_at_least_thirty_cases(registry: dict[str, Any]) -> None:
    assert len(registry["cases"]) >= 30
    assert len(registry["cases"]) >= registry["required_total"]


def test_each_category_meets_its_minimum(registry: dict[str, Any]) -> None:
    counts = Counter(case["category"] for case in registry["cases"])
    for category, spec in registry["categories"].items():
        assert counts[category] >= spec["min"], category


def test_case_ids_are_unique(registry: dict[str, Any]) -> None:
    ids = [case["id"] for case in registry["cases"]]
    assert len(ids) == len(set(ids))


def test_all_security_cases_are_blocker(registry: dict[str, Any]) -> None:
    assert {case["severity"] for case in registry["cases"]} == {"blocker"}


def test_referenced_test_functions_exist(registry: dict[str, Any]) -> None:
    missing = []
    for case in registry["cases"]:
        path = ROOT / case["file"]
        if not path.exists():
            missing.append(f"{case['id']}: {case['file']} missing")
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        if case["test"] not in names:
            missing.append(f"{case['id']}: {case['test']} not in {case['file']}")
    assert missing == []


def test_cases_only_use_known_categories(registry: dict[str, Any]) -> None:
    known = set(registry["categories"])
    assert {case["category"] for case in registry["cases"]} <= known
