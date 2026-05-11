"""Configuration loading from YAML + environment variables."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerConfig(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000


class OllamaProviderConfig(BaseModel):
    enabled: bool = True
    base_url: str = "http://localhost:11434"
    model: str = "llama3.3-swallow-8b"
    timeout_seconds: int = 120


class AnthropicProviderConfig(BaseModel):
    enabled: bool = False
    api_key_env: str = "ANTHROPIC_API_KEY"
    model: str = "claude-sonnet-4-6"
    monthly_budget_usd: float = 30.0


class BedrockProviderConfig(BaseModel):
    enabled: bool = False
    region: str = "ap-northeast-1"
    model_id: str = "anthropic.claude-sonnet-4-6-v1:0"


class ProvidersConfig(BaseModel):
    ollama: OllamaProviderConfig = Field(default_factory=OllamaProviderConfig)
    anthropic: AnthropicProviderConfig = Field(default_factory=AnthropicProviderConfig)
    bedrock: BedrockProviderConfig = Field(default_factory=BedrockProviderConfig)


class CharactersConfig(BaseModel):
    default: str = "./config/characters/default.yaml"


class StorageConfig(BaseModel):
    sqlite_path: str = "./data/router.db"


class LoggingConfig(BaseModel):
    level: str = "INFO"
    format: str = "json"


class RouterConfig(BaseModel):
    server: ServerConfig = Field(default_factory=ServerConfig)
    active_provider: str = "ollama"
    providers: ProvidersConfig = Field(default_factory=ProvidersConfig)
    characters: CharactersConfig = Field(default_factory=CharactersConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    logging: LoggingConfig = Field(default_factory=LoggingConfig)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ROUTER_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    config_path: str = "./config/config.yaml"
    log_level: str = "INFO"

    def load_router_config(self) -> RouterConfig:
        path = Path(self.config_path)
        if path.exists():
            with open(path) as f:
                data: dict[str, Any] = yaml.safe_load(f) or {}
            return RouterConfig(**data)
        return RouterConfig()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


@lru_cache(maxsize=1)
def get_router_config() -> RouterConfig:
    return get_settings().load_router_config()
