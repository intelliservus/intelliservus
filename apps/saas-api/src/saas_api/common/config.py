from __future__ import annotations

import base64
import os
from collections.abc import Mapping
from typing import Literal, cast

from pydantic import BaseModel, ConfigDict, field_validator

SERVICE_NAME = "saas-api"

AppEnv = Literal["development", "test", "production"]


class ConfigError(RuntimeError):
    """启动配置不合法。"""


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    app_env: AppEnv = "development"
    port: int = 3000
    database_url: str
    jwt_secret: str
    allowed_origins: list[str]
    cookie_secure: bool = True
    webhook_secrets: list[str] = []
    webhook_max_body_bytes: int = 1_048_576
    webhook_timestamp_tolerance_seconds: int = 300
    chatwoot_base_url: str = ""
    chatwoot_platform_token: str = ""
    chatwoot_webhook_url: str = ""
    chatwoot_service_email_domain: str = "service.intelliservus.local"
    secret_encryption_key: str = ""
    model_provider: str = "anthropic"
    model_max_retries: int = 2
    model_pricing_json: str = "{}"
    model_base_url: str = "https://api.anthropic.com"
    model_api_key: str = ""
    model_name: str = "claude-sonnet-5-5"
    model_timeout_seconds: int = 60
    s3_endpoint: str = ""
    s3_bucket: str = "saas-knowledge"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"
    embedding_provider: str = ""
    embedding_base_url: str = ""
    embedding_timeout_seconds: int = 30
    embedding_model: str = "bge-m3"
    embedding_api_key: str = ""
    embedding_dimensions: int = 1024
    ingest_max_file_bytes: int = 20_971_520
    ingest_max_documents_per_kb: int = 500
    ingest_parse_timeout_seconds: int = 60
    ingest_url_max_bytes: int = 5_242_880
    ingest_url_timeout_seconds: int = 15
    ingest_robots_check: bool = True
    identity_audience: str = "ai-support-runtime"
    identity_jwks_ttl_seconds: int = 300
    identity_jwks_max_bytes: int = 65_536
    identity_widget_window_seconds: int = 300
    draft_timeout_minutes: int = 30
    approval_timeout_minutes: int = 30
    ai_reply_window_seconds: int = 300
    ai_reply_limit: int = 3
    t3_code_ttl_seconds: int = 300
    t3_grant_ttl_seconds: int = 300
    t3_max_attempts: int = 3

    @field_validator("jwt_secret")
    @classmethod
    def _jwt_secret_length(cls, value: str) -> str:
        if len(value) < 32:
            raise ValueError("JWT_SECRET must be at least 32 characters")
        return value

    @field_validator("allowed_origins")
    @classmethod
    def _origins_not_empty(cls, value: list[str]) -> list[str]:
        if not value:
            raise ValueError("ALLOWED_ORIGINS is required")
        return value


