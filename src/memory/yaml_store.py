"""YAML記憶ストア - 既存の3層記憶システム（短期・中期・長期）

ChromaDB導入後も互換レイヤーとして残す。
長期記憶（permanent）と短期記憶（recent）のKV保存を担当。
キャラ切り替え後も混ざらないよう、ユーザー×キャラで保存する。
"""
from __future__ import annotations

import yaml
from pathlib import Path
from datetime import datetime

from character_profile import DEFAULT_CHARACTER_ID

MAX_PERMANENT_LENGTH = 300  # 長期記憶の最大文字数
MAX_RECENT_LENGTH = 200    # 短期記憶の最大文字数
MAX_TOPICS = 10            # 中期記憶の最大件数

# デフォルトパス（ManagerやChromaStoreから上書き可能）
DEFAULT_MEMORY_FILE = Path(__file__).parent.parent.parent / "data" / "user_memory.yaml"


def _is_legacy_user_record(value: object) -> bool:
    """旧形式 {permanent, recent, topics} かどうか"""
    return isinstance(value, dict) and "permanent" in value and isinstance(
        value.get("permanent"), str
    )


class YAMLMemoryStore:
    """YAMLベースの記憶ストレージ

    既存のYAML形式の記憶データを読み書きする。
    ChromaDBと併用して、構造化データ（permanent/recent）の保存を担当。
    """

    def __init__(
        self,
        memory_file: Path | None = None,
        default_character_id: str = DEFAULT_CHARACTER_ID,
    ):
        self._file = memory_file or DEFAULT_MEMORY_FILE
        self.default_character_id = default_character_id
        self._data: dict[str, dict] = self._normalize(self._load())

    def _load(self) -> dict:
        """YAMLファイルから記憶データを読み込む"""
        if self._file.exists():
            try:
                with open(self._file, "r", encoding="utf-8") as f:
                    data = yaml.safe_load(f) or {}
                if isinstance(data, dict):
                    return data
            except (yaml.YAMLError, OSError):
                return {}
        return {}

    def _normalize(self, raw: dict) -> dict:
        """旧形式 user_id → {permanent,...} を user_id → {character_id → {...}} に変換"""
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
        """記憶データをYAMLファイルに保存する"""
        self._file.parent.mkdir(parents=True, exist_ok=True)
        with open(self._file, "w", encoding="utf-8") as f:
            yaml.dump(self._data, f, allow_unicode=True, default_flow_style=False)

    def _ensure_record(self, user_id: str, character_id: str | None = None) -> dict:
        """ユーザー×キャラのデータ構造を確保"""
        user_id = str(user_id)
        character_id = str(character_id or self.default_character_id)
        if user_id not in self._data:
            self._data[user_id] = {}
        if character_id not in self._data[user_id]:
            self._data[user_id][character_id] = {
                "permanent": "",
                "topics": [],
                "recent": "",
            }
        return self._data[user_id][character_id]

    # === 長期記憶(permanent) ===
    def get_permanent(self, user_id: str, character_id: str | None = None) -> str:
        """長期記憶を取得(名前、好み、約束など)"""
        record = self._ensure_record(user_id, character_id)
        return record.get("permanent", "")

    def update_permanent(self, user_id: str, content: str, character_id: str | None = None) -> None:
        """長期記憶を更新"""
        record = self._ensure_record(user_id, character_id)
        if len(content) > MAX_PERMANENT_LENGTH:
            content = content[:MAX_PERMANENT_LENGTH]
        record["permanent"] = content
        self._save()

    # === 短期記憶(recent) ===
    def get_recent(self, user_id: str, character_id: str | None = None) -> str:
        """短期記憶を取得(直近の会話要約)"""
        record = self._ensure_record(user_id, character_id)
        return record.get("recent", "")

    def update_recent(self, user_id: str, content: str, character_id: str | None = None) -> None:
        """短期記憶を更新"""
        record = self._ensure_record(user_id, character_id)
        if len(content) > MAX_RECENT_LENGTH:
            content = content[:MAX_RECENT_LENGTH]
        record["recent"] = content
        self._save()

    # === 中期記憶(topics) ===
    def get_topics(self, user_id: str, character_id: str | None = None) -> list[str]:
        """全ての中期記憶を取得"""
        record = self._ensure_record(user_id, character_id)
        return record.get("topics", [])

    def get_relevant_topics(
        self, user_id: str, message: str, character_id: str | None = None
    ) -> list[str]:
        """ユーザーの発言に関連する中期記憶を取得(キーワードマッチ)"""
        topics = self.get_topics(user_id, character_id)
        if not topics or not message:
            return []

        message_lower = message.lower()
        relevant = []
        for topic in topics:
            topic_content = topic.split("|")[0] if "|" in topic else topic
            words = topic_content.replace("の話", "").replace("の約束", "").split()
            for word in words:
                if len(word) >= 2 and word.lower() in message_lower:
                    relevant.append(topic)
                    break

        return relevant[:3]

    def add_topic(self, user_id: str, topic: str, character_id: str | None = None) -> None:
        """中期記憶にトピックを追加"""
        record = self._ensure_record(user_id, character_id)
        topics = record.get("topics", [])

        today = datetime.now().strftime("%Y-%m-%d")
        topic_with_date = f"{topic}|{today}"

        topics = [t for t in topics if not t.startswith(topic.split("|")[0])]
        topics.insert(0, topic_with_date)

        record["topics"] = topics[:MAX_TOPICS]
        self._save()


def build_memory_update_prompt(old_permanent: str, old_recent: str,
                                user_msg: str, bot_reply: str) -> str:
    """記憶更新用のプロンプトを構築(3層対応)"""
    return f"""会話から記憶を更新してください。

[ルール]
- 比喩・アナロジー禁止(事実のみ)
- 異なるトピックを無理に結びつけない
- 簡潔に(略語OK)

[現在の基本情報]
{old_permanent if old_permanent else "(なし)"}

[直近の記憶]
{old_recent if old_recent else "(なし)"}

[新しい会話]
U:{user_msg[:150]}
B:{bot_reply[:150]}

以下の形式で出力:
PERMANENT: 名前/好み/約束(変更あれば)
RECENT: 今回の会話の要約(1行)
TOPIC: 新しい話題があれば(なければ空)"""
