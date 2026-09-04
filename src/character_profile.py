"""キャラクタープロファイルの読み込みとユーザーごとの切り替え

config/character.yaml をデフォルト（莉波）として残し、
/change が作る config/character_<id>.yaml を追加プロファイルとして扱う。
再起動なしで /switch から切り替えられる。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).parent.parent
CONFIG_DIR = ROOT / "config"
PREFS_FILE = ROOT / "data" / "user_prefs.yaml"
DEFAULT_CHARACTER_ID = "rinami"


def slug_character_id(name: str) -> str:
    """キャラ名からファイル名用IDを作る"""
    slug = re.sub(r"[^\w]+", "_", name.strip(), flags=re.UNICODE).lower().strip("_")
    return slug or "character"


def _load_yaml(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        return data if isinstance(data, dict) else {}
    except (OSError, yaml.YAMLError):
        return {}


def _id_from_path(path: Path, data: dict, fallback_id: str) -> str:
    if data.get("id"):
        return str(data["id"]).strip()
    stem = path.stem
    prefix = "character_"
    if stem.startswith(prefix) and len(stem) > len(prefix):
        return stem[len(prefix):]
    return fallback_id


@dataclass
class CharacterProfile:
    """1キャラ分の設定と挨拶テンプレート"""

    id: str
    data: dict
    character_path: Path
    greetings_path: Path | None = None
    greetings: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return str(self.data.get("name") or self.id)

    @property
    def nickname(self) -> str:
        return str(self.data.get("nickname") or "")

    @property
    def personality(self) -> str:
        return str(self.data.get("personality") or "")

    @property
    def description(self) -> str:
        return str(self.data.get("description") or "")

    @property
    def affinity_levels(self) -> dict:
        return self.data.get("affinity_levels") or {}

    @property
    def affinity_config(self) -> dict:
        return self.data.get("affinity_config") or {}


class CharacterRegistry:
    """config/ 内のキャラYAMLを読み込む"""

    def __init__(self, config_dir: Path | None = None, default_id: str = DEFAULT_CHARACTER_ID):
        self.config_dir = Path(config_dir) if config_dir else CONFIG_DIR
        self.default_id = default_id
        self._profiles: dict[str, CharacterProfile] = {}
        self.reload()

    def reload(self) -> None:
        """YAMLを再読み込みする（/change 後や手動追加に追従）"""
        loaded: dict[str, CharacterProfile] = {}

        for path in sorted(self.config_dir.glob("character_*.yaml")):
            profile = self._load_character_file(path)
            if profile:
                self._attach_greetings(profile, dedicated=True)
                loaded[profile.id] = profile

        default_path = self.config_dir / "character.yaml"
        if default_path.exists():
            profile = self._load_character_file(default_path, fallback_id=self.default_id)
            if profile and profile.id not in loaded:
                self._attach_greetings(profile, dedicated=False)
                loaded[profile.id] = profile

        if not loaded:
            raise FileNotFoundError(
                f"キャラクターYAMLが見つかりません: {self.config_dir / 'character.yaml'}"
            )

        self._profiles = loaded

    def _attach_greetings(self, profile: CharacterProfile, dedicated: bool) -> None:
        if dedicated:
            candidates = [
                self.config_dir / f"greetings_{profile.id}.yaml",
                self.config_dir / "greetings.yaml",
            ]
        else:
            candidates = [
                self.config_dir / "greetings.yaml",
                self.config_dir / f"greetings_{profile.id}.yaml",
            ]
        for path in candidates:
            if path.exists():
                profile.greetings_path = path
                profile.greetings = _load_yaml(path)
                return
        profile.greetings_path = None
        profile.greetings = {}

    def _load_character_file(self, path: Path, fallback_id: str | None = None) -> CharacterProfile | None:
        data = _load_yaml(path)
        if not data.get("base_prompt"):
            return None
        char_id = _id_from_path(path, data, fallback_id or self.default_id)
        if not char_id:
            return None
        return CharacterProfile(id=char_id, data=data, character_path=path)

    def get(self, character_id: str) -> CharacterProfile:
        if character_id not in self._profiles:
            raise KeyError(f"unknown character: {character_id}")
        return self._profiles[character_id]

    def get_or_default(self, character_id: str | None) -> CharacterProfile:
        if character_id and character_id in self._profiles:
            return self._profiles[character_id]
        return self.default()

    def default(self) -> CharacterProfile:
        if self.default_id in self._profiles:
            return self._profiles[self.default_id]
        return next(iter(self._profiles.values()))

    def all(self) -> list[CharacterProfile]:
        return list(self._profiles.values())

    def ids(self) -> list[str]:
        return list(self._profiles.keys())

    def exists(self, character_id: str) -> bool:
        return character_id in self._profiles


class PrefsManager:
    """ユーザーごとの選択中キャラを YAML で永続化する"""

    def __init__(self, file_path: Path | None = None, default_character_id: str = DEFAULT_CHARACTER_ID):
        self.file_path = Path(file_path) if file_path else PREFS_FILE
        self.default_character_id = default_character_id
        self._data: dict[str, dict] = self._load()

    def _load(self) -> dict:
        data = _load_yaml(self.file_path)
        return data if isinstance(data, dict) else {}

    def _save(self) -> None:
        self.file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.file_path, "w", encoding="utf-8") as f:
            yaml.dump(self._data, f, allow_unicode=True, default_flow_style=False)

    def get_character_id(self, user_id: str) -> str:
        record = self._data.get(str(user_id)) or {}
        if isinstance(record, dict):
            return str(record.get("character") or self.default_character_id)
        return self.default_character_id

    def set_character_id(self, user_id: str, character_id: str) -> str:
        user_id = str(user_id)
        if user_id not in self._data or not isinstance(self._data[user_id], dict):
            self._data[user_id] = {}
        self._data[user_id]["character"] = character_id
        self._save()
        return character_id
