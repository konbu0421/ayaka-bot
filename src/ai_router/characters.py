"""Character (system prompt) loader from YAML files."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel

from .config import RouterConfig


class Character(BaseModel):
    name: str
    display_name: str
    system_prompt: str


class CharacterLoader:
    def __init__(self, config: RouterConfig) -> None:
        self._config = config
        self._characters: dict[str, Character] = {}
        self._load_default()

    def _load_default(self) -> None:
        path = Path(self._config.characters.default)
        if path.exists():
            with open(path) as f:
                data = yaml.safe_load(f)
            self._characters["default"] = Character(**data)
        else:
            self._characters["default"] = Character(
                name="default",
                display_name="アシスタント",
                system_prompt="あなたは親しみやすく、技術的な話題に強いアシスタントです。日本語で簡潔に答えてください。",
            )

    def get_default(self) -> Character:
        return self._characters["default"]

    def get(self, name: str) -> Optional[Character]:
        return self._characters.get(name)
