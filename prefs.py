"""ユーザーごとの推しキャラ選択"""
from __future__ import annotations

import json
from pathlib import Path

PREFS_FILE = Path(__file__).parent / "user_prefs.json"


class PrefsManager:
    """ユーザーごとの設定（選択中のキャラなど）を管理する"""

    def __init__(self, file_path: Path | None = None, default_character_id: str = "rinami"):
        self.file_path = Path(file_path) if file_path else PREFS_FILE
        self.default_character_id = default_character_id
        self._data: dict[str, dict] = self._load()

    def _load(self) -> dict:
        if self.file_path.exists():
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict):
                    return data
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get_character_id(self, user_id: str) -> str:
        record = self._data.get(str(user_id)) or {}
        return str(record.get("character") or self.default_character_id)

    def set_character_id(self, user_id: str, character_id: str) -> str:
        user_id = str(user_id)
        if user_id not in self._data or not isinstance(self._data[user_id], dict):
            self._data[user_id] = {}
        self._data[user_id]["character"] = character_id
        self._save()
        return character_id
