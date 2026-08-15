"""Application configuration.

Settings are loaded from (in increasing priority):
  1. built-in defaults below
  2. a YAML file at ``TRACKHARBOR_CONFIG`` (if present)
  3. environment variables (``TRACKHARBOR_*``)

The filesystem is authoritative for the music collection (plan rule 0.1.1).
``music_root`` is therefore only a path the server reads/writes during
explicit user-approved commits; it is never modified as a side effect of
booting the server.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _load_yaml_file(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
    except FileNotFoundError:
        return {}
    return data if isinstance(data, dict) else {}


class Settings(BaseSettings):
    """Runtime configuration for the TrackHarbor server."""

    model_config = SettingsConfigDict(
        env_prefix="TRACKHARBOR_",
        env_file=None,
        case_sensitive=False,
        extra="ignore",
    )

    # --- Core runtime -----------------------------------------------------
    environment: str = Field(default="development", description="deployment environment")
    host: str = Field(default="127.0.0.1", description="bind host")
    port: int = Field(default=8000, description="bind port")
    log_level: str = Field(default="INFO", description="structlog level")
    log_json: bool = Field(default=False, description="emit JSON logs (production)")

    # --- Database ---------------------------------------------------------
    # SQLite first; migration path to PostgreSQL (plan section 2.1).
    database_url: str = Field(
        default="sqlite:///./data/trackharbor.db",
        description="SQLAlchemy database URL",
    )

    # --- Library ----------------------------------------------------------
    music_root: Path | None = Field(
        default=None,
        description="canonical music root; the server never writes here on boot",
    )

    # --- Derived data -----------------------------------------------------
    # Transcode cache and derived streaming files live OUTSIDE the canonical
    # library (plan rule 0.1.3).
    derived_data_root: Path = Field(
        default=Path("./data/derived"),
        description="root for transcode cache and derived streaming files",
    )

    # --- Identity ---------------------------------------------------------
    # Stable server identity used by federation (plan S12) and pairing.
    # Generated on first boot if absent; persisted in the server_identity table.
    server_id: str | None = Field(default=None, description="stable server identifier")

    # --- CORS -------------------------------------------------------------
    # Origins allowed to make cross-origin requests to the API. In development
    # this defaults to allowing all origins so the Vite dev server can talk to
    # the API. In production, set TRACKHARBOR_CORS_ORIGINS to a comma-separated
    # allow-list (e.g. "https://music.example.com").
    cors_origins: list[str] = Field(
        default_factory=lambda: ["*"],
        description="allowed CORS origins (default: all)",
    )

    @field_validator("music_root", "derived_data_root", mode="before")
    @classmethod
    def _coerce_path(cls, v: Any) -> Any:
        if v is None or v == "":
            return v
        return Path(v) if not isinstance(v, Path) else v

    @classmethod
    def load(cls, config_path: Path | str | None = None) -> Settings:
        """Load settings from defaults < YAML file < environment.

        ``config_path`` defaults to the ``TRACKHARBOR_CONFIG`` env var.
        """
        path = Path(config_path) if config_path else None
        if path is None:
            env_cfg = os.environ.get("TRACKHARBOR_CONFIG", "").strip()
            if env_cfg:
                env_path = Path(env_cfg)
                if env_path.is_file():
                    path = env_path
        yaml_overrides = _load_yaml_file(path) if path and path.is_file() else {}
        # Environment variables (TRACKHARBOR_*) take precedence over the YAML
        # file; pydantic-settings reads them automatically, so we only pass
        # YAML values for keys the environment did not set.
        merged: dict[str, Any] = {}
        for key, value in yaml_overrides.items():
            env_key = f"TRACKHARBOR_{key.upper()}"
            merged[key] = os.environ.get(env_key, value)
        return cls(**merged)


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the cached process-wide settings instance."""
    global _settings
    if _settings is None:
        _settings = Settings.load()
    return _settings


def reset_settings() -> None:
    """Reset the cached settings (used by tests)."""
    global _settings
    _settings = None
