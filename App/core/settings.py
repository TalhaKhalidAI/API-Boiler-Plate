# settings.py - SQLite + MFA/OTP/RBAC version (configured from .env)
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr, Field, field_validator
from typing import Optional, Any
import os

from App.core.size_parser import parse_size


class Settings(BaseSettings):

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    MAX_LOGIN_ATTEMPTS: int = Field(default=5, ge=1, le=20)
    COOKIE_SECURE: bool = Field(
        default=False,
        description="Whether to set the 'Secure' flag on cookies",
    )
    HTTPS_ONLY: bool = Field(
        default=False,
        description="Whether to enforce HTTPS-only connections",
    )

    ADMIN_EMAIL: str = Field(default="admin@example.com")
    ADMIN_USERNAME: str = Field(default="admin")
    ADMIN_PASSWORD: SecretStr = Field(default=SecretStr("Admin@123"))

    # Security
    SECRET_KEY: SecretStr = Field(
        ...,
        min_length=32,
        description="Secret key for JWT token signing",
    )
    REDIS_URL: str = "redis://127.0.0.1:6379/0"
    ALGORITHM: str = Field(
        default="HS256",
        pattern="^(HS256|HS384|HS512|RS256|RS384|RS512|ES256|ES384|ES512|PS256|PS384|PS512)$",
    )
    MAX_DECOMPRESSED_BODY_SIZE: int = Field(
        default=4 * 1024 * 1024,
        ge=1,
        description="Maximum decompressed request body size in bytes",
    )
    ENABLE_GZIP: bool = Field(False, description="enable gzip")
    GZIP_COMPRESS_LEVEL: int = Field(
        default=5,
        ge=1,
        le=9,
        description="gzip compression level (1=fastest, 9=smallest)",
    )

    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(
        default=15,
        ge=1,
        le=10080,
        description="Access token expiration time in minutes",
    )
    REFRESH_TOKEN_TTL_SECONDS: int = Field(
        default=7 * 24 * 3600,
        ge=300,
        description="Refresh token lifetime in seconds",
    )
    MAX_BODY_SIZE: int = Field(
        default=1024 * 1024,
        ge=1,
        description="Maximum request body size in bytes",
    )

    # Advanced Production Features
    KILL_SWITCH_ENABLED: bool = Field(
        default=False,
        description="Global kill switch to disable the API (Maintenance Mode)",
    )
    RATE_LIMIT_DEFAULT: str = Field(
        default="100/minute",
        description="Default rate limit for all endpoints",
    )

    # SQLite Configuration
    SQLITE_DATABASE_URL: str = Field(
        default="sqlite:///./app.db",
        description="SQLite database URL",
    )
    DATABASE_ECHO: bool = Field(
        default=False,
        description="Enable SQL query logging",
    )

    # Environment & CORS
    ENVIRONMENT: str = Field(default="development")
    ALLOWED_ORIGINS: str = Field(default="*")

    # Logging
    LOG_FILEPATH: str = Field(
        default="./logs/",
        description="Path to log files directory",
    )

    # Argon2 Hashing
    MEMORY_COST: int = Field(default=65536, ge=1024, le=131072)
    PARALLELISM: int = Field(default=2, ge=1, le=8)
    HASH_LENGTH: int = Field(default=32, ge=16, le=64)
    SALT_LENGTH: int = Field(default=16, ge=8, le=64)

    # Email Configuration
    EMAIL_ENABLED: bool = Field(default=False)
    EMAIL_SMTP_HOST: str = Field(default="localhost")
    EMAIL_SMTP_PORT: int = Field(default=1025)
    EMAIL_SMTP_USERNAME: str = Field(default="")
    EMAIL_SMTP_PASSWORD: SecretStr = Field(default=SecretStr(""))
    EMAIL_FROM: str = Field(default="noreply@example.com")
    EMAIL_FROM_NAME: str = Field(default="API Boilerplate")
    EMAIL_USE_TLS: bool = Field(default=False)
    EMAIL_USE_SSL: bool = Field(default=False)
    EMAIL_TIMEOUT: int = Field(default=15, ge=5, le=60)
    EMAIL_OTP_TTL_SECONDS: int = Field(default=300, ge=60, le=900)
    EMAIL_OTP_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=10)
    EMAIL_CA_BUNDLE: Optional[str] = Field(default="")

    # Server
    LISTEN_IP: Optional[str] = Field("0.0.0.0")
    PORT: int = Field(8002)
    AUTO_RELOAD: bool = Field(False)
    WORKER: int = Field(3)

    # MFA
    ENABLE_MFA: bool = Field(default=False, description="Enable MFA login")
    MFA_CHALLENGE_TTL_SECONDS: int = Field(default=300, ge=60, le=900)
    MFA_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=10)
    MFA_ISSUER_NAME: str = Field(default="API Boilerplate")

    @field_validator("SECRET_KEY", mode="before")
    @classmethod
    def validate_secret_key(cls, v: Any) -> Any:
        env = os.getenv("ENVIRONMENT", "development")
        if env == "production" and (v is None or v == ""):
            raise ValueError("SECRET_KEY must be set in production")
        return v

    @field_validator("MAX_BODY_SIZE", mode="before")
    @classmethod
    def validate_max_body_size(cls, v: Any) -> int:
        if v is None:
            return 1024 * 1024
        if isinstance(v, str):
            return parse_size(v)
        if isinstance(v, int):
            if v <= 0:
                raise ValueError(f"MAX_BODY_SIZE must be positive, got {v}")
            return v
        raise ValueError(f"MAX_BODY_SIZE must be str or int, got {type(v)}")

    @field_validator("RATE_LIMIT_DEFAULT", mode="before")
    @classmethod
    def validate_rate_limit(cls, v: Any) -> Any:
        if v is None:
            return "100/minute"
        v_str = str(v).strip()
        if v_str.isdigit():
            return f"{v_str}/minute"
        if "/" not in v_str:
            return f"{v_str}/minute"
        return v_str

    @property
    def database_url(self) -> str:
        """Get async SQLite database URL (sqlite+aiosqlite://...)."""
        url = self.SQLITE_DATABASE_URL.strip()
        if url.startswith("sqlite+aiosqlite://"):
            return url
        if url.startswith("sqlite://"):
            return url.replace("sqlite://", "sqlite+aiosqlite://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """Get sync SQLite database URL."""
        url = self.SQLITE_DATABASE_URL.strip()
        if url.startswith("sqlite+aiosqlite://"):
            return url.replace("sqlite+aiosqlite://", "sqlite://", 1)
        return url

    @property
    def secret_key_str(self) -> str:
        return self.SECRET_KEY.get_secret_value()

    def get_argon2_params(self) -> dict:
        return {
            "memory_cost": self.MEMORY_COST,
            "parallelism": self.PARALLELISM,
            "hash_len": self.HASH_LENGTH,
        }


settings = Settings()
