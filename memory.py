"""ユーザー記憶管理モジュール - 会話の重要情報を圧縮保存"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

MEMORY_FILE = Path(__file__).parent / "user_memory.json"
MAX_MEMORY_LENGTH = 2000
CONVO_SNIPPET_LENGTH = 400


class MemoryManager:
    """ユーザー×キャラごとの記憶を管理するクラス"""

    def __init__(self, file_path: Optional[Path] = None, default_character_id: str = "rinami"):
        self.file_path = Path(file_path) if file_path else MEMORY_FILE
        self.default_character_id = default_character_id
        self._data: dict[str, dict[str, str]] = self._normalize(self._load())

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

    def _normalize(self, raw: dict) -> dict[str, dict[str, str]]:
        """旧形式 user_id → str を user_id → {character_id → str} に変換"""
        normalized: dict[str, dict[str, str]] = {}
        for user_id, value in raw.items():
            if isinstance(value, str):
                normalized[str(user_id)] = {self.default_character_id: value}
            elif isinstance(value, dict):
                nested = {
                    str(char_id): str(text)
                    for char_id, text in value.items()
                    if text is not None
                }
                normalized[str(user_id)] = nested
        return normalized

    def _save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file_path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)

    def get_memory(self, user_id: str, character_id: Optional[str] = None) -> str:
        character_id = character_id or self.default_character_id
        return self._data.get(str(user_id), {}).get(str(character_id), "")

    def update_memory(self, user_id: str, new_memory: str, character_id: Optional[str] = None) -> None:
        user_id = str(user_id)
        character_id = str(character_id or self.default_character_id)
        if len(new_memory) > MAX_MEMORY_LENGTH:
            new_memory = new_memory[:MAX_MEMORY_LENGTH]
        if user_id not in self._data:
            self._data[user_id] = {}
        self._data[user_id][character_id] = new_memory
        self._save()

    def has_memory(self, user_id: str, character_id: Optional[str] = None) -> bool:
        return len(self.get_memory(user_id, character_id)) > 0


def build_memory_update_prompt(old_memory: str, user_msg: str, bot_reply: str) -> str:
    """記憶更新用のプロンプトを構築"""
    return f"""既存の記憶と新しい会話から、重要情報を圧縮して更新してください。

【ルール】
- 出力は2000文字以内。記憶データのみ（説明・前置き不要）
- 形式: 名 / 好 / 約 / 話 の短い見出しでまとめる
- 重要度: 名前>好み>約束>繰り返された話題
- 古い/些細な情報、今回の会話に出ていない推測は削除可
- ボット側の口調や感情表現は記憶しない
- 同じ好みを何度も追記しない。既存の項目を更新する

【既存記憶】
{old_memory if old_memory else "(なし)"}

【新しい会話】
U:{user_msg[:CONVO_SNIPPET_LENGTH]}
B:{bot_reply[:CONVO_SNIPPET_LENGTH]}

【更新後の記憶】"""
