from __future__ import annotations

import os
import sys

import psycopg

from saas_api.modules.auth.password import hash_password


def seed_admin(
    dsn: str,
    email: str,
    password: str,
    display_name: str | None = None,
) -> bool:
    normalized = email.strip().lower()
    name = (display_name or "").strip() or normalized.split("@", 1)[0]
    with psycopg.connect(dsn) as conn:
        existing = conn.execute(
            "SELECT 1 FROM iam.users WHERE lower(email) = %s",
            (normalized,),
        ).fetchone()
        if existing is not None:
            print(f"skip  admin {normalized}")
            return False
        conn.execute(
            """
            INSERT INTO iam.users (email, display_name, password_hash, status, is_platform_admin)
            VALUES (%s, %s, %s, 'active', true)
            """,
            (normalized, name, hash_password(password)),
        )
        conn.commit()
    print(f"create admin {normalized}")
    return True


def main() -> int:
    dsn = os.environ.get("DATABASE_URL")
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "").strip()
    password = os.environ.get("BOOTSTRAP_ADMIN_PASSWORD", "").strip()

    if not email or not password:
        print("skip  admin bootstrap (BOOTSTRAP_ADMIN_EMAIL/PASSWORD not set)")
        return 0
    if not dsn:
        print("DATABASE_URL is required", file=sys.stderr)
        return 2

    seed_admin(dsn, email, password, os.environ.get("BOOTSTRAP_ADMIN_NAME"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
