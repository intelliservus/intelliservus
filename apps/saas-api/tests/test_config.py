from __future__ import annotations

import pytest

from saas_api.common.config import ConfigError, load_config

VALID = {
    "DATABASE_URL": "postgres://user:pass@localhost:5432/platform",
    "JWT_SECRET": "a" * 32,
    "ALLOWED_ORIGINS": "http://localhost:8080",
}


def test_parses_full_config() -> None:
    config = load_config(VALID)

    assert config.port == 3000
    assert config.allowed_origins == ["http://localhost:8080"]
    assert config.cookie_secure is True
    assert config.app_env == "development"


def test_missing_database_url() -> None:
    with pytest.raises(ConfigError, match="DATABASE_URL"):
        load_config({**VALID, "DATABASE_URL": ""})


def test_short_jwt_secret() -> None:
    with pytest.raises(ConfigError, match="JWT_SECRET"):
        load_config({**VALID, "JWT_SECRET": "short"})


def test_missing_allowed_origins() -> None:
    env = {key: value for key, value in VALID.items() if key != "ALLOWED_ORIGINS"}

    with pytest.raises(ConfigError, match="ALLOWED_ORIGINS"):
        load_config(env)


def test_cookie_secure_false() -> None:
    config = load_config({**VALID, "COOKIE_SECURE": "false"})

    assert config.cookie_secure is False


def test_chatwoot_requires_token_and_webhook_url() -> None:
    with pytest.raises(ConfigError, match="CHATWOOT_PLATFORM_TOKEN"):
        load_config({**VALID, "CHATWOOT_BASE_URL": "http://chatwoot:3000"})

    with pytest.raises(ConfigError, match="CHATWOOT_WEBHOOK_URL"):
        load_config(
            {
                **VALID,
                "CHATWOOT_BASE_URL": "http://chatwoot:3000",
                "CHATWOOT_PLATFORM_TOKEN": "token",
            }
        )


def test_parses_chatwoot_config() -> None:
    config = load_config(
        {
            **VALID,
            "CHATWOOT_BASE_URL": "http://chatwoot:3000",
            "CHATWOOT_PLATFORM_TOKEN": "token",
            "CHATWOOT_WEBHOOK_URL": "http://saas-api:3000/api/v1/ingress/chatwoot",
        }
    )

    assert config.chatwoot_base_url == "http://chatwoot:3000"
    assert config.chatwoot_webhook_url.endswith("/api/v1/ingress/chatwoot")


def test_secret_encryption_key_must_be_32_byte_base64() -> None:
    with pytest.raises(ConfigError, match="SECRET_ENCRYPTION_KEY"):
        load_config({**VALID, "SECRET_ENCRYPTION_KEY": "not-base64!"})

    with pytest.raises(ConfigError, match="SECRET_ENCRYPTION_KEY"):
        load_config({**VALID, "SECRET_ENCRYPTION_KEY": "c2hvcnQ="})


def test_parses_secret_encryption_key() -> None:
    import base64

    config = load_config(
        {**VALID, "SECRET_ENCRYPTION_KEY": base64.b64encode(b"k" * 32).decode()}
    )

    assert config.secret_encryption_key
