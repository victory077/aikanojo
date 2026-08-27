import discord
from discord import app_commands
from discord.ext import commands
from openai import OpenAI
from dotenv import load_dotenv
import os
import json
import re
from datetime import datetime
from typing import Optional

from affinity import AffinityManager, get_affinity_level
from memory import MemoryManager, build_memory_update_prompt
from linter import format_for_discord
from character import Character, CharacterRegistry, build_system_prompt
from prefs import PrefsManager

# 設定読み込み
load_dotenv()
DISCORD_BOT_TOKEN = os.getenv('DISCORD_BOT_TOKEN')
LM_STUDIO_API_KEY = os.getenv('LM_STUDIO_API_KEY')
LM_STUDIO_BASE_URL = os.getenv('LM_STUDIO_BASE_URL')
MODEL_IDENTIFIER = os.getenv('MODEL_IDENTIFIER')
NOTIFY_CHANNEL_ID = os.getenv('NOTIFY_CHANNEL_ID')  # 通知チャンネルID

registry = CharacterRegistry()
default_character = registry.default()

affinity_manager = AffinityManager(default_character_id=default_character.id)
memory_manager = MemoryManager(default_character_id=default_character.id)
prefs_manager = PrefsManager(default_character_id=default_character.id)

# Discord Bot設定
intents = discord.Intents.default()
intents.messages = True
intents.message_content = True

bot = commands.Bot(command_prefix='!', intents=intents)
client = OpenAI(base_url=LM_STUDIO_BASE_URL, api_key=LM_STUDIO_API_KEY)


def character_for(user_id: str) -> Character:
    """ユーザーが選択中の推し。削除済みならデフォルトに戻す"""
    requested = prefs_manager.get_character_id(user_id)
    return registry.get_or_default(requested)


def build_user_system_prompt(user_id: str) -> tuple[Character, str]:
    """ユーザーの推し・好感度・記憶からシステムプロンプトを構築する"""
    character = character_for(user_id)
    cfg = character.affinity_config
    affinity = affinity_manager.get_affinity(
        user_id,
        character.id,
        initial=cfg.get("initial", 20),
    )
    level_name, level_prompt = get_affinity_level(affinity, character.affinity_levels)
    memory = memory_manager.get_memory(user_id, character.id)
    prompt = build_system_prompt(character, affinity, level_name, level_prompt, memory)
    return character, prompt


def analyze_message_sentiment(user_message: str) -> int:
    """
    メッセージの内容を分析して好感度の変動値を返す
    ひどい内容: -5 ~ -1
    普通: +1
    優しい内容: +2 ~ +5
    """
    try:
        response = client.chat.completions.create(
            model=MODEL_IDENTIFIER,
            messages=[
                {"role": "system", "content": """あなたはメッセージの感情分析をするAIです。
ユーザーのメッセージが「優しい・褒め言葉・好意的」か「普通」か「ひどい・侮辱的・攻撃的」かを判定し、
好感度の変動値を-5から+5の整数で返してください。

判定基準:
- +5: とても優しい、愛情表現、褒め言葉
- +3: 優しい、気遣い、励まし
- +1: 普通の会話、質問
- -1: 少し失礼、からかい
- -3: 失礼、批判的
- -5: 非常にひどい、侮辱、暴言

JSONフォーマットで回答: {"score": 数値, "reason": "理由"}"""},
                {"role": "user", "content": user_message}
            ],
            temperature=0.3,
        )

        result_text = response.choices[0].message.content
        json_match = re.search(r'\{[^}]+\}', result_text)
        if json_match:
            result = json.loads(json_match.group())
            score = int(result.get("score", 1))
            return max(-5, min(5, score))
    except Exception as e:
        print(f"Sentiment analysis error: {e}")

    return 1  # デフォルトは+1


def get_time_greeting(is_startup: bool = True) -> str:
    """時間帯に応じた挨拶を生成（デフォルトキャラの YAML から）"""
    hour = datetime.now().hour
    text = registry.default().greeting(is_startup, hour)
    if text:
        return text
    return "やっほー" if is_startup else "またね"


@bot.event
async def on_ready():
    print(f'Logged in as {bot.user}')
    print(f'Characters: {", ".join(f"{c.name} ({c.id})" for c in registry.all())}')
    print(f'Default: {registry.default().name} ({registry.default().id})')
    await bot.tree.sync()

    if NOTIFY_CHANNEL_ID:
        try:
            channel = bot.get_channel(int(NOTIFY_CHANNEL_ID))
            if channel:
                await channel.send(get_time_greeting(is_startup=True))
        except Exception as e:
            print(f"Failed to send startup message: {e}")


