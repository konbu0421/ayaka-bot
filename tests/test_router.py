"""Tests for AIRouter provider resolution logic."""

from __future__ import annotations

import pytest

from ai_router.config import RouterConfig
from ai_router.router import AIRouter


def make_config(active: str = "ollama", ollama_enabled: bool = True) -> RouterConfig:
    config = RouterConfig()
    config.active_provider = active
    config.providers.ollama.enabled = ollama_enabled
    return config


def test_get_active_provider_ollama() -> None:
    router = AIRouter(make_config(active="ollama"))
    provider = router.get_active_provider()
    assert provider.name == "ollama"


def test_get_all_providers_contains_ollama() -> None:
    router = AIRouter(make_config())
    providers = router.get_all_providers()
    assert "ollama" in providers


def test_get_all_providers_disabled_ollama_is_empty() -> None:
    router = AIRouter(make_config(ollama_enabled=False))
    providers = router.get_all_providers()
    assert len(providers) == 0


def test_active_provider_name_property() -> None:
    router = AIRouter(make_config(active="ollama"))
    assert router.active_provider_name == "ollama"


def test_get_active_provider_unknown_raises() -> None:
    router = AIRouter(make_config(active="nonexistent"))
    with pytest.raises(RuntimeError, match="not configured"):
        router.get_active_provider()


def test_provider_implements_protocol() -> None:
    from ai_router.providers.base import ProviderProtocol
    router = AIRouter(make_config())
    provider = router.get_active_provider()
    assert isinstance(provider, ProviderProtocol)


def test_get_all_providers_returns_copy() -> None:
    router = AIRouter(make_config())
    p1 = router.get_all_providers()
    p2 = router.get_all_providers()
    assert p1 is not p2
