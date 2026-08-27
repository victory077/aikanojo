from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from affinity import AffinityManager, get_affinity_level
from character import CharacterRegistry, build_system_prompt
from linter import format_for_discord
from memory import MemoryManager, build_memory_update_prompt
from prefs import PrefsManager

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"


class CharacterRegistryTests(unittest.TestCase):
    def test_loads_rinami_and_skips_template(self):
        registry = CharacterRegistry(
            characters_dir=ROOT / "characters",
            root_file=ROOT / "character.yaml",
        )
        ids = registry.ids()
        self.assertIn("rinami", ids)
        self.assertNotIn("your_oshi", ids)
        self.assertNotIn("_template", ids)
        self.assertEqual(registry.default().id, "rinami")
        self.assertEqual(registry.default().name, "姫崎 莉波")

    def test_loads_multiple_characters_from_directory(self):
        registry = CharacterRegistry(
            characters_dir=FIXTURES,
            root_file=FIXTURES / "missing.yaml",
        )
        self.assertEqual(set(registry.ids()), {"rinami", "kana"})
        self.assertEqual(registry.default().id, "rinami")
        self.assertEqual(registry.get("kana").name, "花")

    def test_unknown_falls_back_to_default(self):
        registry = CharacterRegistry(characters_dir=FIXTURES, root_file=FIXTURES / "missing.yaml")
        self.assertEqual(registry.get_or_default("nope").id, "rinami")

    def test_root_character_yaml_without_prompt_is_ignored(self):
        registry = CharacterRegistry(
            characters_dir=ROOT / "characters",
            root_file=ROOT / "character.yaml",
        )
        self.assertTrue(registry.exists("rinami"))
        self.assertEqual(registry.get("rinami").path.name, "rinami.yaml")


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.registry = CharacterRegistry(
            characters_dir=ROOT / "characters",
            root_file=ROOT / "character.yaml",
        )
        self.rinami = self.registry.get("rinami")

    def test_includes_voice_style_and_anti_apology_rules(self):
        _, level_prompt = get_affinity_level(20, self.rinami.affinity_levels)
        prompt = build_system_prompt(self.rinami, 20, "初対面", level_prompt, "")
        self.assertIn("口調の例", prompt)
        self.assertIn("なあに? プロデューサーくん?", prompt)
        self.assertIn("会話の安定ルール", prompt)
        self.assertIn("寿司", prompt)
        self.assertIn("関西弁", prompt)
        self.assertIn("謝りすぎない", prompt)
        self.assertNotIn("【この人の記憶】", prompt)

    def test_memory_is_injected_with_usage_rules(self):
        _, level_prompt = get_affinity_level(48, self.rinami.affinity_levels)
        prompt = build_system_prompt(
            self.rinami,
            48,
            "打ち解けてきた",
            level_prompt,
            "好: ほうじ茶、ホークス",
        )
        self.assertIn("【この人の記憶】", prompt)
        self.assertIn("ほうじ茶", prompt)
        self.assertIn("記憶の使い方", prompt)
        self.assertIn("復唱", prompt)

    def test_greeting_slots(self):
        self.assertIn("おはよう", self.rinami.greeting(True, 7) or "")
        self.assertIn("おやすみ", self.rinami.greeting(False, 22) or "")
        self.assertIn("深夜", self.rinami.greeting(True, 2) or "")

    def test_max_affinity_does_not_encourage_kansai(self):
        _, level_prompt = get_affinity_level(90, self.rinami.affinity_levels)
        self.assertIn("関西弁は禁止", level_prompt)
        self.assertNotIn("時々博多弁も出ます", level_prompt)


class PersistenceTests(unittest.TestCase):
    def test_affinity_migrates_legacy_and_isolates_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "affinity.json"
            path.write_text(json.dumps({
                "u1": {"affinity": 48, "message_count": 26}
            }), encoding="utf-8")
            manager = AffinityManager(file_path=path, default_character_id="rinami")
            self.assertEqual(manager.get_affinity("u1", "rinami"), 48)
            manager.add_affinity("u1", 2, character_id="kana", initial=20)
            self.assertEqual(manager.get_affinity("u1", "rinami"), 48)
            self.assertEqual(manager.get_affinity("u1", "kana"), 22)
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["u1"]["rinami"]["affinity"], 48)
            self.assertEqual(saved["u1"]["kana"]["affinity"], 22)

    def test_memory_migrates_legacy_and_isolates_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            path.write_text(json.dumps({
                "u1": "好: ほうじ茶"
            }), encoding="utf-8")
            manager = MemoryManager(file_path=path, default_character_id="rinami")
            self.assertEqual(manager.get_memory("u1", "rinami"), "好: ほうじ茶")
            manager.update_memory("u1", "好: ゲーム", character_id="kana")
            self.assertEqual(manager.get_memory("u1", "rinami"), "好: ほうじ茶")
            self.assertEqual(manager.get_memory("u1", "kana"), "好: ゲーム")

    def test_prefs_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prefs.json"
            manager = PrefsManager(file_path=path, default_character_id="rinami")
            self.assertEqual(manager.get_character_id("u1"), "rinami")
            manager.set_character_id("u1", "kana")
            again = PrefsManager(file_path=path, default_character_id="rinami")
            self.assertEqual(again.get_character_id("u1"), "kana")

    def test_memory_update_prompt_keeps_longer_snippets(self):
        prompt = build_memory_update_prompt("旧", "U" * 300, "B" * 300)
        self.assertIn("U" * 300, prompt)
        self.assertIn("ボット側の口調", prompt)


class LinterTests(unittest.TestCase):
    def test_strips_assistant_apologies(self):
        text = "申し訳ありませんが、今日はレッスンだよ"
        self.assertEqual(format_for_discord(text), "、今日はレッスンだよ")

    def test_still_converts_headings(self):
        self.assertEqual(format_for_discord("# 見出し"), "**見出し**")


if __name__ == "__main__":
    unittest.main()
