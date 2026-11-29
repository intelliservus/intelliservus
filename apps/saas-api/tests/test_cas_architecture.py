from __future__ import annotations

import re
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent.parent / "src" / "saas_api"

AGENT_RUN_UPDATE = re.compile(r"UPDATE\s+agent\.agent_runs", re.IGNORECASE)
CONVERSATION_UPDATE = re.compile(r"UPDATE\s+support\.conversations", re.IGNORECASE)


def _statement(text: str, match: re.Match[str]) -> str:
    start = match.start()
    triple = text.find('"""', start)
    single = text.find('"', start)
    if triple != -1 and (single == -1 or triple <= single + 2):
        end = text.find('"""', triple + 3)
        return text[start:] if end == -1 else text[start:end]
    end = text.find("\n\n", start)
    return text[start:] if end == -1 else text[start:end]


def test_agent_run_updates_require_fencing_token() -> None:
    violations: list[str] = []
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for match in AGENT_RUN_UPDATE.finditer(text):
            statement = _statement(text, match)
            if "fencing_token" not in statement:
                violations.append(f"{path.relative_to(SOURCE_ROOT)}: {statement[:120]}")

    assert violations == []


def test_conversation_state_updates_require_state_version() -> None:
    violations: list[str] = []
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for match in CONVERSATION_UPDATE.finditer(text):
            statement = _statement(text, match)
            touches_state = "ai_status =" in statement or "handoff_status =" in statement
            if touches_state and "state_version" not in statement:
                violations.append(
                    f"{path.relative_to(SOURCE_ROOT)}: {statement[:120]}"
                )

    assert violations == []
