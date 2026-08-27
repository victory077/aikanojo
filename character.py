"""推しキャラクターの読み込みとシステムプロンプト組み立て"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml

ROOT = Path(__file__).parent
CHARACTERS_DIR = ROOT / "characters"
ROOT_CHARACTER_FILE = ROOT / "character.yaml"


@dataclass
class Character:
    id: str
    data: dict
    path: Path

    @property
    def name(self) -> str:
        return self.data.get("name", self.id)

    @property
    def nickname(self) -> str:
        return self.data.get("nickname", "")

    @property
    def personality(self) -> str:
        return self.data.get("personality", "")

    @property
    def description(self) -> str:
        return self.data.get("description", "")

    @property
    def is_default(self) -> bool:
        return bool(self.data.get("default", False))

    @property
    def base_prompt(self) -> str:
        return (self.data.get("base_prompt") or "").strip()

    @property
    def style_rules(self) -> str:
        return (self.data.get("style_rules") or "").strip()

    @property
    def memory_rules(self) -> str:
        return (self.data.get("memory_rules") or "").strip()

    @property
    def voice_examples(self) -> list[str]:
        examples = self.data.get("voice_examples") or []
        return [str(x).strip() for x in examples if str(x).strip()]

    @property
    def affinity_levels(self) -> dict:
        return self.data.get("affinity_levels") or {}

    @property
    def affinity_config(self) -> dict:
        return self.data.get("affinity_config") or {}

    @property
    def temperature(self) -> float:
        tuning = self.data.get("tuning") or {}
        try:
            return float(tuning.get("temperature", 0.7))
        except (TypeError, ValueError):
            return 0.7

    def greeting(self, is_startup: bool, hour: int) -> Optional[str]:
        greetings = self.data.get("greetings") or {}
        key = "startup" if is_startup else "shutdown"
        slots = greetings.get(key) or []
        for slot in slots:
            if not isinstance(slot, dict):
                continue
            start = int(slot.get("start", 0))
            end = int(slot.get("end", 24))
            text = slot.get("text")
            if text is None:
                continue
            if start <= hour < end:
                return str(text)
        return None


class CharacterRegistry:
    """characters/*.yaml と互換用の character.yaml を読み込む"""

    def __init__(self, characters_dir: Optional[Path] = None, root_file: Optional[Path] = None):
        self.characters_dir = characters_dir or CHARACTERS_DIR
        self.root_file = root_file or ROOT_CHARACTER_FILE
        self._characters: dict[str, Character] = {}
        self.reload()

    def reload(self) -> None:
        loaded: dict[str, Character] = {}

        if self.characters_dir.exists():
            for path in sorted(self.characters_dir.glob("*.yaml")):
                if path.name.startswith("_"):
                    continue
                character = self._load_file(path)
                if character:
                    loaded[character.id] = character

        # ルート character.yaml は、同IDが characters/ に無いときだけ使う
        if self.root_file.exists():
            character = self._load_file(self.root_file, fallback_id="rinami")
            if character and character.id not in loaded:
                loaded[character.id] = character

        if not loaded:
            raise FileNotFoundError(
                f"キャラクターYAMLが見つかりません: {self.characters_dir} または {self.root_file}"
            )

        self._characters = loaded

    def _load_file(self, path: Path, fallback_id: Optional[str] = None) -> Optional[Character]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except (OSError, yaml.YAMLError):
            return None

        if not isinstance(data, dict) or not data.get("base_prompt"):
            return None

        char_id = str(data.get("id") or fallback_id or path.stem).strip()
        if not char_id:
            return None
        return Character(id=char_id, data=data, path=path)

    def get(self, character_id: str) -> Character:
        if character_id not in self._characters:
            raise KeyError(f"unknown character: {character_id}")
        return self._characters[character_id]

    def get_or_default(self, character_id: Optional[str]) -> Character:
        if character_id and character_id in self._characters:
            return self._characters[character_id]
        return self.default()

    def default(self) -> Character:
        marked = [c for c in self._characters.values() if c.is_default]
        if marked:
            return marked[0]
        if "rinami" in self._characters:
            return self._characters["rinami"]
        return next(iter(self._characters.values()))

    def all(self) -> list[Character]:
        return list(self._characters.values())

    def ids(self) -> list[str]:
        return list(self._characters.keys())

    def exists(self, character_id: str) -> bool:
        return character_id in self._characters


def _format_voice_examples(examples: list[str], limit: int = 8) -> str:
    if not examples:
        return ""
    lines = "\n".join(f"- {ex}" for ex in examples[:limit])
    return f"【口調の例（この感じで話す。丸写しはしない）】\n{lines}"


def _format_profile(character: Character) -> str:
    profile = character.data.get("profile") or {}
    if not isinstance(profile, dict) or not profile:
        return ""

    bits = []
    if profile.get("age"):
        bits.append(f"{profile['age']}歳")
    if profile.get("hometown"):
        bits.append(str(profile["hometown"]))
    hobbies = profile.get("hobbies") or []
    if hobbies:
        bits.append("趣味: " + "、".join(str(h) for h in hobbies))
    if not bits:
        return ""
    return "【プロフィール】\n" + " / ".join(bits)


DEFAULT_MEMORY_RULES = """【記憶の使い方】
- 今の話題に関係する名前・好み・約束だけ、会話の流れで自然に触れる
- 記憶を箇条書きで復唱したり、「覚えてるよ」と確認したりしない
- 関係ない記憶は出さない
- 感情メモは態度ににじませるだけで、本人に言い直さない"""


def build_system_prompt(character: Character, affinity: int, level_name: str, level_prompt: str, memory: str) -> str:
    """好感度・記憶・口調ルールを含めたシステムプロンプトを組み立てる"""
    sections = [character.base_prompt]

    profile = _format_profile(character)
    if profile:
        sections.append(profile)

    voice = _format_voice_examples(character.voice_examples)
    if voice:
        sections.append(voice)

    if character.style_rules:
        sections.append(character.style_rules)

    sections.append(f"【好感度: {affinity}/100 - {level_name}】\n{level_prompt}".rstrip())

    if memory:
        memory_rules = character.memory_rules or DEFAULT_MEMORY_RULES
        sections.append(f"{memory_rules}\n\n【この人の記憶】\n{memory}")

    return "\n\n".join(section.strip() for section in sections if section and section.strip())
