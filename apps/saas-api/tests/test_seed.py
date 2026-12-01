from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from saas_api.modules.auth.password import hash_password, verify_password
from support import DSN

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "seed.py"
EMAIL = "bootstrap-test@example.com"
PASSWORD = "local-bootstrap-password"

pytestmark = pytest.mark.skipif(not DSN, reason="TEST_DATABASE_URL not set")


def _delete_user() -> None:
    if not DSN:
        return
    with psycopg.connect(DSN) as conn:
        conn.execute("DELETE FROM iam.users WHERE lower(email) = %s", (EMAIL,))
        conn.commit()


@pytest.fixture(autouse=True)
def clean_user() -> Iterator[None]:
    _delete_user()
    yield
    _delete_user()


def _run_seed(**overrides: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update({"DATABASE_URL": DSN, "PYTHONPATH": str(ROOT / "src")})
    for key in ("BOOTSTRAP_ADMIN_EMAIL", "BOOTSTRAP_ADMIN_PASSWORD", "BOOTSTRAP_ADMIN_NAME"):
        env.pop(key, None)
    env.update(overrides)
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        check=False,
        env=env,
        text=True,
    )


def _fetch_user() -> tuple[Any, ...] | None:
    with psycopg.connect(DSN) as conn:
        return conn.execute(
            """
            SELECT email, display_name, password_hash, status, is_platform_admin
            FROM iam.users
            WHERE lower(email) = %s
            """,
            (EMAIL,),
        ).fetchone()


def test_seed_creates_platform_admin() -> None:
    result = _run_seed(
        BOOTSTRAP_ADMIN_EMAIL=EMAIL,
        BOOTSTRAP_ADMIN_PASSWORD=PASSWORD,
        BOOTSTRAP_ADMIN_NAME="本地管理员",
    )

    assert result.returncode == 0, result.stderr
    row = _fetch_user()
    assert row is not None
    assert row[0] == EMAIL
    assert row[1] == "本地管理员"
    assert verify_password(str(row[2]), PASSWORD)
    assert row[3] == "active"
    assert row[4] is True
    assert PASSWORD not in result.stdout + result.stderr


def test_seed_is_idempotent() -> None:
    args = {"BOOTSTRAP_ADMIN_EMAIL": EMAIL, "BOOTSTRAP_ADMIN_PASSWORD": PASSWORD}
    first = _run_seed(**args)
    assert first.returncode == 0, first.stderr
    first_row = _fetch_user()
    assert first_row is not None

    second = _run_seed(**args)

    assert second.returncode == 0, second.stderr
    second_row = _fetch_user()
    assert second_row is not None
    assert second_row[2] == first_row[2]
    assert "skip" in second.stdout


def test_seed_does_not_overwrite_existing_password() -> None:
    with psycopg.connect(DSN) as conn:
        conn.execute(
            """
            INSERT INTO iam.users (email, display_name, password_hash, status, is_platform_admin)
            VALUES (%s, '已有管理员', %s, 'active', true)
            """,
            (EMAIL, hash_password("existing-password")),
        )
        conn.commit()

    result = _run_seed(
        BOOTSTRAP_ADMIN_EMAIL=EMAIL,
        BOOTSTRAP_ADMIN_PASSWORD=PASSWORD,
    )

    assert result.returncode == 0, result.stderr
    row = _fetch_user()
    assert row is not None
    assert verify_password(str(row[2]), "existing-password")
    assert not verify_password(str(row[2]), PASSWORD)


def test_seed_skips_without_configuration() -> None:
    result = _run_seed()

    assert result.returncode == 0, result.stderr
    assert _fetch_user() is None
    assert "skip" in result.stdout
