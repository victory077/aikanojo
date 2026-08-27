# AI彼女BOT - 莉波 (Rinami)

Discord上でローカルLLMを使ったAI彼女BOTです。学園アイドルマスターの姫崎莉波をモデルにしています。
推しの口調・性格・記憶の残し方は YAML でチューニングできます。

## 機能

- **キャラクターロールプレイ**: YAMLで定義されたキャラクター設定に基づいて応答
- **推しの追加・切り替え**: `characters/` に YAML を足して `/character` で選択
- **ユーザー別好感度システム**: 会話内容に応じて好感度が増減（-5〜+5）。キャラごとに独立
- **ユーザー別記憶**: 重要な会話内容を圧縮保存（最大2000文字）。キャラごとに独立
- **時間帯別挨拶**: 起動・停止時に時間に応じたセリフ（キャラYAMLから）
- **Discord向け出力整形**: Linterによる自動フォーマット

## セットアップ

### 1. 依存関係のインストール
```bash
uv sync
```

### 2. 環境変数の設定
`.env`ファイルを作成:
```env
DISCORD_BOT_TOKEN=your_discord_bot_token
LM_STUDIO_API_KEY=lm-studio
LM_STUDIO_BASE_URL=http://localhost:1234/v1
MODEL_IDENTIFIER=your_model_name
NOTIFY_CHANNEL_ID=your_channel_id
```

### 3. 起動
```bash
uv run python main.py
```

## コマンド

| コマンド | 説明 |
|----------|------|
| `/ask <メッセージ>` | いまの推しに話しかける |
| `/affinity` | いまの推しとの好感度を確認 |
| `/character` | 登録キャラの一覧 |
| `/character name:<id>` | 推しを切り替える |
| `/shutdown` | BOTを停止（管理者のみ） |

## 推しのチューニング

会話の雰囲気は **YAML が本体** です。コードを触らなくても口調を変えられます。

| やりたいこと | 編集するところ |
|--------------|----------------|
| 莉波の口調・禁則（寿司のごり押し、関西弁、謝りすぎ） | `characters/rinami.yaml` の `style_rules` と `base_prompt` |
| 口調のサンプル | `voice_examples` |
| 記憶の使い方 | `memory_rules` |
| 好感度ごとの態度 | `affinity_levels` |
| 起動・おやすみのセリフ | `greetings` |
| 新しい推しを足す | `characters/_template.yaml` をコピーして `characters/<id>.yaml` |

追加した YAML は BOT 再起動後に `/character` へ出ます。好感度と記憶はキャラごとに分かれるので、莉波に戻しても会話は混ざりません。

## ファイル構成

```
aikanojo/
├── main.py                 # メインBOT
├── character.py            # キャラ読み込み・プロンプト組み立て
├── prefs.py                # ユーザーごとの推し選択
├── characters/
│   ├── rinami.yaml         # 莉波
│   └── _template.yaml      # 新しい推し用テンプレート
├── affinity.py             # 好感度管理
├── memory.py               # 記憶管理
├── linter.py               # 出力整形
├── linter.yaml             # 整形ルール
├── user_affinity.json      # 好感度データ（自動生成）
├── user_memory.json        # 記憶データ（自動生成）
├── user_prefs.json         # 推し選択（自動生成）
└── .env                    # 環境変数
```

## テスト

```bash
uv run python -m unittest discover -s tests -v
```

## ライセンス

MIT
