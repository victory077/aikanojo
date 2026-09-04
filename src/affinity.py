"""ユーザー好感度管理モジュール"""
from __future__ import annotations

import yaml
from pathlib import Path
from typing import Optional

from character_profile import DEFAULT_CHARACTER_ID

# 好感度データの保存先
AFFINITY_FILE = Path(__file__).parent.parent / "data" / "user_affinity.yaml"


def _is_legacy_user_record(value: object) -> bool:
    """旧形式 {affinity, message_count} かどうか"""
    return isinstance(value, dict) and "affinity" in value and not any(
        isinstance(v, dict) and "affinity" in v for v in value.values()
    )


class AffinityManager:
    """ユーザー×キャラごとの好感度を管理するクラス"""

    def __init__(
        self,
        initial_affinity: int = 20,
        max_affinity: int = 100,
        min_affinity: int = 0,
        file_path: Optional[Path] = None,
        default_character_id: str = DEFAULT_CHARACTER_ID,
    ):
        self.initial_affinity = initial_affinity
        self.max_affinity = max_affinity
        self.min_affinity = min_affinity
        self.file_path = Path(file_path) if file_path else AFFINITY_FILE
        self.default_character_id = default_character_id
        self._data: dict[str, dict] = self._normalize(self._load())

    def _load(self) -> dict:
        """YAMLから好感度データを読み込む"""
        if self.file_path.exists():
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                if isinstance(data, dict):
                    return data
            except (yaml.YAMLError, OSError):
                return {}
        return {}

    def _normalize(self, raw: dict) -> dict:
        """旧形式 user_id → {affinity,...} を user_id → {character_id → {...}} に変換"""
        normalized: dict[str, dict] = {}
        for user_id, value in raw.items():
            if _is_legacy_user_record(value):
                normalized[str(user_id)] = {self.default_character_id: dict(value)}
            elif isinstance(value, dict):
                nested: dict[str, dict] = {}
                for char_id, record in value.items():
                    if isinstance(record, dict):
                        nested[str(char_id)] = record
                normalized[str(user_id)] = nested
        return normalized

    def _save(self) -> None:
        """好感度データをYAMLファイルに保存する"""
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file_path, "w", encoding="utf-8") as f:
            yaml.dump(self._data, f, allow_unicode=True, default_flow_style=False)

    def _ensure_record(
        self, user_id: str, character_id: str, initial: Optional[int] = None
    ) -> dict:
        user_id = str(user_id)
        character_id = str(character_id)
        if user_id not in self._data:
            self._data[user_id] = {}
        if character_id not in self._data[user_id]:
            self._data[user_id][character_id] = {
                "affinity": initial if initial is not None else self.initial_affinity,
                "message_count": 0,
            }
            self._save()
        return self._data[user_id][character_id]

    def get_affinity(
        self,
        user_id: str,
        character_id: Optional[str] = None,
        initial: Optional[int] = None,
    ) -> int:
        """ユーザーの好感度を取得する"""
        character_id = character_id or self.default_character_id
        return self._ensure_record(user_id, character_id, initial=initial)["affinity"]

    def add_affinity(
        self,
        user_id: str,
        amount: int = 1,
        character_id: Optional[str] = None,
        initial: Optional[int] = None,
        min_affinity: Optional[int] = None,
        max_affinity: Optional[int] = None,
    ) -> int:
        """好感度を加算する(範囲内に収める)"""
        character_id = character_id or self.default_character_id
        record = self._ensure_record(user_id, character_id, initial=initial)
        lo = self.min_affinity if min_affinity is None else min_affinity
        hi = self.max_affinity if max_affinity is None else max_affinity
        new_affinity = max(lo, min(hi, record["affinity"] + amount))
        record["affinity"] = new_affinity
        record["message_count"] = record.get("message_count", 0) + 1
        self._save()
        return new_affinity

    def set_affinity(
        self,
        user_id: str,
        value: int,
        character_id: Optional[str] = None,
        min_affinity: Optional[int] = None,
        max_affinity: Optional[int] = None,
    ) -> int:
        """好感度を直接設定する"""
        character_id = character_id or self.default_character_id
        lo = self.min_affinity if min_affinity is None else min_affinity
        hi = self.max_affinity if max_affinity is None else max_affinity
        value = max(lo, min(hi, value))
        record = self._ensure_record(user_id, character_id)
        record["affinity"] = value
        self._save()
        return value

    def get_stats(
        self,
        user_id: str,
        character_id: Optional[str] = None,
        initial: Optional[int] = None,
    ) -> dict:
        """ユーザーの統計情報を取得する"""
        character_id = character_id or self.default_character_id
        record = self._ensure_record(user_id, character_id, initial=initial)
        return {
            "affinity": record.get("affinity", self.initial_affinity),
            "message_count": record.get("message_count", 0),
        }


def get_affinity_level(affinity: int, levels: dict) -> tuple[str, str]:
    """
    好感度に応じたレベル名とプロンプト追加文を返す

    Args:
        affinity: 現在の好感度
        levels: character.yamlのaffinity_levels

    Returns:
        (レベル名, プロンプト追加文)
    """
    if not levels:
        return "", ""

    # しきい値でソート(降順)
    sorted_levels = sorted(
        levels.items(),
        key=lambda x: x[1].get("threshold", 0),
        reverse=True
    )

    for level_name, level_data in sorted_levels:
        if affinity >= level_data.get("threshold", 0):
            return level_data.get("description", level_name), level_data.get("prompt_addition", "")

    # デフォルト(最低レベル)
    first_level = list(levels.values())[0]
    return first_level.get("description", ""), first_level.get("prompt_addition", "")
