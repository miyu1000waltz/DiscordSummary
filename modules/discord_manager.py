"""
Discord Manager
Discordチャンネルのメッセージ取得・分類・要約・保存を管理する
"""
import discord
import os
import json
import time
from datetime import datetime, timedelta
from typing import Any, List, Optional, Dict
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from modules.notion_manager import NotionManager
from modules.llm_manager import LLMManager

LAST_CHECK_FILE = "last_check.json"


class DiscordManager:
    def __init__(self, bot_token: str, target_channels: List[int], output_dir: str = "summaries",
                 llm_manager: Optional[LLMManager] = None, notion_manager: Optional[NotionManager] = None,
                 topic_page_map: Optional[Dict[str, str]] = None):
        self.bot_token = bot_token
        self.target_channels = target_channels
        self.output_dir = output_dir
        self.llm = llm_manager
        self.notion = notion_manager
        self.topic_page_map = topic_page_map or {}

        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        self.client = discord.Client(intents=intents)

        self.last_check_times = self.load_last_check_times()

    # ---- チェック時刻管理 ----

    def load_last_check_times(self) -> dict:
        """前回チェック時刻を読み込み"""
        try:
            with open(LAST_CHECK_FILE, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            return {}

    def save_last_check_times(self):
        """チェック時刻を保存"""
        with open(LAST_CHECK_FILE, 'w') as f:
            json.dump(self.last_check_times, f, indent=2)

    # ---- メッセージ取得・整形 ----

    async def get_messages(self, channel_id: int, span: Any = "new") -> List[discord.Message]:
        """指定チャンネルのメッセージを取得

        Args:
            channel_id: チャンネルID
            span: "all" で全メッセージ、"new" で過去24時間、datetime で指定時刻以降
        """
        channel = self.client.get_channel(channel_id)
        if not channel:
            print(f"チャンネル {channel_id} が見つかりません")
            return []

        messages = []
        if span == "all":
            async for message in channel.history(limit=None):
                if not message.author.bot:
                    messages.append(message)
        else:
            since = span if isinstance(span, datetime) else datetime.now() - timedelta(hours=24)
            async for message in channel.history(limit=100, after=since):
                if not message.author.bot:
                    messages.append(message)

        return messages

    def _format_messages_for_llm(self, messages: List[discord.Message]) -> str:
        """LLMに送信するためのメッセージテキストを生成（返信関係付き）"""
        reversed_msgs = list(reversed(messages))
        id_to_num = {msg.id: i for i, msg in enumerate(reversed_msgs, 1)}
        lines = []
        for i, msg in enumerate(reversed_msgs, 1):
            reply_info = ""
            if msg.reference and msg.reference.message_id in id_to_num:
                reply_info = f" (返信先: #{id_to_num[msg.reference.message_id]})"
            lines.append(
                f"[{i}] [{msg.created_at.strftime('%m/%d %H:%M')}] {msg.author.name}{reply_info}: {msg.content}"
            )
        return "\n".join(lines)

    # ---- 要約生成 ----

    async def summarize_messages(self, messages: List[discord.Message], channel_name: str = None) -> str:
        """メッセージを要約する（LLM or 簡易整形）"""
        if not messages:
            return "要約するメッセージがありません"

        if channel_name is None:
            channel_name = messages[0].channel.name
        message_count = len(messages)
        authors = set(msg.author.name for msg in messages)

        # LLMを使った要約
        if self.llm:
            messages_text = self._format_messages_for_llm(messages)

            prompt = f"""以下は「{channel_name}」チャンネルでの会話です。
これらのメッセージを読みやすく要約してください。

要約のポイント:
- 主要な話題やトピックを抽出
- 重要な決定事項や結論があれば記載
- 参加者の主要な意見やコメントを要約

メッセージ:
{messages_text}

例:
入力: 
- メッセージ1
- 質問なのですが、2日間出展する方はグッズなどを現地に置いたままにしておくのでしょうか？(布などはかけておく)それとも、1日目終了したら、持って帰り、また翌日持っていくのでしょうか？

- メッセージ2
- 私は物販をしないのでそこら辺わかりませんが私は自身で設置した物はそのまま置いてました（設置物等は箱にしまって保管しました）運営のFQAを貼り付けますのでご参考までにみてくださいQ.両日出展の場合、土曜日の夜に出展物をそのままにして良いですか？A.出展物をスペースにそのまま残しておくことは可能です。ただし、紛失、盗難、破損、その他のトラブル等について、運営事務局では一切の責任を負いかねますので、あらかじめご了承ください。安全管理はご自身の責任にて行っていただきますよう、厳重な管理をお願いいたします。不安であれば持ち帰る　会場へ置くのであれば対策をするがいいと思われます

期待する出力: ・ブースに設置したものを翌日の出展に備えて放置する人もいるが原則自己責任である。不安なら持ち帰ったり、隠すなどの対策が必要。

要約を作成してください。"""
            ai_summary = self.llm.call(prompt)
            if ai_summary:
                return f"""
📋 **{channel_name}チャンネルの要約** ({message_count}件のメッセージ)
👥 参加者: {', '.join(authors)}
⏰ 期間: {messages[-1].created_at.strftime('%m/%d %H:%M')} - {messages[0].created_at.strftime('%m/%d %H:%M')}

{ai_summary}
"""

        # 簡易要約（LLMなし、またはエラー時）
        summary = f"""
【LLMマネージャのイニシャライズ失敗またはエラー】
📋 **{channel_name}チャンネルの要約** ({message_count}件のメッセージ)
👥 参加者: {', '.join(authors)}
⏰ 期間: {messages[-1].created_at.strftime('%m/%d %H:%M')} - {messages[0].created_at.strftime('%m/%d %H:%M')}

主な内容:
"""
        for msg in messages[:5]:
            summary += f"- {msg.author.name}: {msg.content[:80]}\n"

        if len(messages) > 5:
            summary += f"\n...他 {len(messages) - 5} 件"

        return summary




    def decompose_summary(self, summary: str, topics: List[str], messages: List[discord.Message] = None) -> List[Dict[str, str]]:
        """統合要約をNotionトピック名ベースのサブ要約に分解してラベルを付ける

        Args:
            summary: summarize_messages() で生成された統合要約テキスト
            topics: Notionページ名のリスト（self.topic_page_map.keys()）
            messages: 元のDiscordメッセージリスト（会話の流れの把握に使用）

        Returns:
            [{"label": "Notionトピック名", "summary": "サブ要約の内容"}, ...] のリスト
        """
        if not self.llm:
            print("⚠️  LLMが設定されていないためサブ要約に分解できません")
            return []

        topics_text = "\n".join(f"- {topic}" for topic in topics)

        conversation_log = ""
        if messages:
            conversation_log = f"""
【会話ログ】（質問と応答のグルーピングの参考にしてください）
{self._format_messages_for_llm(messages)}

"""

        prompt = f"""以下の会話ログと要約テキストをもとに、指定されたトピック一覧に基づいてサブ要約に分解してください。
{conversation_log}
ルール:
- 会話ログを参照して、質問・疑問とそれに対する回答・意見・補足を「1つの話題の流れ」として把握してください
- 同じ話題への応答は、直接返信かどうかに関わらず1つのサブ要約にまとめてください
- 話題が切り替わった（新しい質問や無関係な話題が始まった）タイミングで新しいサブ要約を作成してください
- 同じトピックラベルでも話題の流れが異なれば、別々のサブ要約として出力して構いません（同じlabelが複数回登場して構いません）
- labelは必ず下記「トピック一覧」に記載された名称をそのまま使用してください
- 要約内容が該当するトピックのみ出力してください（全トピックを無理に使う必要はありません）
- 1つの話題が複数のトピックに該当する場合は、それぞれのトピックで個別に出力してください
- どのトピックにも該当しない内容は無視してください

トピック一覧:
{topics_text}

【要約テキスト】
{summary}

以下のJSON形式のみで回答してください。他のテキストは含めないでください:
{{
  "sub_summaries": [
    {{"label": "トピック名A", "summary": "話題の流れをまとめたサブ要約1"}},
    {{"label": "トピック名A", "summary": "話題の流れをまとめたサブ要約2"}},
    {{"label": "トピック名B", "summary": "話題の流れをまとめたサブ要約3"}}
  ]
}}"""

        result = self.llm.call_json(prompt, max_tokens=4096)

        if result and "sub_summaries" in result:
            # topic_page_mapに存在しないラベルを除外
            valid = [item for item in result["sub_summaries"] if item.get("label") in topics]
            invalid = [item for item in result["sub_summaries"] if item.get("label") not in topics]
            if invalid:
                print(f"⚠️  トピック一覧に存在しないラベルを除外しました: {[i.get('label') for i in invalid]}")
            return valid
        else:
            print("⚠️  サブ要約の分解に失敗しました")
            return []

    async def classify_check(self, fetch_all: bool = True):
        """トピックを分類する。"""
        print("\n" + "="*60)
        print(f"実行時刻: {datetime.now().strftime('%Y/%m/%d %H:%M:%S')}")
        print("="*60)

        if not self.topic_page_map:
            print("\n⚠️  Notionの親ページに子ページ(各トピック)が見つかりません。子ページを作成してください。")
            return

        print(f"\n📚 検出されたNotion子ページ(各トピック): {len(self.topic_page_map)}件")
        for name in self.topic_page_map:
            print(f"  - {name}")

        # NOTE: 2026/02/18 Discordチャンネル一覧を表示
        print("\n監視対象のDiscordチャンネル:")
        for i, channel_id in enumerate(self.target_channels, 1):
            channel = self.client.get_channel(channel_id)
            channel_name = channel.name if channel else "Unknown"
            print(f"[{i}] #{channel_name} (ID: {channel_id})")

        # NOTE: 2026/02/18 Discordチャンネルを選択
        try:
            choice = input("\nチェックするチャンネルを選択 (番号): ")
            channel_idx = int(choice) - 1
            if channel_idx < 0 or channel_idx >= len(self.target_channels):
                print("無効な選択です")
                return
        except (ValueError, KeyboardInterrupt):
            print("\n中断しました")
            return
        
        selected_channel_id = self.target_channels[channel_idx]

        # NOTE: 2026/02/18 前回チェック時刻を取得
        last_check_str = self.last_check_times.get(str(selected_channel_id))
        if last_check_str:
            last_check = datetime.fromisoformat(last_check_str)
            print(f"\n前回チェック: {last_check.strftime('%Y-%m-%d %H:%M:%S')}")
        else:
            last_check = datetime.now() - timedelta(hours=24)
            print(f"\n初回チェック: 過去24時間のメッセージを取得します")

        # NOTE: 2026/02/18 メッセージ取得
        if fetch_all:
            print("\n 全メッセージを取得中...")
            messages = await self.get_messages(selected_channel_id, "all")
        else:
            print("\n 新着メッセージを取得中...")
            messages = await self.get_messages(selected_channel_id, last_check)

        if not messages:
            print(" メッセージはありません")
            return

        # NOTE: 2026/02/18 要約確認
        choice = input("\n要約を生成しますか? (y/n): ").lower()
        if choice != 'y':
            print("キャンセルしました")
            return

        # NOTE: 2026/02/18 要約生成
        print("\n🤖 要約を生成中...")
        summary = await self.summarize_messages(messages)
        print("\n" + "="*60)
        print("生成された要約:")
        print("="*60)
        print(summary)
        print("="*60)

        # NOTE: 2026/02.18 要約をサブ要約に分解・ラベル付け（Notionトピック名ベース）
        print("\n🔖 要約をサブ要約に分解中...")
        sub_summaries = self.decompose_summary(summary, list(self.topic_page_map.keys()), messages)

        if sub_summaries:
            print("\n" + "="*60)
            print(f"サブ要約一覧: {len(sub_summaries)}件")
            print("="*60)
            for i, item in enumerate(sub_summaries, 1):
                print(f"\n[{i}] 📌 {item.get('label', '(ラベルなし)')}")
                print(f"    {item.get('summary', '')}")
            print("="*60)
        else:
            print("サブ要約の分解結果がありません。元の要約のまま分類を進めます。")

        # サブ要約をNotionへ書き込み
        if not sub_summaries:
            print("サブ要約がないためNotionへの書き込みをスキップします")
            return

        if not self.notion:
            print("⚠️  Notionマネージャーが設定されていないため書き込みをスキップします")
            return

        choice = input("\n各トピックページにサブ要約を追記しますか? (y/n): ").lower()
        if choice != 'y':
            print("キャンセルしました")
            return

        for item in sub_summaries:
            label = item.get("label", "")
            content = item.get("summary", "")
            page_id = self.topic_page_map.get(label)
            if not page_id:
                print(f"⏭️  「{label}」はNotionページが未登録のためスキップします")
                continue
            print(f"\n📝 「{label}」へ追記中...")
            self.notion.append_summary_to_page(page_id, content)
            time.sleep(0.5)  # Notion APIレートリミット対策

        print("\n✅ Notionへの追記が完了しました")
        self.save_last_check_times()

    # ---- メインループ ----

    async def run(self, mode: str = "classify", fetch_all: bool = False):
        """メインループ

        Args:
            fetch_all: Trueで全メッセージ取得（--all指定時）
        """
        @self.client.event
        async def on_ready():
            print(f'\n Botとして接続しました: {self.client.user}')

            try:
                # NOTE: 2026/02/18 基本的には、ここがエントリーポイント
                await self.classify_check()
            except Exception as e:
                print(f"❌ エラーが発生しました: {e}")
            finally:
                print("終了処理")
                await self.client.close()

        await self.client.start(self.bot_token)