@bot.tree.command(name="ask", description="推しに話しかける")
async def ask(interaction: discord.Interaction, message: str):
    await interaction.response.defer()

    user_id = str(interaction.user.id)

    try:
        affinity_change = analyze_message_sentiment(message)
        character = character_for(user_id)
        cfg = character.affinity_config

        affinity_manager.add_affinity(
            user_id,
            affinity_change,
            character_id=character.id,
            initial=cfg.get("initial", 20),
            min_affinity=cfg.get("min", 0),
            max_affinity=cfg.get("max", 100),
        )

        _, system_prompt = build_user_system_prompt(user_id)

        if affinity_change < 0:
            mood_hint = f"\n\n【注意: ユーザーの発言は少し失礼でした。好感度が{affinity_change}下がりました。少し傷ついた様子で返答してください。謝りすぎないでください】"
        elif affinity_change >= 3:
            mood_hint = f"\n\n【注意: ユーザーの発言はとても優しかったです。好感度が+{affinity_change}上がりました。嬉しそうに返答してください。はしゃぎすぎず、寿司や方言を無理に出さないでください】"
        else:
            mood_hint = ""

        response = client.chat.completions.create(
            model=MODEL_IDENTIFIER,
            messages=[
                {"role": "system", "content": system_prompt + mood_hint},
                {"role": "user", "content": message}
            ],
            temperature=character.temperature,
        )
        reply = response.choices[0].message.content

        reply = format_for_discord(reply)

        if len(reply) <= 2000:
            await interaction.followup.send(reply)
        else:
            chunks = [reply[i:i+1990] for i in range(0, len(reply), 1990)]
            for i, chunk in enumerate(chunks):
                if i == 0:
                    await interaction.followup.send(chunk)
                else:
                    await interaction.channel.send(chunk)

        try:
            old_memory = memory_manager.get_memory(user_id, character.id)
            memory_prompt = build_memory_update_prompt(old_memory, message, reply)
            memory_response = client.chat.completions.create(
                model=MODEL_IDENTIFIER,
                messages=[{"role": "user", "content": memory_prompt}],
                temperature=0.3,
                max_tokens=500,
            )
            new_memory = memory_response.choices[0].message.content.strip()
            memory_manager.update_memory(user_id, new_memory, character.id)
        except Exception:
            pass

    except Exception as e:
        await interaction.followup.send(f"エラーが発生しました: {str(e)}")


@bot.tree.command(name="affinity", description="自分の好感度を確認する")
async def check_affinity(interaction: discord.Interaction):
    user_id = str(interaction.user.id)
    character = character_for(user_id)
    cfg = character.affinity_config
    stats = affinity_manager.get_stats(user_id, character.id, initial=cfg.get("initial", 20))
    affinity = stats.get("affinity", 0)
    message_count = stats.get("message_count", 0)

    level_name, _ = get_affinity_level(affinity, character.affinity_levels)

    embed = discord.Embed(
        title=f"💕 {character.name}との関係",
        color=discord.Color.pink()
    )
    embed.add_field(name="好感度", value=f"{affinity}/100", inline=True)
    embed.add_field(name="状態", value=level_name, inline=True)
    embed.add_field(name="会話回数", value=f"{message_count}回", inline=True)
    embed.set_footer(text=f"推し: {character.name} ({character.id})")

    await interaction.response.send_message(embed=embed)


async def character_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    current_lower = current.lower()
    choices: list[app_commands.Choice[str]] = []
    for char in registry.all():
        haystack = f"{char.id} {char.name} {char.nickname}".lower()
        if current_lower in haystack:
            label = f"{char.name} ({char.id})"
            choices.append(app_commands.Choice(name=label[:100], value=char.id))
    return choices[:25]


@bot.tree.command(name="character", description="推しキャラを確認・切り替える")
@app_commands.describe(name="切り替えたいキャラのID（省略すると一覧）")
@app_commands.autocomplete(name=character_autocomplete)
async def character_cmd(interaction: discord.Interaction, name: Optional[str] = None):
    user_id = str(interaction.user.id)
    current = character_for(user_id)

    if name is None:
        lines = []
        for char in registry.all():
            mark = " ← いまの推し" if char.id == current.id else ""
            desc = char.personality or char.description
            extra = f" — {desc}" if desc else ""
            lines.append(f"• **{char.name}** (`{char.id}`){extra}{mark}")

        embed = discord.Embed(
            title="推し一覧",
            description="\n".join(lines) if lines else "キャラがありません",
            color=discord.Color.purple(),
        )
        embed.add_field(
            name="切り替え",
            value="`/character name:<id>`",
            inline=False,
        )
        embed.add_field(
            name="新しい推しを追加",
            value="`characters/_template.yaml` をコピーして `characters/<id>.yaml` を作り、BOTを再起動",
            inline=False,
        )
        await interaction.response.send_message(embed=embed)
        return

    requested = name.strip()
    if not registry.exists(requested):
        known = ", ".join(f"`{c.id}`" for c in registry.all())
        await interaction.response.send_message(
            f"`{requested}` は見つかりませんでした。登録中: {known}",
            ephemeral=True,
        )
        return

    selected = registry.get(requested)
    prefs_manager.set_character_id(user_id, selected.id)
    await interaction.response.send_message(
        f"推しを **{selected.name}** (`{selected.id}`) に切り替えたよ。\n"
        f"好感度と記憶はこの子専用で残るから、また戻ってこられるよ。"
    )


@bot.tree.command(name="shutdown", description="BOTを停止する（管理者のみ）")
async def shutdown_bot(interaction: discord.Interaction):
    if not interaction.user.guild_permissions.administrator:
        await interaction.response.send_message("❌ このコマンドは管理者のみ使用できます", ephemeral=True)
        return

    await interaction.response.send_message("シャットダウンします...", ephemeral=True)

    if NOTIFY_CHANNEL_ID:
        try:
            channel = bot.get_channel(int(NOTIFY_CHANNEL_ID))
            if channel:
                await channel.send(get_time_greeting(is_startup=False))
        except Exception:
            pass

    await bot.close()


async def send_shutdown_message():
    """停止メッセージを送信"""
    if NOTIFY_CHANNEL_ID:
        try:
            channel = bot.get_channel(int(NOTIFY_CHANNEL_ID))
            if channel:
                await channel.send(get_time_greeting(is_startup=False))
        except Exception:
            pass


def run_bot():
    """BOTを実行（graceful shutdown対応）"""
    import signal
    import asyncio

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    async def shutdown():
        await send_shutdown_message()
        await bot.close()

    def signal_handler():
        loop.create_task(shutdown())

    try:
        loop.run_until_complete(bot.start(DISCORD_BOT_TOKEN))
    except KeyboardInterrupt:
        loop.run_until_complete(shutdown())
    finally:
        loop.close()


if __name__ == "__main__":
    run_bot()
