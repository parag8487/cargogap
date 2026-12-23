"""Application settings. Only ``CARGOGAP_*`` variables are read.

Provider keys belonging to other tools on the machine (``OPENAI_API_KEY`` and similar) are ignored
deliberately: live extraction must be configured for this application on purpose.
"""

from __future__ import annotations

import re
from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


class AuthMode(StrEnum):
    #: Single reviewer, no login. Only safe on loopback or a private network.
    LOCAL = "local"
    #: Every request needs a bearer token that maps to a reviewer and a workspace.
    TOKEN = "token"  # noqa: S105
    #: No login on a public address. Each browser gets its own private, limited workspace.
    GUEST = "guest"


class StorageMode(StrEnum):
    DISK = "disk"
    #: For hosts whose disk is emptied on every restart.
    DATABASE = "database"


class LlmProvider(StrEnum):
    #: OpenAI, or any endpoint that speaks its chat completions API.
    OPENAI = "openai"
    ANTHROPIC = "anthropic"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CARGOGAP_",
        env_file=REPOSITORY_ROOT / ".env",
        env_ignore_empty=True,
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://cargogap:cargogap-local@127.0.0.1:15432/cargogap"
    #: Keep connections open between requests. Turn off where an idle server should sleep.
    database_pool: bool = True
    storage: StorageMode = StorageMode.DISK
    data_dir: Path = REPOSITORY_ROOT / "data"
    fixtures_dir: Path = REPOSITORY_ROOT / "fixtures"
    frontend_dir: Path = REPOSITORY_ROOT / "frontend" / "dist"

    auth_mode: AuthMode = AuthMode.LOCAL
    reviewer_name: str = "Local reviewer"
    #: ``token=reviewer name@workspace`` entries separated by semicolons.
    access_tokens: SecretStr = SecretStr("")
    #: Host headers to answer, separated by commas. Blocks DNS rebinding against loopback.
    allowed_hosts: str = "localhost,127.0.0.1,[::1]"
    #: Refuse every write except scenario simulation, for a public sample.
    read_only: bool = False

    #: Limits in guest mode, for one visitor and for all of them together.
    guest_max_cases: int = Field(default=20, gt=0)
    guest_max_bytes: int = Field(default=20 * 1024 * 1024, gt=0)
    all_guests_max_bytes: int = Field(default=200 * 1024 * 1024, gt=0)
    #: Guest work is deleted when nobody has changed it for this many days.
    guest_days: int = Field(default=7, gt=0)

    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    max_pdf_pages: int = Field(default=60, gt=0)
    pdf_timeout_seconds: float = Field(default=20, gt=0)

    llm_provider: LlmProvider | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None
    llm_base_url: str | None = None
    llm_timeout_seconds: float = Field(default=60, gt=0)
    llm_max_requests: int = Field(default=8, gt=0)
    llm_max_total_tokens: int = Field(default=40_000, gt=0)
    #: Model calls started in an hour, by one workspace and by everybody together.
    llm_runs_per_hour: int = Field(default=30, gt=0)
    llm_total_runs_per_hour: int = Field(default=120, gt=0)

    @field_validator("database_url")
    @classmethod
    def _name_the_driver(cls, url: str) -> str:
        """Hosting platforms hand out ``postgres://`` addresses, which name no driver."""
        return re.sub(r"^postgres(ql)?://", "postgresql+psycopg://", url)

    @model_validator(mode="after")
    def _token_mode_needs_tokens(self) -> Self:
        if self.auth_mode is AuthMode.TOKEN and not self.access_tokens.get_secret_value().strip():
            raise ValueError("CARGOGAP_AUTH_MODE=token requires CARGOGAP_ACCESS_TOKENS")
        return self

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_provider and self.llm_model and self.llm_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
