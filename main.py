"""
Discord Message Summarizer
特定チャンネルのメッセージを取得して要約し、Markdownファイルに保存・Notionに公開する
"""
import asyncio
import sys
import json
from modules.discord_manager import DiscordManager
from modules.notion_manager import NotionManager
from modules.llm_manager import LLMManager

CONFIG_FILE = "config.json"

def load_config():
    """設定ファイルを読み込み"""
    try:
        with open(CONFIG_FILE, 'r') as f:
            return json.load(f)
    except FileNotFoundError:
        print(f"{CONFIG_FILE} が見つかりません")
        print("サンプル設定ファイルを作成します...")

        sample_config = {
            "bot_token": "YOUR_BOT_TOKEN_HERE",
            "gemini_api_key": "YOUR_GEMINI_API_KEY_HERE",
            "target_channels": [
                123456789012345678,
                987654321098765432
            ],
            "output_dir": "summaries",
            "notion_api_key": "YOUR_NOTION_API_KEY_HERE",
            "notion_page_id": "YOUR_NOTION_PAGE_ID_HERE"
        }

        with open(CONFIG_FILE, 'w') as f:
            json.dump(sample_config, f, indent=2)

        print(f"{CONFIG_FILE} を作成しました")
        print("設定を編集してから再度実行してください")
        exit(1)


async def main():
    """エントリーポイント"""
    config = load_config()

    # NOTE: 2026/02/18 LLMマネージャーの初期化（設定がある場合のみ）
    llm_manager = None
    gemini_api_key = config.get('gemini_api_key')
    if gemini_api_key and not gemini_api_key.startswith("YOUR_"):
        llm_manager = LLMManager(api_key=gemini_api_key)

    # NOTE: 2026/02/18 Notionマネージャーの初期化
    notion_manager = None
    notion_api_key = config.get('notion_api_key')
    notion_page_id = config.get('notion_page_id')
    if notion_api_key and notion_page_id and not notion_api_key.startswith("YOUR_"):
        notion_manager = NotionManager(api_key=notion_api_key, page_id=notion_page_id)

    # NOTE: 2026/02/18 Notionからトピックページ一覧を取得
    topic_page_map = {}
    if notion_manager:
        topic_page_map = notion_manager.get_child_page_map()
        if topic_page_map:
            print(f"📚 Notion子ページ(各トピック): {len(topic_page_map)}件検出")
            for name in topic_page_map:
                print(f"  - {name}")

    # NOTE: 2026/02/18 Discordマネージャ初期化
    discord_manager = DiscordManager(
        bot_token=config['bot_token'],
        target_channels=config['target_channels'],
        output_dir=config.get('output_dir', 'summaries'),
        llm_manager=llm_manager,
        notion_manager=notion_manager,
        topic_page_map=topic_page_map
    )

    # NOTE: 2026/02/18 コマンドライン引数でモードを指定
    fetch_all = "--all" in sys.argv
    if len(sys.argv) > 1:
        if sys.argv[1] == "--help":
            print("""
Discord Message Summarizer

使い方:
  python main.py --all        # 対話モード（全メッセージ取得）
  python main.py --help       # ヘルプを表示
""")
            return

    await discord_manager.run(mode="classify", fetch_all=fetch_all)


if __name__ == "__main__":
    asyncio.run(main())
