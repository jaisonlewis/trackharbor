"""S0: configuration loading precedence (defaults < YAML < env)."""

from __future__ import annotations

from pathlib import Path

from trackharbor.config import Settings


def test_defaults():
    s = Settings()
    assert s.environment == "development"
    assert s.port == 8000
    assert s.database_url.startswith("sqlite:///")


def test_env_overrides_default(monkeypatch):
    monkeypatch.setenv("TRACKHARBOR_PORT", "9999")
    monkeypatch.setenv("TRACKHARBOR_ENVIRONMENT", "production")
    s = Settings()
    assert s.port == 9999
    assert s.environment == "production"


def test_yaml_overrides_default(tmp_path: Path, monkeypatch):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("port: 7777\nenvironment: staging\n", encoding="utf-8")
    monkeypatch.setenv("TRACKHARBOR_CONFIG", str(cfg))
    s = Settings.load()
    assert s.port == 7777
    assert s.environment == "staging"


def test_env_overrides_yaml(tmp_path: Path, monkeypatch):
    cfg = tmp_path / "config.yaml"
    cfg.write_text("port: 7777\n", encoding="utf-8")
    monkeypatch.setenv("TRACKHARBOR_CONFIG", str(cfg))
    monkeypatch.setenv("TRACKHARBOR_PORT", "8888")
    s = Settings.load()
    assert s.port == 8888
