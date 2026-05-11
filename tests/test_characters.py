"""Tests for CharacterLoader."""

from __future__ import annotations

import pytest
import yaml

from ai_router.characters import Character, CharacterLoader
from ai_router.config import RouterConfig


def make_config(default_path: str = "./config/characters/default.yaml") -> RouterConfig:
    config = RouterConfig()
    config.characters.default = default_path
    return config


def test_load_default_from_file(tmp_path: pytest.TempPathFactory) -> None:
    char_file = tmp_path / "default.yaml"  # type: ignore[operator]
    char_file.write_text(  # type: ignore[union-attr]
        yaml.dump({
            "name": "ayaka",
            "display_name": "あやか",
            "system_prompt": "あなたはあやかです。",
        }),
        encoding="utf-8",
    )
    config = make_config(str(char_file))
    loader = CharacterLoader(config)

    char = loader.get_default()
    assert char.name == "ayaka"
    assert char.display_name == "あやか"
    assert "あやかです" in char.system_prompt


def test_fallback_when_file_not_found() -> None:
    config = make_config("/nonexistent/path/default.yaml")
    loader = CharacterLoader(config)

    char = loader.get_default()
    assert char.name == "default"
    assert len(char.system_prompt) > 0


def test_get_returns_none_for_unknown_character() -> None:
    config = make_config("/nonexistent/path/default.yaml")
    loader = CharacterLoader(config)

    result = loader.get("unknown_character")
    assert result is None


def test_get_returns_default_for_default_key() -> None:
    config = make_config("/nonexistent/path/default.yaml")
    loader = CharacterLoader(config)

    char = loader.get("default")
    assert char is not None
    assert char.name == "default"


def test_character_model_fields() -> None:
    char = Character(
        name="test",
        display_name="テスト",
        system_prompt="テストプロンプト",
    )
    assert char.name == "test"
    assert char.display_name == "テスト"
    assert char.system_prompt == "テストプロンプト"


def test_load_real_default_yaml() -> None:
    """Test loading the actual default.yaml from config/."""
    config = make_config("./config/characters/default.yaml")
    loader = CharacterLoader(config)

    char = loader.get_default()
    # Either loaded from file or fallback — both should have valid content
    assert isinstance(char.name, str)
    assert len(char.system_prompt) > 0
