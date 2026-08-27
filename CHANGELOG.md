# Changelog

## [0.4.0] - 2026-08-27

### Added
- 推しキャラの YAML パック（`characters/`）と `/character` コマンド
- 新しい推し用テンプレート（`characters/_template.yaml`）
- ユーザーごとの推し選択（`user_prefs.json`）
- キャラ別の好感度・記憶（既存データは莉波へ自動移行）
- 口調サンプル・会話安定ルール・記憶の使い方をプロンプトへ注入
- 起動・停止挨拶をキャラ YAML の `greetings` から読み込み
- `linter.yaml` の `voice_forbidden` で AI 特有の謝罪フレーズを削除
- ユニットテスト（`tests/`）

### Changed
- 莉波の口調を安定させるよう `style_rules` を追加（寿司のごり押し・関西弁・謝りすぎを抑制）
- 記憶更新プロンプトを構造化（名前 / 好み / 約束を優先）

---

## [0.3.0] - 2026-02-05

### Added
- 時間帯別挨拶機能（起動・停止時に時間に応じたセリフ）
- `/shutdown`コマンド（管理者のみ、おやすみメッセージ付き）
- 出力整形システム（`linter.py`, `linter.yaml`）
  - 見出しを太字に変換
  - Discord非対応記法の自動修正

### Changed
- 起動・停止メッセージをキャラクターに合わせた口調に変更

---

## [0.2.0] - 2026-02-05

### Added
- ユーザー別記憶システム（`memory.py`）
  - 会話の重要情報を圧縮保存（最大2000文字）
  - `user_memory.json`に永続化
- メッセージ感情分析による好感度変動（-5〜+5）
- Discord 2000文字制限対応（分割送信）

### Changed
- システムプロンプトに記憶情報を含めるよう更新

---

## [0.1.0] - 2026-02-05

### Added
- 基本的なDiscord BOT機能
- `/ask`コマンドでLLMに質問
- `/affinity`コマンドで好感度確認
- ユーザー別好感度システム（`affinity.py`）
  - `user_affinity.json`に永続化
- キャラクター設定ファイル（`character.yaml`）
  - 姫崎莉波のプロフィール・性格・口調
  - 好感度レベル別の態度変化
- LM Studio連携（OpenAI互換API）
