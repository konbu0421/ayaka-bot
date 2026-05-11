"""Tests for Yoi character definition and prompt integrity."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from ai_router.characters import Character, CharacterLoader
from ai_router.config import RouterConfig


YOI_YAML_PATH = Path("config/characters/yoi.yaml")


def _make_config(path: str) -> RouterConfig:
    config = RouterConfig()
    config.characters.default = path
    return config


class TestYoiYaml:
    def test_yoi_yaml_exists(self) -> None:
        assert YOI_YAML_PATH.exists(), "config/characters/yoi.yaml が存在しない"

    def test_yoi_yaml_valid(self) -> None:
        with open(YOI_YAML_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        char = Character(**data)
        assert char.name == "yoi"
        assert char.display_name == "宵（よい）"

    def test_yoi_system_prompt_identity(self) -> None:
        with open(YOI_YAML_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        prompt: str = data["system_prompt"]
        assert "宵（よい）" in prompt, "人格名が含まれていない"
        assert "私" in prompt, "一人称「私」が含まれていない"

    def test_yoi_system_prompt_no_banned_patterns(self) -> None:
        with open(YOI_YAML_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        prompt: str = data["system_prompt"]
        # 「アシスタント」「AI」は禁止事項の説明文に出現するため除外し、
        # 実際の語尾テンプレートのみを検査する
        banned_speech_patterns = ["ですわ", "だよん", "っす", "〜なの！", "〜よ！"]
        for pattern in banned_speech_patterns:
            assert pattern not in prompt, f"禁止パターン「{pattern}」がプロンプトに含まれている"

    def test_yoi_system_prompt_has_required_sections(self) -> None:
        with open(YOI_YAML_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        prompt: str = data["system_prompt"]
        required = ["# 人格", "# 話し方", "# ふるまい", "# 禁止事項"]
        for section in required:
            assert section in prompt, f"必須セクション「{section}」がない"

    def test_yoi_system_prompt_length(self) -> None:
        with open(YOI_YAML_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        prompt: str = data["system_prompt"]
        # プロンプトが極端に短くも長くもないこと
        assert 100 < len(prompt) < 3000, f"プロンプト長が想定外: {len(prompt)}"


class TestYoiCharacterLoader:
    def test_loader_loads_yoi(self) -> None:
        config = _make_config(str(YOI_YAML_PATH))
        loader = CharacterLoader(config)
        char = loader.get_default()
        assert char.name == "yoi"
        assert char.display_name == "宵（よい）"

    def test_loader_yoi_prompt_non_empty(self) -> None:
        config = _make_config(str(YOI_YAML_PATH))
        loader = CharacterLoader(config)
        char = loader.get_default()
        assert len(char.system_prompt) > 0

    def test_loader_yoi_get_by_name(self) -> None:
        config = _make_config(str(YOI_YAML_PATH))
        loader = CharacterLoader(config)
        # get() で "default" キーに yoi が登録されている
        char = loader.get("default")
        assert char is not None
        assert char.name == "yoi"
