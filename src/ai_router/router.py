"""AI Router — provider resolution and lifecycle management."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .config import RouterConfig
from .providers.base import ProviderProtocol
from .providers.ollama import OllamaProvider

if TYPE_CHECKING:
    pass


class AIRouter:
    def __init__(self, config: RouterConfig) -> None:
        self._config = config
        self._active_provider_name: str = config.active_provider
        self._providers: dict[str, ProviderProtocol] = {}
        self._init_providers()

    def _init_providers(self) -> None:
        if self._config.providers.ollama.enabled:
            self._providers["ollama"] = OllamaProvider(self._config)

    def get_active_provider(self) -> ProviderProtocol:
        name = self._active_provider_name
        if name not in self._providers:
            raise RuntimeError(
                f"Provider '{name}' is not configured or not enabled. "
                f"Available providers: {list(self._providers.keys())}"
            )
        return self._providers[name]

    def get_all_providers(self) -> dict[str, ProviderProtocol]:
        return dict(self._providers)

    @property
    def active_provider_name(self) -> str:
        return self._active_provider_name
