"""
Application configuration via environment variables.

All LOOP credentials are loaded from environment — never hardcoded.
"""
from __future__ import annotations

from enum import Enum
from functools import lru_cache
from typing import Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    SANDBOX = "sandbox"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------ #
    # LOOP API — sourced from official documentation
    # Sandbox base URL: https://sandbox.loop.co.ke/gateway
    # Auth URL: https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token
    # ------------------------------------------------------------------ #
    loop_consumer_key: str = Field(default="", description="OAuth2 Consumer Key from Developer Portal")
    loop_consumer_secret: str = Field(default="", description="OAuth2 Consumer Secret from Developer Portal")
    loop_merchant_till: str = Field(default="", description="Merchant till number")
    loop_till_secret_key: str = Field(default="", description="HMAC signing secret for the till")
    loop_environment: Environment = Field(default=Environment.SANDBOX)
    loop_api_base_url: str = Field(
        default="https://sandbox.loop.co.ke/gateway",
        description="LOOP API gateway base URL (from official docs)",
    )
    loop_auth_url: str = Field(
        default="https://sandbox.loop.co.ke/gateway/auth/1.0/oauth2/token",
        description="OAuth2 token endpoint (from official docs)",
    )
    loop_webhook_callback_url: str = Field(
        default="",
        description="Public HTTPS URL for async payment callbacks",
    )

    # ------------------------------------------------------------------ #
    # Database
    # ------------------------------------------------------------------ #
    database_url: str = Field(
        default="postgresql+asyncpg://loop_user:loop_password@localhost:5432/loop_dev"
    )

    # ------------------------------------------------------------------ #
    # MCP Server
    # ------------------------------------------------------------------ #
    mcp_secret_key: str = Field(default="", description="Secret for MCP session tokens")
    mcp_host: str = Field(default="0.0.0.0")
    mcp_port: int = Field(default=8001)

    # ------------------------------------------------------------------ #
    # API / App
    # ------------------------------------------------------------------ #
    app_env: str = Field(default="development")
    app_host: str = Field(default="0.0.0.0")
    app_port: int = Field(default=8000)
    secret_key: str = Field(default="", description="Application secret key")

    # ------------------------------------------------------------------ #
    # Logging — secrets are NEVER logged
    # ------------------------------------------------------------------ #
    log_level: str = Field(default="INFO")
    log_secrets: bool = Field(default=False, description="Must always be false")

    # ------------------------------------------------------------------ #
    # Agent
    # ------------------------------------------------------------------ #
    anthropic_api_key: str = Field(default="", description="Anthropic API key for Claude")
    agent_model: str = Field(default="claude-sonnet-4-5")

    @field_validator("log_secrets", mode="before")
    @classmethod
    def never_log_secrets(cls, v: bool) -> bool:
        if v:
            raise ValueError("LOG_SECRETS must never be true — secrets must never be logged")
        return False

    @field_validator("loop_environment", mode="before")
    @classmethod
    def validate_environment(cls, v: str) -> str:
        v = str(v).lower()
        if v not in ("sandbox", "production"):
            raise ValueError(f"LOOP_ENVIRONMENT must be 'sandbox' or 'production', got: {v!r}")
        return v

    @model_validator(mode="after")
    def production_requires_confirmed_url(self) -> "Settings":
        if self.loop_environment == Environment.PRODUCTION:
            if "sandbox" in self.loop_api_base_url:
                raise ValueError(
                    "Production environment must not use sandbox URL. "
                    "[LOOP INFORMATION REQUIRED: Production API base URL]"
                )
        return self

    @property
    def is_sandbox(self) -> bool:
        return self.loop_environment == Environment.SANDBOX

    @property
    def is_production(self) -> bool:
        return self.loop_environment == Environment.PRODUCTION

    @property
    def has_loop_credentials(self) -> bool:
        return bool(
            self.loop_consumer_key
            and self.loop_consumer_secret
            and self.loop_merchant_till
            and self.loop_till_secret_key
        )

    def require_loop_credentials(self) -> None:
        """Raise if LOOP credentials are not configured."""
        missing = []
        if not self.loop_consumer_key:
            missing.append("LOOP_CONSUMER_KEY")
        if not self.loop_consumer_secret:
            missing.append("LOOP_CONSUMER_SECRET")
        if not self.loop_merchant_till:
            missing.append("LOOP_MERCHANT_TILL")
        if not self.loop_till_secret_key:
            missing.append("LOOP_TILL_SECRET_KEY")
        if missing:
            raise EnvironmentError(
                f"Missing required LOOP credentials: {', '.join(missing)}. "
                "See docs/HUMAN_INPUT_REQUIRED.md for how to obtain them."
            )

    def safe_repr(self) -> dict:
        """Return a representation safe for logging — no secrets."""
        return {
            "loop_environment": self.loop_environment.value,
            "loop_api_base_url": self.loop_api_base_url,
            "loop_auth_url": self.loop_auth_url,
            "loop_merchant_till": self.loop_merchant_till,
            "has_credentials": self.has_loop_credentials,
            "loop_consumer_key_set": bool(self.loop_consumer_key),
            "loop_consumer_secret_set": bool(self.loop_consumer_secret),
            "loop_till_secret_key_set": bool(self.loop_till_secret_key),
            "app_env": self.app_env,
            "log_level": self.log_level,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
