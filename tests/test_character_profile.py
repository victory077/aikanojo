"""キャラクタープロファイル読み込みと切り替えのユニットテスト"""
from __future__ import annotations

from pathlib import Path

import pytest

from character_profile import (
    CharacterRegistry,
    PrefsManager,
    slug_character_id,
)


RINAMI_YAML = """
id: rinami
name: "姫崎 莉波"
personality: "母性的なお姉さん"
base_prompt: |
  テスト用莉波
affinity_levels:
  low:
    threshold: 0
    description: "初対面"
    prompt_addition: "遠慮がち"
affinity_config:
  initial: 20
  max: 100
  min: 0
"""

KANA_YAML = """
id: kana
name: "花"
personality: "元気"
description: "テスト用の二人目"
base_prompt: |
  テスト用の花
"""

SKIPPED_YAML = """
id: skipped
name: "読まれない"
base_prompt: |
  アンダースコア始まりは character_ ではないので対象外
"""

GREETINGS_YAML = """
startup:
  early_morning:
    - "おはようテスト"
shutdown:
  night:
    - "おやすみテスト"
"""

KANA_GREETINGS = """
startup:
  noon:
    - "花だよ"
"""


@pytest.fixture
def config_dir(tmp_path: Path) -> Path:
    (tmp_path / "character.yaml").write_text(RINAMI_YAML, encoding="utf-8")
    (tmp_path / "greetings.yaml").write_text(GREETINGS_YAML, encoding="utf-8")
    (tmp_path / "character_kana.yaml").write_text(KANA_YAML, encoding="utf-8")
    (tmp_path / "greetings_kana.yaml").write_text(KANA_GREETINGS, encoding="utf-8")
    (tmp_path / "_ignored.yaml").write_text(SKIPPED_YAML, encoding="utf-8")
    return tmp_path


class TestSlugCharacterId:
    def test_ascii_name(self):
        assert slug_character_id("Nezuko") == "nezuko"

    def test_spaces_and_symbols(self):
        assert slug_character_id("  Foo-Bar  ") == "foo_bar"

    def test_empty_falls_back(self):
        assert slug_character_id("   ") == "character"


class TestCharacterRegistry:
    def test_loads_default_and_extra(self, config_dir: Path):
        registry = CharacterRegistry(config_dir=config_dir)
        assert set(registry.ids()) == {"rinami", "kana"}
        assert registry.default().id == "rinami"
        assert registry.default().name == "姫崎 莉波"
        assert registry.get("kana").name == "花"

    def test_pairs_greetings_files(self, config_dir: Path):
        registry = CharacterRegistry(config_dir=config_dir)
        rinami = registry.get("rinami")
        kana = registry.get("kana")
        assert rinami.greetings["startup"]["early_morning"] == ["おはようテスト"]
        assert kana.greetings["startup"]["noon"] == ["花だよ"]

    def test_unknown_falls_back_to_default(self, config_dir: Path):
        registry = CharacterRegistry(config_dir=config_dir)
        assert registry.get_or_default("nope").id == "rinami"

    def test_reload_picks_up_new_file(self, config_dir: Path):
        registry = CharacterRegistry(config_dir=config_dir)
        assert not registry.exists("sena")
        (config_dir / "character_sena.yaml").write_text(
            'id: sena\nname: "星南"\nbase_prompt: |\n  テスト\n',
            encoding="utf-8",
        )
        registry.reload()
        assert registry.exists("sena")
        assert registry.get("sena").name == "星南"

    def test_suffixed_file_overrides_character_yaml(self, tmp_path: Path):
        (tmp_path / "character.yaml").write_text(RINAMI_YAML, encoding="utf-8")
        (tmp_path / "character_rinami.yaml").write_text(
            'id: rinami\nname: "上書き莉波"\nbase_prompt: |\n  override\n',
            encoding="utf-8",
        )
        registry = CharacterRegistry(config_dir=tmp_path)
        assert registry.get("rinami").name == "上書き莉波"

    def test_skips_yaml_without_base_prompt(self, tmp_path: Path):
        (tmp_path / "character.yaml").write_text(RINAMI_YAML, encoding="utf-8")
        (tmp_path / "character_empty.yaml").write_text("name: 空\n", encoding="utf-8")
        registry = CharacterRegistry(config_dir=tmp_path)
        assert not registry.exists("empty")

    def test_real_config_has_rinami(self):
        root = Path(__file__).resolve().parents[1]
        registry = CharacterRegistry(config_dir=root / "config")
        assert registry.exists("rinami")
        assert registry.default().id == "rinami"
        assert registry.get("rinami").character_path.name == "character.yaml"


class TestPrefsManager:
    def test_roundtrip(self, tmp_path: Path):
        path = tmp_path / "prefs.yaml"
        manager = PrefsManager(file_path=path, default_character_id="rinami")
        assert manager.get_character_id("u1") == "rinami"
        manager.set_character_id("u1", "kana")
        again = PrefsManager(file_path=path, default_character_id="rinami")
        assert again.get_character_id("u1") == "kana"


class TestSwitchFlow:
    """ユーザーがキャラを切り替えたとき、プロンプト用データが入れ替わる"""

    def test_selected_character_prompt_differs(self, config_dir: Path, tmp_path: Path):
        registry = CharacterRegistry(config_dir=config_dir)
        prefs = PrefsManager(file_path=tmp_path / "prefs.yaml", default_character_id="rinami")

        current = registry.get_or_default(prefs.get_character_id("u1"))
        assert "莉波" in current.data["base_prompt"]

        prefs.set_character_id("u1", "kana")
        switched = registry.get_or_default(prefs.get_character_id("u1"))
        assert switched.id == "kana"
        assert "花" in switched.data["base_prompt"]
        assert "莉波" not in switched.data["base_prompt"]
