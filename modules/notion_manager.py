"""
Notion Manager
要約をNotionページとして公開・更新する（diff確認付き）
"""
import difflib
from datetime import datetime
from typing import Dict, List, Optional
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from notion_client import Client as NotionClient


class NotionManager:
    def __init__(self, api_key: str, page_id: str):
        self.client = NotionClient(auth=api_key)
        self.page_id = page_id

    # ---- 子ページ一覧取得 ----

    def get_child_page_map(self) -> Dict[str, str]:
        """親ページ配下の全子ページを取得し、{タイトル: page_id} の辞書を返す"""
        page_map = {}
        try:
            has_more = True
            next_cursor = None
            while has_more:
                kwargs = {"block_id": self.page_id}
                if next_cursor:
                    kwargs["start_cursor"] = next_cursor
                result = self.client.blocks.children.list(**kwargs)
                for block in result["results"]:
                    if block["type"] == "child_page":
                        title = block["child_page"]["title"]
                        page_map[title] = block["id"]
                has_more = result.get("has_more", False)
                next_cursor = result.get("next_cursor")
        except Exception as e:
            print(f"⚠️  子ページ一覧取得エラー: {e}")
        return page_map

    # ---- ページ追記（公開API） ----

    def append_summary_to_page(self, page_id: str, summary_markdown: str) -> Optional[str]:
        """マークダウンテキストをNotionブロックに変換し、指定ページに追記する"""
        blocks = self._markdown_to_notion_blocks(summary_markdown)
        return self._append_to_page(page_id, blocks)

    def _append_to_page(self, page_id: str, new_blocks: list) -> Optional[str]:
        """既存ページの末尾にブロックを追記"""
        try:
            separator = [
                {"divider": {}},
                {"paragraph": {"rich_text": [{"text": {"content":
                    f"📌 追記: {datetime.now().strftime('%Y/%m/%d %H:%M')}"
                }}]}}
            ]
            self.client.blocks.children.append(page_id, children=separator + new_blocks)
            print(f"✅ Notionに追記しました")
            return page_id
        except Exception as e:
            print(f"⚠️  Notion追記エラー: {e}")
            return None
    # ---- Markdown → Notion 変換 ----

    def _markdown_to_notion_blocks(self, markdown_text: str) -> list:
        """Markdown テキストを Notion ブロックのリストに変換"""
        blocks = []
        for line in markdown_text.strip().split("\n"):
            stripped = line.strip()
            if not stripped:
                continue

            if stripped.startswith("### "):
                blocks.append({
                    "heading_3": {"rich_text": [{"text": {"content": stripped[4:]}}]}
                })
            elif stripped.startswith("## "):
                blocks.append({
                    "heading_2": {"rich_text": [{"text": {"content": stripped[3:]}}]}
                })
            elif stripped.startswith("# "):
                blocks.append({
                    "heading_1": {"rich_text": [{"text": {"content": stripped[2:]}}]}
                })
            elif stripped.startswith("- "):
                blocks.append({
                    "bulleted_list_item": {"rich_text": [{"text": {"content": stripped[2:]}}]}
                })
            elif stripped.startswith("===") or stripped.startswith("---"):
                blocks.append({"divider": {}})
            else:
                blocks.append({
                    "paragraph": {"rich_text": [{"text": {"content": stripped}}]}
                })

        return blocks


if __name__ == "__main__":
    import json

    CONFIG_FILE = "config.json"
    with open(CONFIG_FILE, 'r') as f:
        config = json.load(f)

    notion_manager = NotionManager(
        api_key=config["notion_api_key"],
        page_id=config["notion_page_id"]
    )

    topic_page_map = {}
    if notion_manager:
        topic_page_map = notion_manager.get_child_page_map()
        if topic_page_map:
            print(f"📚 Notionトピックページ: {len(topic_page_map)}件検出")
            for name in topic_page_map:
                print(f"  - {name}")
    test_summary = f"""# テスト投稿
## NotionManager 動作確認
- 投稿日時: {datetime.now().strftime('%Y/%m/%d %H:%M:%S')}
- このページはテストです
---
正常に書き込めていれば、NotionManagerは動作しています。"""

    title = f"テスト投稿 {datetime.now().strftime('%Y/%m/%d %H:%M')}"
    notion_manager.publish(test_summary, title)
