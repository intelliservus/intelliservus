from __future__ import annotations

from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parent.parent / "src" / "saas_api"

OUTBOUND_MODULE = SOURCE_ROOT / "modules" / "outbound"
FORBIDDEN_CLIENT_PATTERNS = ("httpx.AsyncClient(", "httpx.Client(")
PLATFORM_PROFILE_CALLERS = {
    "modules/model_gateway/providers.py",
    "modules/channel_mapping/chatwoot.py",
}


def _python_files() -> list[Path]:
    return sorted(SOURCE_ROOT.rglob("*.py"))


def test_no_direct_http_clients_outside_outbound_module() -> None:
    violations: list[str] = []
    for path in _python_files():
        if OUTBOUND_MODULE in path.parents or path == OUTBOUND_MODULE:
            continue
        text = path.read_text(encoding="utf-8")
        for pattern in FORBIDDEN_CLIENT_PATTERNS:
            if pattern in text:
                violations.append(f"{path.relative_to(SOURCE_ROOT)}: {pattern}")

    assert violations == []


def test_platform_profile_is_limited_to_static_endpoints() -> None:
    callers: set[str] = set()
    for path in _python_files():
        if 'profile="platform"' in path.read_text(encoding="utf-8"):
            callers.add(str(path.relative_to(SOURCE_ROOT)))

    assert callers == PLATFORM_PROFILE_CALLERS
