"""
LLM Manager
Gemini APIを使ったテキスト生成・JSON応答を管理する
"""
import json
import re
from typing import Optional
from google import genai


class LLMManager:
    def __init__(self, api_key: str, model: str = "gemini-2.5-flash"):
        self.client = genai.Client(api_key=api_key)
        self.model = model

    def call(self, prompt: str, max_tokens: int = 4096) -> Optional[str]:
        """プロンプトを送信し、テキストレスポンスを返す"""
        try:
            response = self.client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=genai.types.GenerateContentConfig(
                    max_output_tokens=max_tokens,
                ),
            )
            return response.text
        except Exception as e:
            print(f"⚠️  LLM APIエラー: {e}")
            return None

    def call_json(self, prompt: str, max_tokens: int = 1024) -> Optional[dict]:
        """プロンプトを送信し、JSONパースした結果を返す。パース失敗時はNoneを返す"""
        text = self.call(prompt, max_tokens)
        if text is None:
            return None

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            # レスポンスからJSON部分を抽出して再試行
            match = re.search(r'\{.*\}', text, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
            print(f"⚠️  JSONパースエラー。LLMレスポンス:\n{text[:200]}")
            return None
