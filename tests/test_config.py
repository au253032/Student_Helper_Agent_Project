"""Tests for environment/settings validation."""

from __future__ import annotations

import pytest

from config import get_settings


def test_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("MODEL_NAME", "openai:gpt-5.5")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        get_settings()


def test_placeholder_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "your_api_key_here")
    monkeypatch.setenv("MODEL_NAME", "openai:gpt-5.5")
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        get_settings()


def test_model_name_requires_provider_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("MODEL_NAME", "gpt-4o-mini")
    with pytest.raises(ValueError, match="provider:model"):
        get_settings()


def test_valid_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("MODEL_NAME", "openai:gpt-5.5")
    settings = get_settings()
    assert settings.openai_api_key == "sk-test"
    assert settings.model_name == "openai:gpt-5.5"