def load_config(env: Mapping[str, str] | None = None) -> Settings:
    source = dict(os.environ if env is None else env)
    problems: list[str] = []

    database_url = source.get("DATABASE_URL", "")
    if not database_url:
        problems.append("DATABASE_URL is required")

    jwt_secret = source.get("JWT_SECRET", "")
    if not jwt_secret:
        problems.append("JWT_SECRET is required")
    elif len(jwt_secret) < 32:
        problems.append("JWT_SECRET must be at least 32 characters")

    raw_origins = source.get("ALLOWED_ORIGINS", "")
    origins = [item.strip() for item in raw_origins.split(",") if item.strip()]
    if not origins:
        problems.append("ALLOWED_ORIGINS is required")

    raw_secrets = source.get("CHATWOOT_WEBHOOK_SECRETS", "")
    webhook_secrets = [item.strip() for item in raw_secrets.split(",") if item.strip()]

    webhook_max_body_bytes = _positive_int(source, "WEBHOOK_MAX_BODY_BYTES", 1_048_576, problems)
    webhook_tolerance = _positive_int(
        source, "WEBHOOK_TIMESTAMP_TOLERANCE_SECONDS", 300, problems
    )

    chatwoot_base_url = source.get("CHATWOOT_BASE_URL", "").strip()
    chatwoot_platform_token = source.get("CHATWOOT_PLATFORM_TOKEN", "").strip()
    chatwoot_webhook_url = source.get("CHATWOOT_WEBHOOK_URL", "").strip()
    if chatwoot_base_url:
        if not chatwoot_platform_token:
            problems.append("CHATWOOT_PLATFORM_TOKEN is required when CHATWOOT_BASE_URL is set")
        if not chatwoot_webhook_url:
            problems.append("CHATWOOT_WEBHOOK_URL is required when CHATWOOT_BASE_URL is set")

    secret_encryption_key = source.get("SECRET_ENCRYPTION_KEY", "").strip()
    if secret_encryption_key:
        try:
            decoded = base64.b64decode(secret_encryption_key, validate=True)
        except ValueError:
            problems.append("SECRET_ENCRYPTION_KEY must be base64")
        else:
            if len(decoded) != 32:
                problems.append("SECRET_ENCRYPTION_KEY must decode to 32 bytes")

    if problems:
        raise ConfigError("Invalid configuration: " + "; ".join(problems))

    return Settings(
        app_env=cast(AppEnv, source.get("APP_ENV", "development")),
        port=int(source.get("PORT", "3000")),
        database_url=database_url,
        jwt_secret=jwt_secret,
        allowed_origins=origins,
        cookie_secure=source.get("COOKIE_SECURE", "true") == "true",
        webhook_secrets=webhook_secrets,
        webhook_max_body_bytes=webhook_max_body_bytes,
        webhook_timestamp_tolerance_seconds=webhook_tolerance,
        chatwoot_base_url=chatwoot_base_url,
        chatwoot_platform_token=chatwoot_platform_token,
        chatwoot_webhook_url=chatwoot_webhook_url,
        chatwoot_service_email_domain=source.get(
            "CHATWOOT_SERVICE_EMAIL_DOMAIN", "service.intelliservus.local"
        ),
        secret_encryption_key=secret_encryption_key,
        model_provider=source.get("MODEL_PROVIDER", "anthropic"),
        model_max_retries=_positive_int(source, "MODEL_MAX_RETRIES", 2, problems),
        model_pricing_json=source.get("MODEL_PRICING_JSON", "{}"),
        embedding_provider=source.get("EMBEDDING_PROVIDER", ""),
        model_base_url=source.get("MODEL_BASE_URL", "https://api.anthropic.com"),
        model_api_key=source.get("MODEL_API_KEY", "").strip(),
        model_name=source.get("MODEL_NAME", "claude-sonnet-5-5"),
        model_timeout_seconds=_positive_int(source, "MODEL_TIMEOUT_SECONDS", 60, problems),
        s3_endpoint=source.get("S3_ENDPOINT", "").strip(),
        s3_bucket=source.get("S3_BUCKET", "saas-knowledge"),
        s3_access_key=source.get("S3_ACCESS_KEY", ""),
        s3_secret_key=source.get("S3_SECRET_KEY", ""),
        s3_region=source.get("S3_REGION", "us-east-1"),
        embedding_base_url=source.get("EMBEDDING_BASE_URL", "").strip(),
        embedding_timeout_seconds=_positive_int(
            source, "EMBEDDING_TIMEOUT_SECONDS", 30, problems
        ),
        embedding_model=source.get("EMBEDDING_MODEL", "bge-m3"),
        embedding_api_key=source.get("EMBEDDING_API_KEY", "").strip(),
        embedding_dimensions=_positive_int(source, "EMBEDDING_DIMENSIONS", 1024, problems),
        ingest_max_file_bytes=_positive_int(
            source, "INGEST_MAX_FILE_BYTES", 20_971_520, problems
        ),
        ingest_max_documents_per_kb=_positive_int(
            source, "INGEST_MAX_DOCUMENTS_PER_KB", 500, problems
        ),
        ingest_parse_timeout_seconds=_positive_int(
            source, "INGEST_PARSE_TIMEOUT_SECONDS", 60, problems
        ),
        ingest_url_max_bytes=_positive_int(
            source, "INGEST_URL_MAX_BYTES", 5_242_880, problems
        ),
        ingest_url_timeout_seconds=_positive_int(
            source, "INGEST_URL_TIMEOUT_SECONDS", 15, problems
        ),
        ingest_robots_check=source.get("INGEST_ROBOTS_CHECK", "true") == "true",
        identity_audience=source.get("IDENTITY_AUDIENCE", "ai-support-runtime"),
        identity_jwks_ttl_seconds=_positive_int(
            source, "IDENTITY_JWKS_TTL_SECONDS", 300, problems
        ),
        identity_jwks_max_bytes=_positive_int(
            source, "IDENTITY_JWKS_MAX_BYTES", 65_536, problems
        ),
        identity_widget_window_seconds=_positive_int(
            source, "IDENTITY_WIDGET_WINDOW_SECONDS", 300, problems
        ),
        draft_timeout_minutes=_positive_int(
            source, "DRAFT_TIMEOUT_MINUTES", 30, problems
        ),
        approval_timeout_minutes=_positive_int(
            source, "APPROVAL_TIMEOUT_MINUTES", 30, problems
        ),
        ai_reply_window_seconds=_positive_int(
            source, "AI_REPLY_WINDOW_SECONDS", 300, problems
        ),
        ai_reply_limit=_positive_int(source, "AI_REPLY_LIMIT", 3, problems),
        t3_code_ttl_seconds=_positive_int(source, "T3_CODE_TTL_SECONDS", 300, problems),
        t3_grant_ttl_seconds=_positive_int(
            source, "T3_GRANT_TTL_SECONDS", 300, problems
        ),
        t3_max_attempts=_positive_int(source, "T3_MAX_ATTEMPTS", 3, problems),
    )


def _positive_int(
    source: Mapping[str, str], key: str, default: int, problems: list[str]
) -> int:
    raw = source.get(key)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        problems.append(f"{key} must be an integer")
        return default
    if value <= 0:
        problems.append(f"{key} must be positive")
        return default
    return value
